"""
cafe_fuente.py — descarga diaria desde FedeCafé y TRM desde Datos Abiertos (Superfinanciera).
"""

from __future__ import annotations

import time

USER_AGENT = "Mozilla/5.0 (cafe-panela-vergara; proyecto ciudadano de precios agropecuarios)"

URLS_HTML = [
    "https://federaciondecafeteros.org/estadisticas-cafeteras/",
    "https://federaciondecafeteros.org/publicaciones/",
    "https://federaciondecafeteros.org/",
]
URL_PDF_FALLBACK = "https://federaciondecafeteros.org/wp-content/uploads/2026/03/precio_cafe.pdf"
URL_TRM_API = "https://www.datos.gov.co/resource/32sa-8pi3.json?$order=vigenciadesde%20DESC&$limit=5"


def _get(url: str, timeout: int = 35, reintentos: int = 2):
    import requests

    ultimo = None
    for intento in range(1, reintentos + 1):
        try:
            r = requests.get(url, timeout=timeout, headers={"User-Agent": USER_AGENT})
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            ultimo = e
            if intento < reintentos:
                time.sleep(2 * intento)
    raise RuntimeError(f"Error descargando {url}: {ultimo}")


def descargar_html_fedecafe() -> tuple[str | None, str | None, str]:
    """Prueba las páginas conocidas de FedeCafé. Devuelve (html, url_usada, motivo)."""
    errores = []
    for url in URLS_HTML:
        try:
            r = _get(url)
            if r.text and len(r.text) > 500:
                return r.text, url, "ok"
        except Exception as e:
            errores.append(f"{url}: {e}")
    return None, None, " | ".join(errores) or "Sin respuesta HTML"


def descargar_pdf_fedecafe(url_descubierta: str | None = None) -> tuple[bytes | None, str | None, str]:
    candidatas = []
    if url_descubierta:
        candidatas.append(url_descubierta)
    if URL_PDF_FALLBACK not in candidatas:
        candidatas.append(URL_PDF_FALLBACK)

    errores = []
    for url in candidatas:
        try:
            r = _get(url, timeout=45)
            if r.content.startswith(b"%PDF"):
                return r.content, url, "ok"
            errores.append(f"{url}: no es un PDF válido")
        except Exception as e:
            errores.append(f"{url}: {e}")
    return None, None, " | ".join(errores)


def descargar_trm_reciente() -> tuple[float | None, str | None, str]:
    """Obtiene la TRM más reciente desde datos.gov.co (dataset 32sa-8pi3)."""
    try:
        r = _get(URL_TRM_API, timeout=20, reintentos=2)
        datos = r.json()
        if not isinstance(datos, list) or not datos:
            return None, None, "Respuesta TRM vacía"
        top = datos[0]
        valor = float(top["valor"])
        vigencia = str(top.get("vigenciadesde", ""))[:10]
        return valor, vigencia, "ok"
    except Exception as e:
        return None, None, f"TRM no disponible: {e}"
