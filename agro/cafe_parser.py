"""
cafe_parser.py — extracción defensiva del Precio Interno de Referencia (FedeCafé).

Soporta:
1. HTML de federaciondecafeteros.org (portada, /estadisticas-cafeteras/, /publicaciones/).
2. PDF diario precio_cafe.pdf (carga FR 94, pasilla contenida, Contrato C NY y tabla por FR).

Diseñado con guardas de rango para no guardar números absurdos si FedeCafé cambia el diseño.
"""

from __future__ import annotations

import re
from datetime import date
from io import BytesIO

MESES_ES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
    "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10,
    "noviembre": 11, "diciembre": 12,
}

# Rangos razonables para validación (evitan capturar años, teléfonos o códigos)
RANGO_CARGA = (500_000.0, 12_000_000.0)
RANGO_PASILLA = (1_000.0, 150_000.0)
RANGO_CONTRATO_C = (50.0, 1_200.0)
RANGO_FR = (80, 115)


def limpiar_espacios(texto: str) -> str:
    return re.sub(r"\s+", " ", str(texto or "")).strip()


def parse_cop(texto: str) -> float | None:
    """Convierte '$2.185.000', '2.185.000,00', '2,185,000' -> 2185000.0."""
    s = str(texto or "").strip().replace("$", "").replace("COP", "").replace(" ", "")
    if not s:
        return None
    # Caso con decimales al final (,00 o .00)
    if re.search(r"[.,]\d{2}$", s) and (s.count(".") + s.count(",")) >= 2:
        s = re.sub(r"[.,]\d{2}$", "", s)
    elif re.match(r"^\d+[.,]\d{2}$", s):
        s = s.replace(",", ".")
        try:
            return float(s)
        except ValueError:
            return None
    s = s.replace(".", "").replace(",", "")
    if not s.isdigit():
        return None
    return float(s)


def parse_decimal_es(texto: str) -> float | None:
    """Convierte '286,30' o '286.30' -> 286.3."""
    s = str(texto or "").strip()
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def parse_fecha_es(texto: str) -> date | None:
    """Detecta '18 de diciembre de 2026', 'diciembre 18 de 2026', '18/12/2026' o '2026-12-18'."""
    t = str(texto or "")

    m_iso = re.search(r"(\d{4})-(\d{2})-(\d{2})", t)
    if m_iso:
        try:
            return date(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)))
        except ValueError:
            pass

    m1 = re.search(r"(\d{1,2})\s+de\s+([a-záéíóúñ]+)\s+(?:de|del)\s+(\d{4})", t, re.IGNORECASE)
    if m1:
        mes = MESES_ES.get(m1.group(2).lower())
        if mes:
            try:
                return date(int(m1.group(3)), mes, int(m1.group(1)))
            except ValueError:
                pass

    m2 = re.search(r"([a-záéíóúñ]+)\s+(\d{1,2})\s*(?:,|de)?\s+(\d{4})", t, re.IGNORECASE)
    if m2:
        mes = MESES_ES.get(m2.group(1).lower())
        if mes:
            try:
                return date(int(m2.group(3)), mes, int(m2.group(2)))
            except ValueError:
                pass

    m3 = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", t)
    if m3:
        try:
            return date(int(m3.group(3)), int(m3.group(2)), int(m3.group(1)))
        except ValueError:
            pass

    return None


def _buscar_precio_en_ventana(texto: str, patron: str, rango: tuple[float, float], ventana: int = 180) -> float | None:
    lo, hi = rango
    for m in re.finditer(patron, texto, re.IGNORECASE):
        trozo = texto[m.start(): m.end() + ventana]
        for num_m in re.finditer(r"\$?\s*(\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{2})?|\d{4,8})", trozo):
            val = parse_cop(num_m.group(1))
            if val is not None and lo <= val <= hi:
                return val
    return None


