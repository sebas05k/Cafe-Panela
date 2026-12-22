"""Actualiza la panela sola. Para cargar un PDF a mano: --archivo boletin.pdf --tipo corriente"""
import argparse, sys
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from agro import db, sipa_auto  # noqa: E402


def guardar(con, tipo, datos, origen):
    db.guardar_panela_productor(con, [dict(fecha_corte=f, departamento="Cundinamarca", tipo=tipo,
        presentacion="kg", precio_kg=p, periodo_texto="", archivo=origen) for f, p in datos])
    print(f"OK {tipo}: {len(datos)} semanas, último {datos[-1]}")


a = argparse.ArgumentParser()
a.add_argument("--archivo")
a.add_argument("--tipo", choices=list(sipa_auto.TIPOS))
a.add_argument("--anio", type=int, default=date.today().year)
args = a.parse_args()
con = db.conectar(RAIZ / "datos" / "cafe_panela.db")
fallos = []
if args.archivo:
    if not args.tipo:
        a.error("con --archivo indique --tipo")
    guardar(con, args.tipo, sipa_auto.leer_boletin(Path(args.archivo).read_bytes(), args.anio), Path(args.archivo).name)
else:
    for tipo in sipa_auto.TIPOS:
        for anio in (args.anio, args.anio - 1, args.anio - 2):
            # los años pasados se descargan una sola vez
            ya = con.execute("SELECT COUNT(*) FROM panela_productor WHERE tipo=? AND fecha_corte LIKE ?",
                             (tipo, f"{anio}-%")).fetchone()[0]
            if anio != args.anio and ya >= 40:
                continue
            datos, url = sipa_auto.descargar(tipo, anio)
            if datos:
                guardar(con, tipo, datos, url)
            else:
                print(f"SIN DATOS {tipo} {anio}")
                if anio == args.anio:
                    fallos.append(tipo)
con.commit()
con.close()
sys.exit(f"No se pudo actualizar: {fallos}" if fallos else 0)
