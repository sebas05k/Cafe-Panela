"""Descarga los boletines semanales de SIPA y saca todo el año de Cundinamarca."""
import re
from datetime import date, timedelta
from io import BytesIO
from urllib.parse import urljoin

import requests
from pypdf import PdfReader

BASE = "https://www.sipa.org.co/wp/wp-content/uploads/"
MESES = "Enero Febrero Marzo Abril Mayo Junio Julio Agosto Septiembre Octubre Noviembre Diciembre".split()
TIPOS = {"corriente": "Corrientes", "especial": "Especiales"}
# el "$" a veces sale pegado detrás del número anterior, así que no se exige
PRECIO = re.compile(r"-\$\s*\d[\d.]*|\$\s*-(?!\$)|\d[\d.]*")
UA = {"User-Agent": "Mozilla/5.0 (precios-panela-vergara)"}


def _num(t):
    d = re.sub(r"\D", "", t)
    return (-1 if t.startswith("-") else 1) * int(d or 0)


def leer_boletin(pdf: bytes, anio: int):
    """[(viernes de la semana, $/kg)]. Lanza ValueError si el formato no cuadra."""
    texto = "\n".join(p.extract_text() or "" for p in PdfReader(BytesIO(pdf)).pages)
    valores, buscando = [], False
    for linea in texto.splitlines():
        buscando = buscando or "CUNDINAMARCA" in linea
        nums = PRECIO.findall(linea)
        if buscando and len(nums) >= 3:
            valores += [_num(n) for n in nums]
            buscando = False
    # La fila termina en: semana anterior, semana actual, variación, promedio anual
    if len(valores) < 4 or abs(valores[-3] - valores[-4] - valores[-2]) > 2:
        raise ValueError("La fila de Cundinamarca no cuadra con la variación")
    semanas = valores[:-2]
    if len(semanas) > 53 or not all(800 <= v <= 35000 for v in semanas):
        raise ValueError("Precios o número de semanas fuera de rango")
    return [(date.fromisocalendar(anio, i, 5).isoformat(), v) for i, v in enumerate(semanas, 1)]


def _nombres(semana, mes, tipo, anio):
    for de in ("", "de_"):
        for fin in (f"_{anio}", ""):
            # sin año en el nombre no se sabe de qué año es: solo para el actual
            if fin or anio == date.today().year:
                yield f"{BASE}{semana}_Semana_{de}{MESES[mes - 1]}_Panelas_{TIPOS[tipo]}{fin}.pdf"


def candidatos(tipo, anio):
    hoy = date.today()
    if anio == hoy.year:
        try:  # primero, los enlaces publicados en la portada
            portada = requests.get("https://www.sipa.org.co/", headers=UA, timeout=30).text
            for h in re.findall(r'href=["\']([^"\']+\.pdf)', portada):
                if f"Panelas_{TIPOS[tipo]}" in h and str(anio) in h:
                    yield urljoin("https://www.sipa.org.co/", h)
        except requests.RequestException:
            pass
        for atras in range(0, 70, 7):
            d = hoy - timedelta(days=atras)
            if d.year == anio:
                yield from _nombres((d.day - 1) // 7 + 1, d.month, tipo, anio)
    else:
        for semana in (5, 4, 3, 2, 1):
            yield from _nombres(semana, 12, tipo, anio)


def descargar(tipo, anio):
    """El boletín que más semanas traiga entre los primeros que se lean bien."""
    mejor, url_mejor, leidos, vistos = [], None, 0, set()
    for url in candidatos(tipo, anio):
        if url in vistos:
            continue
        vistos.add(url)
        try:
            r = requests.get(url, headers=UA, timeout=30)
            if r.status_code != 200 or not r.content.startswith(b"%PDF"):
                continue
            datos = leer_boletin(r.content, anio)
        except Exception as e:  # un PDF raro no debe tumbar los demás
            print(f"  omitido {url}: {e}")
            continue
        leidos += 1
        if len(datos) > len(mejor):
            mejor, url_mejor = datos, url
        if leidos == 3:
            break
    return mejor, url_mejor
