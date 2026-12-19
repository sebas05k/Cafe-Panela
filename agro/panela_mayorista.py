"""
panela_mayorista.py — lector base para panela en Corabastos (PDF diario) y DANE SIPSA semanal (.xlsx).
"""

from __future__ import annotations

import re
from io import BytesIO

from .cafe_parser import parse_cop, parse_fecha_es

RANGO_CAJA_MAYORISTA = (5_000.0, 500_000.0)


def parsear_texto_corabastos_panela(texto: str, fecha_iso: str | None = None,
                                    peso_kg_caja: float | None = None,
                                    archivo: str | None = None) -> tuple[list[dict], list[str]]:
    """
    Busca líneas con 'PANELA' en el boletín diario de Corabastos.
    Ejemplo típico: 'PANELA CAJA 20 $100.000 ...'.
    Si no se conoce el peso real en kg de la caja, deja peso_kg_ref=None y precio_kg=None
    para NO comparar una caja como si fuera un kilo.
    """
    advertencias: list[str] = []
    f_doc = fecha_iso or (parse_fecha_es(texto[:2500]).isoformat() if parse_fecha_es(texto[:2500]) else None)
    filas: list[dict] = []

    for linea in texto.splitlines():
        l = re.sub(r"\s+", " ", linea).strip()
        if "panela" not in l.lower():
            continue
        precios = [
            parse_cop(m.group(1))
            for m in re.finditer(r"\$?\s*(\d{1,3}(?:\.\d{3})+)", l)
        ]
        precios_ok = [p for p in precios if p is not None and RANGO_CAJA_MAYORISTA[0] <= p <= RANGO_CAJA_MAYORISTA[1]]
        if not precios_ok:
            continue
        precio_pres = precios_ok[0]
        # Intenta capturar presentación (ej. CAJA 20, BULTO 50, KILO)
        m_pres = re.search(r"(CAJA\s*\d*|BULTO\s*\d*|PAQUETE\s*\d*|KILO|KG|ATADO)", l, re.IGNORECASE)
        pres = m_pres.group(1).upper() if m_pres else "PRESENTACIÓN BOLETÍN"
        peso = peso_kg_caja
        if peso is None and pres in ("KILO", "KG"):
            peso = 1.0
        precio_kg = (precio_pres / peso) if (peso and peso > 0) else None
        filas.append({
            "fecha": f_doc,
            "fuente": "corabastos",
            "producto": "Panela",
            "presentacion": pres,
            "peso_kg_ref": peso,
            "precio_presentacion": precio_pres,
            "precio_kg": precio_kg,
            "archivo": archivo,
        })

    if not filas:
        advertencias.append("No se encontraron filas de panela en el PDF de Corabastos.")
    return filas, advertencias


def leer_pdf_corabastos_panela(pdf_bytes: bytes, fecha_iso: str | None = None,
                               peso_kg_caja: float | None = None,
                               archivo: str | None = None) -> tuple[list[dict], list[str]]:
    from pypdf import PdfReader

    reader = PdfReader(BytesIO(pdf_bytes))
    texto = "\n".join((p.extract_text() or "") for p in reader.pages)
    return parsear_texto_corabastos_panela(texto, fecha_iso=fecha_iso, peso_kg_caja=peso_kg_caja, archivo=archivo)


def leer_excel_sipsa_semanal_panela(origen, fecha_iso: str | None = None,
                                    archivo: str | None = None) -> tuple[list[dict], list[str]]:
    """
    Escanea un anex-SIPSASemanal-*.xlsx buscando filas cuyo texto incluya 'panela'.
    Devuelve las filas de referencia encontradas junto con advertencias si hay ambigüedad.
    """
    from openpyxl import load_workbook

    if isinstance(origen, (bytes, bytearray)):
        origen = BytesIO(origen)
    wb = load_workbook(origen, data_only=True)
    advertencias: list[str] = []
    filas: list[dict] = []

    for nombre_hoja in wb.sheetnames:
        ws = wb[nombre_hoja]
        for r in range(1, ws.max_row + 1):
            celdas = [ws.cell(r, c).value for c in range(1, min(ws.max_column, 12) + 1)]
            texto_fila = " ".join(str(x) for x in celdas if x is not None)
            if "panela" not in texto_fila.lower():
                continue
            nums = [
                float(x) for x in celdas
                if isinstance(x, (int, float)) and not isinstance(x, bool) and 800 <= float(x) <= 35_000
            ]
            if not nums:
                continue
            prod_txt = str(celdas[0] or "Panela").strip()[:80]
            filas.append({
                "fecha": fecha_iso,
                "fuente": "dane_sipsa_semanal",
                "producto": prod_txt,
                "presentacion": "kg (según DANE)",
                "peso_kg_ref": 1.0,
                "precio_presentacion": nums[-1],
                "precio_kg": nums[-1],
                "archivo": archivo or nombre_hoja,
            })

    if not filas:
        advertencias.append("No se encontraron filas de panela con precio en $/kg dentro del Excel semanal.")
    else:
        advertencias.append(
            f"Se detectaron {len(filas)} filas candidatas de panela; revisa que correspondan a la columna de Bogotá/promedio esperada."
        )
    return filas, advertencias
