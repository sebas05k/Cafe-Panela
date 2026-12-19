"""
actualizar_cafe.py — descarga o lee un HTML/PDF de FedeCafé (+ TRM) y guarda en SQLite.

Uso:
    python scripts/actualizar_cafe.py                              # descarga automática en vivo
    python scripts/actualizar_cafe.py --html pagina.html           # probar con HTML guardado
    python scripts/actualizar_cafe.py --pdf precio_cafe.pdf        # probar con PDF descargado
    python scripts/actualizar_cafe.py --fecha 2026-12-18 --pdf ... # forzar fecha si no viene en el archivo
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from agro import cafe_fuente, cafe_parser, db  # noqa: E402

TZ_BOGOTA = timezone(timedelta(hours=-5))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--db", default=str(RAIZ / "datos" / "cafe_panela.db"))
    p.add_argument("--html", help="ruta a un HTML local de FedeCafé")
    p.add_argument("--pdf", help="ruta a un precio_cafe.pdf local")
    p.add_argument("--fecha", help="forzar fecha AAAA-MM-DD si el archivo no la trae")
    p.add_argument("--sin-trm", action="store_true", help="omitir consulta de TRM a datos.gov.co")
    args = p.parse_args(argv)

    con = db.conectar(args.db)
    avisos: list[str] = []
    res_html: dict = {}
    res_pdf: dict = {}
    html_ok = 0
    pdf_ok = 0
    fuente_desc = "web"

    if args.html:
        ruta = Path(args.html)
        res_html = cafe_parser.parsear_html_fedecafe(ruta.read_text(encoding="utf-8", errors="replace"))
        html_ok = 1 if res_html.get("precio_carga_fr94") else 0
        avisos.extend(res_html.get("advertencias", []))
        fuente_desc = ruta.name
    elif not args.pdf:
        html_txt, url_usada, motivo = cafe_fuente.descargar_html_fedecafe()
        if html_txt:
            res_html = cafe_parser.parsear_html_fedecafe(html_txt)
            html_ok = 1 if res_html.get("precio_carga_fr94") else 0
            avisos.extend(res_html.get("advertencias", []))
            fuente_desc = url_usada or "html"
        else:
            avisos.append(f"HTML no disponible: {motivo}")

    if args.pdf:
        ruta_pdf = Path(args.pdf)
        res_pdf = cafe_parser.parsear_pdf_fedecafe(ruta_pdf.read_bytes())
        pdf_ok = 1 if (res_pdf.get("precio_carga_fr94") or res_pdf.get("contrato_c_us_lb")) else 0
        avisos.extend(res_pdf.get("advertencias", []))
        fuente_desc = ruta_pdf.name if not args.html else f"{fuente_desc} + {ruta_pdf.name}"
    elif not args.html:
        pdf_bytes, pdf_url, motivo_pdf = cafe_fuente.descargar_pdf_fedecafe(res_html.get("pdf_url"))
        if pdf_bytes:
            res_pdf = cafe_parser.parsear_pdf_fedecafe(pdf_bytes)
            pdf_ok = 1 if (res_pdf.get("precio_carga_fr94") or res_pdf.get("contrato_c_us_lb")) else 0
            avisos.extend(res_pdf.get("advertencias", []))
            fuente_desc = f"{fuente_desc} + {pdf_url}"
        else:
            avisos.append(f"PDF no disponible: {motivo_pdf}")

    trm = None
    if not args.sin_trm and not args.html and not args.pdf:
        trm_val, trm_vig, trm_motivo = cafe_fuente.descargar_trm_reciente()
        if trm_val:
            trm = trm_val
        else:
            avisos.append(trm_motivo)

    # Prioridad: PDF suele ser más preciso para Contrato C / pasilla / tabla FR; HTML respalda carga FR 94.
    precio_carga = res_pdf.get("precio_carga_fr94") or res_html.get("precio_carga_fr94")
    fecha = args.fecha or res_pdf.get("fecha") or res_html.get("fecha")

    if precio_carga is None:
        msg = "No se obtuvo el precio interno de referencia. " + " | ".join(avisos)
        db.registrar_carga(con, "cafe", fecha, "error", msg, fuente_desc)
        print(f"[ERR] cafe: {msg}")
        con.close()
        return 1

    if not fecha:
        fecha = datetime.now(TZ_BOGOTA).date().isoformat()
        avisos.append(f"Fecha no detectada; se asignó fecha actual de Bogotá ({fecha}).")

    registro = {
        "fecha": fecha,
        "precio_carga_fr94": precio_carga,
        "pasilla_kg": res_pdf.get("pasilla_kg") or res_html.get("pasilla_kg"),
        "contrato_c_us_lb": res_pdf.get("contrato_c_us_lb") or res_html.get("contrato_c_us_lb"),
        "trm": trm,
        "precio_almacafe": res_pdf.get("precio_almacafe"),
        "tabla_fr": res_pdf.get("tabla_fr") or {},
        "fuente_html_ok": html_ok,
        "fuente_pdf_ok": pdf_ok,
        "origen": "archivo_local" if (args.html or args.pdf) else "automatico",
        "observaciones": " | ".join(dict.fromkeys(avisos)) or None,
    }
    db.guardar_cafe(con, registro)
    detalle = f"{fecha}: carga FR94 ${precio_carga:,.0f}".replace(",", ".")
    if registro["contrato_c_us_lb"]:
        detalle += f" | NY {registro['contrato_c_us_lb']} US¢/lb"
    if registro["pasilla_kg"]:
        detalle += f" | pasilla ${registro['pasilla_kg']:,.0f}/kg".replace(",", ".")
    if trm:
        detalle += f" | TRM ${trm:,.2f}"
    db.registrar_carga(con, "cafe", fecha, "ok", detalle, fuente_desc)
    print(f"[OK ] cafe: {detalle}")
    if avisos:
        print("      Avisos:", " | ".join(dict.fromkeys(avisos)))
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