def descubrir_url_pdf(html: str, base_url: str = "https://federaciondecafeteros.org") -> str | None:
    """Busca en el HTML enlaces a precio_cafe.pdf (evita depender de una carpeta fija /2026/03/)."""
    from urllib.parse import urljoin

    patrones = [
        r'href=["\']([^"\']*precio[_-]?cafe[^"\']*\.pdf)["\']',
        r'href=["\']([^"\']*precio[^"\']*interno[^"\']*\.pdf)["\']',
    ]
    for pat in patrones:
        m = re.search(pat, html, re.IGNORECASE)
        if m:
            return urljoin(base_url, m.group(1))
    return None


def html_a_texto(html: str) -> str:
    try:
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        return limpiar_espacios(soup.get_text(" "))
    except Exception:
        sin_scripts = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.IGNORECASE | re.DOTALL)
        sin_tags = re.sub(r"<[^>]+>", " ", sin_scripts)
        return limpiar_espacios(sin_tags)


def parsear_html_fedecafe(html: str) -> dict:
    """
    Extrae precio_carga_fr94, fecha y pdf_url desde el HTML de FedeCafé.
    Devuelve diccionario con lo encontrado (campos ausentes = None) y lista de advertencias.
    """
    texto = html_a_texto(html)
    advertencias: list[str] = []

    precio_carga = _buscar_precio_en_ventana(
        texto,
        r"precio\s+interno\s+(?:de\s+)?referencia",
        RANGO_CARGA,
        ventana=200,
    )
    if precio_carga is None:
        precio_carga = _buscar_precio_en_ventana(
            texto,
            r"carga\s+de\s+125\s*kg",
            RANGO_CARGA,
            ventana=150,
        )

    fecha_doc = None
    for pat in (r"precio\s+interno\s+(?:de\s+)?referencia", r"fecha\s*:"):
        m = re.search(pat, texto, re.IGNORECASE)
        if m:
            fecha_doc = parse_fecha_es(texto[max(0, m.start() - 40): m.end() + 180])
            if fecha_doc:
                break
    if fecha_doc is None:
        fecha_doc = parse_fecha_es(texto[:2500])

    pasilla = _buscar_precio_en_ventana(texto, r"pasilla\s+contenida", RANGO_PASILLA, ventana=100)
    if pasilla is None:
        pasilla = _buscar_precio_en_ventana(texto, r"\bpasilla\b", RANGO_PASILLA, ventana=80)

    contrato_c = None
    for pat in (r"contrato\s+c", r"cierre\s+(?:en\s+)?nueva\s+york", r"bolsa\s+de\s+nueva\s+york"):
        m = re.search(pat, texto, re.IGNORECASE)
        if m:
            trozo = texto[m.start(): m.end() + 120]
            mc = re.search(r"(\d{2,3}[.,]\d{1,2})\s*(?:us)?(?:¢|cent)", trozo, re.IGNORECASE)
            if not mc:
                mc = re.search(r"(\d{2,3}[.,]\d{1,2})", trozo)
            if mc:
                val = parse_decimal_es(mc.group(1))
                if val is not None and RANGO_CONTRATO_C[0] <= val <= RANGO_CONTRATO_C[1]:
                    contrato_c = val
                    break

    pdf_url = descubrir_url_pdf(html)
    if precio_carga is None:
        advertencias.append("No se encontró el precio interno de referencia en el HTML.")
    if fecha_doc is None:
        advertencias.append("No se encontró la fecha de publicación en el HTML.")

    return {
        "fecha": fecha_doc.isoformat() if fecha_doc else None,
        "precio_carga_fr94": precio_carga,
        "pasilla_kg": pasilla,
        "contrato_c_us_lb": contrato_c,
        "pdf_url": pdf_url,
        "advertencias": advertencias,
    }


