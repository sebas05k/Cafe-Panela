"""
actualizar_panela_mayorista.py — carga panela mayorista desde boletín Corabastos (.pdf) o DANE SIPSA semanal (.xlsx).

Uso:
    python scripts/actualizar_panela_mayorista.py --corabastos boletin.pdf --fecha 2026-12-18 --peso-caja 20
    python scripts/actualizar_panela_mayorista.py --dane-semanal anex-SIPSASemanal.xlsx --fecha 2026-12-18
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from agro import db, panela_mayorista  # noqa: E402


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--db", default=str(RAIZ / "datos" / "cafe_panela.db"))
    p.add_argument("--corabastos", help="boletín diario de Corabastos en PDF")
    p.add_argument("--dane-semanal", help="anex-SIPSASemanal-*.xlsx del DANE")
    p.add_argument("--fecha", required=True, help="fecha AAAA-MM-DD del boletín")
    p.add_argument("--peso-caja", type=float, help="peso real en kg por caja/presentación (ej. 20)")
    args = p.parse_args(argv)

    if not args.corabastos and not args.dane_semanal:
        p.error("Indica --corabastos y/o --dane-semanal.")

    con = db.conectar(args.db)
    total = 0
    avisos = []
    if args.corabastos:
        ruta = Path(args.corabastos)
        filas, adv = panela_mayorista.leer_pdf_corabastos_panela(
            ruta.read_bytes(), fecha_iso=args.fecha, peso_kg_caja=args.peso_caja, archivo=ruta.name
        )
        total += db.guardar_panela_mayorista(con, filas)
        avisos.extend(adv)
    if args.dane_semanal:
        ruta = Path(args.dane_semanal)
        filas, adv = panela_mayorista.leer_excel_sipsa_semanal_panela(
            ruta, fecha_iso=args.fecha, archivo=ruta.name
        )
        total += db.guardar_panela_mayorista(con, filas)
        avisos.extend(adv)

    estado = "ok" if total > 0 else "error"
    detalle = f"{total} filas guardadas" + ((" | " + " | ".join(avisos)) if avisos else "")
    db.registrar_carga(con, "panela_mayorista", args.fecha, estado, detalle)
    print(f"[{'OK ' if total else 'ERR'}] panela_mayorista: {detalle}")
    con.close()
    return 0 if total > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
