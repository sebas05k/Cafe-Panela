"""
panela_sipa.py — conector base (MVP) para PDFs semanales/mensuales de SIPA · Fedepanela.

NOTA HONESTA: la estructura exacta de columnas de los PDFs de sipa.org.co puede variar
según el reporte (corriente vs. especial). Este lector extrae de forma conservadora la fila
de Cundinamarca y registra advertencias cuando el formato requiere revisión manual.
"""

from __future__ import annotations

import re
from io import BytesIO

from .cafe_parser import parse_cop, parse_fecha_es

RANGO_PANELA_KG = (800.0, 35_000.0)


def parsear_texto_sipa(texto: str, archivo: str | None = None, tipo_forzado: str | None = None) -> tuple[list[dict], list[str]]:
    advertencias: list[str] = []
    fecha_doc = parse_fecha_es(texto[:3000])
    if not fecha_doc:
        advertencias.append("No se detectó fecha de corte en el PDF de SIPA; usa --fecha AAAA-MM-DD.")

    filas: list[dict] = []
    tipo_actual = tipo_forzado or "corriente"

    for linea in texto.splitlines():
        l = re.sub(r"\s+", " ", linea).strip()
        if not l:
            continue
        low = l.lower()
        if not tipo_forzado:
            if "especial" in low and ("pastilla" in low or "pulverizada" in low or "granulada" in low or "panela" in low):
                tipo_actual = "especial"
            elif "corriente" in low and "panela" in low:
                tipo_actual = "corriente"

        if "cundinamarca" in low:
            nums = [
                parse_cop(m.group(1))
                for m in re.finditer(r"\$?\s*(\d{1,2}\.\d{3}|\d{4,5})", l)
            ]
            validos = [n for n in nums if n is not None and RANGO_PANELA_KG[0] <= n <= RANGO_PANELA_KG[1]]
            if not validos:
                advertencias.append(f"Fila de Cundinamarca sin precio $/kg reconocible: {l!r}")
                continue
            filas.append({
                "fecha_corte": fecha_doc.isoformat() if fecha_doc else None,
                "departamento": "Cundinamarca",
                "tipo": tipo_actual,
                "presentacion": "kg",
                "precio_kg": validos[0],
                "periodo_texto": l[:120],
                "archivo": archivo,
            })

    if not filas:
        advertencias.append("No se encontró fila de Cundinamarca en el PDF de SIPA.")
    return filas, advertencias


def leer_pdf_sipa(pdf_bytes: bytes, archivo: str | None = None, tipo_forzado: str | None = None) -> tuple[list[dict], list[str]]:
    from pypdf import PdfReader

    reader = PdfReader(BytesIO(pdf_bytes))
    texto = "\n".join((p.extract_text() or "") for p in reader.pages)
    return parsear_texto_sipa(texto, archivo=archivo, tipo_forzado=tipo_forzado)