def extraer_tabla_fr(texto: str) -> dict[int, float]:
    """
    Busca líneas típicas de tabla de factor de rendimiento en precio_cafe.pdf.
    Ejemplo: '94   2.185.000' o '90  $ 2.228.750' o '92,8   2.198.000'.
    """
    tabla: dict[int, float] = {}
    for linea in texto.splitlines():
        l = limpiar_espacios(linea)
        m = re.match(r"^(\d{2,3})\s+\$?\s*(\d{1,3}(?:\.\d{3}){2}(?:,\d{2})?)$", l)
        if not m:
            m = re.search(r"\bFR\s*[:\-]?\s*(\d{2,3})\b[^\d$]{0,12}\$?\s*(\d{1,3}(?:\.\d{3}){2})", l, re.IGNORECASE)
        if not m:
            continue
        fr = int(m.group(1))
        val = parse_cop(m.group(2))
        if RANGO_FR[0] <= fr <= RANGO_FR[1] and val is not None and RANGO_CARGA[0] <= val <= RANGO_CARGA[1]:
            tabla[fr] = val
    # Si solo encontramos 1 o 2 pares sueltos por coincidencia, igual conservamos si incluye 94;
    # si no incluye al menos 3 factores, probablemente no es una tabla completa.
    if len(tabla) < 3 and 94 not in tabla:
        return {}
    return dict(sorted(tabla.items()))


def parsear_texto_pdf_fedecafe(texto_crudo: str) -> dict:
    """Parsea el texto extraído de precio_cafe.pdf (separado para pruebas unitarias puras)."""
    texto = limpiar_espacios(texto_crudo)
    advertencias: list[str] = []

    fecha_doc = parse_fecha_es(texto[:2500])
    precio_carga = _buscar_precio_en_ventana(
        texto, r"precio\s+interno\s+(?:de\s+)?referencia", RANGO_CARGA, ventana=220
    )
    if precio_carga is None:
        precio_carga = _buscar_precio_en_ventana(texto, r"carga\s+de\s+125\s*kg", RANGO_CARGA, ventana=150)

    pasilla = _buscar_precio_en_ventana(texto, r"pasilla\s+contenida", RANGO_PASILLA, ventana=120)
    if pasilla is None:
        pasilla = _buscar_precio_en_ventana(texto, r"\bpasilla\b", RANGO_PASILLA, ventana=90)

    contrato_c = None
    for pat in (r"contrato\s+c", r"nueva\s+york", r"cierre\s+bolsa", r"US¢\s*/\s*lb"):
        m = re.search(pat, texto, re.IGNORECASE)
        if m:
            trozo = texto[m.start(): m.end() + 140]
            mc = re.search(r"(\d{2,3}[.,]\d{1,2})\s*(?:us)?(?:¢|cent|c/lb)?", trozo, re.IGNORECASE)
            if mc:
                val = parse_decimal_es(mc.group(1))
                if val is not None and RANGO_CONTRATO_C[0] <= val <= RANGO_CONTRATO_C[1]:
                    contrato_c = val
                    break

    almacafe = _buscar_precio_en_ventana(texto, r"almacaf[eé]", RANGO_CARGA, ventana=150)
    tabla_fr = extraer_tabla_fr(texto_crudo)
    if precio_carga is None and 94 in tabla_fr:
        precio_carga = tabla_fr[94]

    if precio_carga is None:
        advertencias.append("No se encontró el precio interno FR 94 en el PDF.")
    if contrato_c is None:
        advertencias.append("No se encontró el cierre del Contrato C en el PDF.")
    if pasilla is None:
        advertencias.append("No se encontró el valor de la pasilla en el PDF.")
    if not tabla_fr:
        advertencias.append("No se detectó tabla explícita por factor de rendimiento en el PDF (la calculadora usará fórmula base).")

    return {
        "fecha": fecha_doc.isoformat() if fecha_doc else None,
        "precio_carga_fr94": precio_carga,
        "pasilla_kg": pasilla,
        "contrato_c_us_lb": contrato_c,
        "precio_almacafe": almacafe,
        "tabla_fr": tabla_fr,
        "advertencias": advertencias,
    }


def parsear_pdf_fedecafe(pdf_bytes: bytes) -> dict:
    from pypdf import PdfReader

    reader = PdfReader(BytesIO(pdf_bytes))
    texto = "\n".join((p.extract_text() or "") for p in reader.pages)
    return parsear_texto_pdf_fedecafe(texto)
