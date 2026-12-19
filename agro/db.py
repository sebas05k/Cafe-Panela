"""
db.py — almacenamiento SQLite idempotente para café y panela.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS cafe_diario (
    fecha               TEXT PRIMARY KEY,
    precio_carga_fr94   REAL,
    pasilla_kg          REAL,
    contrato_c_us_lb    REAL,
    trm                 REAL,
    precio_almacafe     REAL,
    tabla_fr_json       TEXT,
    fuente_html_ok      INTEGER NOT NULL DEFAULT 0,
    fuente_pdf_ok       INTEGER NOT NULL DEFAULT 0,
    origen              TEXT NOT NULL DEFAULT 'automatico',
    observaciones       TEXT,
    actualizado_en      TEXT
);

CREATE TABLE IF NOT EXISTS panela_productor (
    fecha_corte         TEXT NOT NULL,
    departamento        TEXT NOT NULL,
    tipo                TEXT NOT NULL,   -- 'corriente' o 'especial'
    presentacion        TEXT NOT NULL DEFAULT 'kg',
    precio_kg           REAL,
    periodo_texto       TEXT,
    archivo             TEXT,
    actualizado_en      TEXT,
    PRIMARY KEY (fecha_corte, departamento, tipo, presentacion)
);

CREATE TABLE IF NOT EXISTS panela_mayorista (
    fecha               TEXT NOT NULL,
    fuente              TEXT NOT NULL,   -- 'corabastos' o 'dane_sipsa_semanal'
    producto            TEXT NOT NULL,
    presentacion        TEXT NOT NULL,
    peso_kg_ref         REAL,            -- editable/confirmable para calcular $/kg comparable
    precio_presentacion REAL,
    precio_kg           REAL,
    archivo             TEXT,
    actualizado_en      TEXT,
    PRIMARY KEY (fecha, fuente, producto, presentacion)
);

CREATE TABLE IF NOT EXISTS cargas (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    modulo      TEXT NOT NULL,
    fecha_ref   TEXT,
    estado      TEXT NOT NULL,
    detalle     TEXT,
    archivo     TEXT,
    cargado_en  TEXT NOT NULL
);
"""


def ahora_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def conectar(ruta) -> sqlite3.Connection:
    Path(ruta).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(ruta)
    con.executescript(SCHEMA)
    return con


def guardar_cafe(con: sqlite3.Connection, registro: dict) -> None:
    """
    Guarda o actualiza un día en cafe_diario de forma idempotente.
    Conserva campos ya guardados si el nuevo registro trae None (ej. si falló el PDF pero funcionó el HTML).
    """
    fecha = registro["fecha"]
    existente = con.execute(
        "SELECT precio_carga_fr94, pasilla_kg, contrato_c_us_lb, trm, "
        "precio_almacafe, tabla_fr_json, fuente_html_ok, fuente_pdf_ok, origen, observaciones "
        "FROM cafe_diario WHERE fecha = ?",
        (fecha,),
    ).fetchone()

    tabla_fr_json = registro.get("tabla_fr_json")
    if tabla_fr_json is None and registro.get("tabla_fr"):
        tabla_fr_json = json.dumps(
            {str(k): float(v) for k, v in sorted(registro["tabla_fr"].items())},
            ensure_ascii=False,
        )

    def _merge(nuevo, idx):
        if nuevo is not None:
            return nuevo
        return existente[idx] if existente else None

    precio_carga = _merge(registro.get("precio_carga_fr94"), 0)
    pasilla = _merge(registro.get("pasilla_kg"), 1)
    contrato_c = _merge(registro.get("contrato_c_us_lb"), 2)
    trm = _merge(registro.get("trm"), 3)
    almacafe = _merge(registro.get("precio_almacafe"), 4)
    fr_json = _merge(tabla_fr_json, 5)
    html_ok = max(int(registro.get("fuente_html_ok", 0)), int(existente[6]) if existente else 0)
    pdf_ok = max(int(registro.get("fuente_pdf_ok", 0)), int(existente[7]) if existente else 0)
    origen = registro.get("origen") or (existente[8] if existente else "automatico")
    obs = registro.get("observaciones")
    if not obs and existente:
        obs = existente[9]

    with con:
        con.execute(
            """
            INSERT OR REPLACE INTO cafe_diario (
                fecha, precio_carga_fr94, pasilla_kg, contrato_c_us_lb, trm,
                precio_almacafe, tabla_fr_json, fuente_html_ok, fuente_pdf_ok,
                origen, observaciones, actualizado_en
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                fecha, precio_carga, pasilla, contrato_c, trm,
                almacafe, fr_json, html_ok, pdf_ok,
                origen, obs, ahora_utc(),
            ),
        )


def guardar_panela_productor(con: sqlite3.Connection, filas: list[dict]) -> int:
    if not filas:
        return 0
    ts = ahora_utc()
    with con:
        con.executemany(
            """
            INSERT OR REPLACE INTO panela_productor (
                fecha_corte, departamento, tipo, presentacion, precio_kg,
                periodo_texto, archivo, actualizado_en
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    f["fecha_corte"], f["departamento"], f["tipo"],
                    f.get("presentacion", "kg"), f["precio_kg"],
                    f.get("periodo_texto"), f.get("archivo"), ts,
                )
                for f in filas
            ],
        )
    return len(filas)


def guardar_panela_mayorista(con: sqlite3.Connection, filas: list[dict]) -> int:
    if not filas:
        return 0
    ts = ahora_utc()
    with con:
        con.executemany(
            """
            INSERT OR REPLACE INTO panela_mayorista (
                fecha, fuente, producto, presentacion, peso_kg_ref,
                precio_presentacion, precio_kg, archivo, actualizado_en
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    f["fecha"], f["fuente"], f["producto"], f["presentacion"],
                    f.get("peso_kg_ref"), f.get("precio_presentacion"),
                    f.get("precio_kg"), f.get("archivo"), ts,
                )
                for f in filas
            ],
        )
    return len(filas)


def registrar_carga(con: sqlite3.Connection, modulo: str, fecha_ref: str | None,
                    estado: str, detalle: str, archivo: str | None = None) -> None:
    with con:
        con.execute(
            "INSERT INTO cargas (modulo, fecha_ref, estado, detalle, archivo, cargado_en) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (modulo, fecha_ref, estado, detalle, archivo, ahora_utc()),
        )
