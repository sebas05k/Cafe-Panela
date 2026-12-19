"""consultas.py — lectura de solo lectura de la BD SQLite para Streamlit."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ.get("CAFE_PANELA_DB", RAIZ / "datos" / "cafe_panela.db"))


def db_valida() -> tuple[bool, str]:
    if not DB_PATH.exists():
        return False, "no existe datos/cafe_panela.db"
    with open(DB_PATH, "rb") as f:
        cabecera = f.read(16)
    if cabecera != b"SQLite format 3\x00":
        return False, f"el archivo no es una base SQLite válida ({DB_PATH.stat().st_size} bytes)"
    return True, "ok"


def db_version() -> float:
    return DB_PATH.stat().st_mtime if DB_PATH.exists() else 0.0


def _conectar() -> sqlite3.Connection:
    return sqlite3.connect(DB_PATH.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)


def _leer_tabla(sql: str) -> pd.DataFrame:
    con = _conectar()
    try:
        return pd.read_sql_query(sql, con)
    except Exception:
        return pd.DataFrame()
    finally:
        con.close()


def cargar_cafe() -> pd.DataFrame:
    return _leer_tabla("SELECT * FROM cafe_diario ORDER BY fecha ASC")


def cargar_panela_productor() -> pd.DataFrame:
    return _leer_tabla("SELECT * FROM panela_productor ORDER BY fecha_corte DESC, departamento, tipo")


def cargar_panela_mayorista() -> pd.DataFrame:
    return _leer_tabla("SELECT * FROM panela_mayorista ORDER BY fecha DESC, fuente, producto")


def cargar_cargas(limite: int = 30) -> pd.DataFrame:
    return _leer_tabla(f"SELECT * FROM cargas ORDER BY id DESC LIMIT {int(limite)}")
