"""
Pruebas unitarias de café y panela.
Con pytest:  pytest -q
Sin pytest:  python tests/test_agro.py
"""

import sys
import tempfile
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from agro import analisis, cafe_parser, db, panela_mayorista, panela_sipa  # noqa: E402


def test_parse_cop_decimal_y_fecha():
    assert cafe_parser.parse_cop("$2.185.000") == 2_185_000.0
    assert cafe_parser.parse_cop("2.185.000,00") == 2_185_000.0
    assert cafe_parser.parse_cop("$12.000") == 12_000.0
    assert cafe_parser.parse_decimal_es("286,30") == 286.3
    assert cafe_parser.parse_fecha_es("18 de diciembre de 2026").isoformat() == "2026-12-18"
    assert cafe_parser.parse_fecha_es("2026-12-17").isoformat() == "2026-12-17"


def test_parser_html_fedecafe_y_descubrir_pdf():
    html = """
    <html><body>
      <script>var x = "$9.999.999";</script>
      <h2>Precio interno de referencia</h2>
      <p>Fecha: 18 de diciembre de 2026</p>
      <p>Carga de 125 kg (FR 94): $2.185.000 COP</p>
      <p>Pasilla contenida: $12.000/kg</p>
      <p>Cierre Contrato C Nueva York: 286,30 US¢/lb</p>
      <a href="/wp-content/uploads/2026/12/precio_cafe.pdf">Descargar boletín</a>
    </body></html>
    """
    r = cafe_parser.parsear_html_fedecafe(html)
    assert r["fecha"] == "2026-12-18"
    assert r["precio_carga_fr94"] == 2_185_000.0
    assert r["pasilla_kg"] == 12_000.0
    assert r["contrato_c_us_lb"] == 286.3
    assert r["pdf_url"] == "https://federaciondecafeteros.org/wp-content/uploads/2026/12/precio_cafe.pdf"


def test_parser_pdf_texto_y_tabla_fr():
    texto = """
    Federación Nacional de Cafeteros de Colombia
    18 de diciembre de 2026
    Precio interno de referencia por carga de 125 kg: $2.185.000
    Cierre contrato C Nueva York: 286,30 US¢/lb
    Pasilla contenida: $12.000
    90  $ 2.230.000
    92  $ 2.207.000
    94  $ 2.185.000
    96  $ 2.164.000
    """
    r = cafe_parser.parsear_texto_pdf_fedecafe(texto)
    assert r["fecha"] == "2026-12-18"
    assert r["precio_carga_fr94"] == 2_185_000.0
    assert r["contrato_c_us_lb"] == 286.3
    assert r["pasilla_kg"] == 12_000.0
    assert r["tabla_fr"][90] == 2_230_000.0
    assert r["tabla_fr"][94] == 2_185_000.0


def test_calculadora_cafe_fr_y_unidades():
    # Con tabla oficial PDF
    c_pdf = analisis.calcular_liquidacion_cafe(
        cantidad=10, unidad="Arrobas (12,5 kg)", fr=90,
        precio_carga_fr94=2_185_000, pasilla_kg=12_000,
        tabla_fr={90: 2_230_000, 94: 2_185_000}, descuento_kg=200,
    )
    assert c_pdf["kg"] == 125.0
    assert c_pdf["total_bruto"] == 2_230_000.0
    assert c_pdf["descuento_total"] == 25_000.0
    assert c_pdf["total_neto"] == 2_205_000.0
    assert "PDF" in c_pdf["metodo"]

    # Sin tabla oficial: fórmula base (FR 94 debe dar exacto 2.185.000; FR 90 > FR 94 > FR 98)
    p94, _ = analisis.precio_carga_por_fr(2_185_000, 94, pasilla_kg=12_000)
    p90, _ = analisis.precio_carga_por_fr(2_185_000, 90, pasilla_kg=12_000)
    p98, _ = analisis.precio_carga_por_fr(2_185_000, 98, pasilla_kg=12_000)
    assert round(p94) == 2_185_000
    assert p90 > p94 > p98


def test_db_idempotente_y_merge_parcial():
    with tempfile.TemporaryDirectory() as t:
        con = db.conectar(Path(t) / "test.db")
        db.guardar_cafe(con, {
            "fecha": "2026-12-18",
            "precio_carga_fr94": 2_185_000.0,
            "pasilla_kg": 12_000.0,
            "contrato_c_us_lb": 286.3,
            "fuente_html_ok": 1,
            "fuente_pdf_ok": 1,
        })
        # Actualización parcial solo con TRM no debe borrar precio ni pasilla
        db.guardar_cafe(con, {
            "fecha": "2026-12-18",
            "trm": 4_100.0,
        })
        row = con.execute(
            "SELECT precio_carga_fr94, pasilla_kg, trm FROM cafe_diario WHERE fecha='2026-12-18'"
        ).fetchone()
        assert row == (2_185_000.0, 12_000.0, 4_100.0)
        assert con.execute("SELECT COUNT(*) FROM cafe_diario").fetchone()[0] == 1
        con.close()


def test_panela_parsers_y_whatsapp():
    texto_sipa = """
    Boletín semanal de precios al productor · 11 de diciembre de 2026
    Panela corriente
    Cundinamarca   $5.400
    """
    filas, _ = panela_sipa.parsear_texto_sipa(texto_sipa)
    assert len(filas) == 1 and filas[0]["departamento"] == "Cundinamarca" and filas[0]["precio_kg"] == 5_400.0

    texto_cora = "17 de septiembre de 2026\nPANELA CAJA 20 $100.000 $5.000"
    may, _ = panela_mayorista.parsear_texto_corabastos_panela(texto_cora, peso_kg_caja=20)
    assert len(may) == 1 and may[0]["precio_kg"] == 5_000.0

    df_cafe = pd.DataFrame([
        {"fecha": "2026-12-17", "precio_carga_fr94": 2_155_000.0, "pasilla_kg": None, "contrato_c_us_lb": None, "trm": None},
        {"fecha": "2026-12-18", "precio_carga_fr94": 2_185_000.0, "pasilla_kg": 12_000.0, "contrato_c_us_lb": 286.3, "trm": None},
    ])
    res = analisis.resumen_cafe_hoy(df_cafe)
    msg = analisis.texto_whatsapp(res, pd.DataFrame(filas), pd.DataFrame(may))
    assert "$2.185.000" in msg and "Subió $30.000" in msg and "$5.400/kg" in msg


if __name__ == "__main__":
    pruebas = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    fallos = 0
    for nombre, f in pruebas:
        try:
            f()
            print(f"  ok   {nombre}")
        except Exception as e:
            fallos += 1
            print(f"  FALLA {nombre}: {type(e).__name__}: {e}")
    print(f"\n{len(pruebas) - fallos}/{len(pruebas)} pruebas pasan")
    sys.exit(1 if fallos else 0)
