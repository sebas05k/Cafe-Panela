"""Rellena el histórico del café con el Excel de la FNC. Uso manual: --archivo precios.xlsx"""
import argparse, re, sys
from datetime import date, datetime
from io import BytesIO
from pathlib import Path

import openpyxl
import requests

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from agro import db  # noqa: E402

PAGINA = "https://federaciondecafeteros.org/estadisticas-cafeteras/"
UA = {"User-Agent": "Mozilla/5.0 (cafe-panela-vergara)"}


def descargar():
    html = requests.get(PAGINA, headers=UA, timeout=60).text
    url = re.search(r'href="([^"]+Precios-area-y-produccion[^"]+\.xlsx)"', html).group(1)
    r = requests.get(url, headers=UA, timeout=120)
    r.raise_for_status()
    return r.content


def leer(contenido):
    """{fecha: precio por carga} de las hojas de precio interno diario."""
    libro = openpyxl.load_workbook(BytesIO(contenido), read_only=True, data_only=True)
    datos = {}
    for hoja in libro.worksheets:
        filas = list(hoja.iter_rows(values_only=True))
        titulo = (hoja.title + " " + " ".join(str(c) for f in filas[:8] for c in f if isinstance(c, str))).lower()
        if "diario" not in titulo or "interno" not in titulo:
            continue
        for f in filas:
            for i, c in enumerate(f):
                if isinstance(c, datetime):
                    v = next((x for x in f[i + 1:] if isinstance(x, (int, float))), None)
                    if v and 300_000 <= v <= 6_000_000 and c.year >= date.today().year - 3:
                        datos[c.date().isoformat()] = float(v)
                    break
    return datos


a = argparse.ArgumentParser()
a.add_argument("--archivo")
args = a.parse_args()
con = db.conectar(RAIZ / "datos" / "cafe_panela.db")
guardado = dict(con.execute("SELECT fecha, precio_carga_fr94 FROM cafe_diario"))
if len(guardado) >= 200 and not args.archivo:
    sys.exit(0)  # el histórico ya está cargado
datos = leer(Path(args.archivo).read_bytes() if args.archivo else descargar())
if len(datos) < 200:
    sys.exit(f"Solo se leyeron {len(datos)} días: revisar el formato del Excel")
# control: en las fechas repetidas los precios deben coincidir
malas = [f for f in datos if guardado.get(f) and abs(datos[f] / guardado[f] - 1) > 0.01]
if malas:
    sys.exit(f"El Excel no coincide con lo guardado en {malas[:5]}: no se cargó nada")
for fecha, precio in sorted(datos.items()):
    if fecha not in guardado:
        db.guardar_cafe(con, {"fecha": fecha, "precio_carga_fr94": precio, "origen": "historico_fnc"})
con.commit()
print(f"Histórico: {len(datos)} días, de {min(datos)} a {max(datos)}")
