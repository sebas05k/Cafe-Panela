"""
actualizar_panela_sipa.py — carga reportes semanales/mensuales de SIPA · Fedepanela en SQLite.

Uso:
    python scripts/actualizar_panela_sipa.py --archivo ruta/sipa_semanal.pdf --fecha 2026-12-18
    python scripts/actualizar_panela_sipa.py --archivo sipa_especial.pdf --tipo especial --fecha 2026-12-18
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from agro import db, panela_sipa  # noqa: E402


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--db", default=str(RAIZ / "datos" / "cafe_panela.db"))
    p.add_argument("--archivo", required=True, help="PDF semanal/mensual descargado de sipa.org.co")
    p.add_argument("--fecha", help="fecha de corte AAAA-MM-DD (si no se detecta en el PDF)")
    p.add_argument("--tipo", choices=["corriente", "especial"], help="forzar tipo de panela")
    args = p.parse_args(argv)

    ruta = Path(args.archivo)
    con = db.conectar(args.db)
    filas, avisos = panela_sipa.leer_pdf_sipa(ruta.read_bytes(), archivo=ruta.name, tipo_forzado=args.tipo)
    if args.fecha:
        for f in filas:
            f["fecha_corte"] = args.fecha
    validas = [f for f in filas if f.get("fecha_corte") and f.get("precio_kg")]
    n = db.guardar_panela_productor(con, validas)
    estado = "ok" if n > 0 else "error"
    detalle = f"{n} filas guardadas" + ((" | " + " | ".join(avisos)) if avisos else "")
    db.registrar_carga(con, "panela_sipa", args.fecha, estado, detalle, ruta.name)
    print(f"[{'OK ' if n else 'ERR'}] panela_sipa: {detalle}")
    con.close()
    return 0 if n > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
