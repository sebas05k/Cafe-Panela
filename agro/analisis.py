"""
analisis.py — cálculos puros para café (FR, arrobas, descuentos) y panela (unidades comparables + WhatsApp).
"""

from __future__ import annotations

import json
from datetime import date

import pandas as pd

MESES_CORTOS = {
    1: "ene", 2: "feb", 3: "mar", 4: "abr", 5: "may", 6: "jun",
    7: "jul", 8: "ago", 9: "sep", 10: "oct", 11: "nov", 12: "dic",
}
MESES_LARGOS = {
    1: "enero", 2: "febrero", 3: "marzo", 4: "abril", 5: "mayo", 6: "junio",
    7: "julio", 8: "agosto", 9: "septiembre", 10: "octubre", 11: "noviembre", 12: "diciembre",
}

KG_POR_CARGA = 125.0
KG_POR_ARROBA = 12.5
FR_BASE = 94.0
KG_ALMENDRA_EST = 100.0   # ~80% de 125 kg (merma / cisco ~20%)
KG_EXCELSO_SACO = 70.0


def pesos(n) -> str:
    if n is None or pd.isna(n):
        return "—"
    val = round(float(n))
    if val < 0:
        return "-$" + f"{abs(val):,}".replace(",", ".")
    return "$" + f"{val:,}".replace(",", ".")


def pct(n, signo: bool = True, decimales: int = 1) -> str:
    if n is None or pd.isna(n):
        return "—"
    fmt = f"{{:{'+' if signo else ''}.{decimales}f}}%"
    return fmt.format(float(n) * 100).replace(".", ",")


def fecha_bonita(fecha_iso: str, corta: bool = False) -> str:
    try:
        d = date.fromisoformat(str(fecha_iso)[:10])
    except ValueError:
        return str(fecha_iso)
    if corta:
        return f"{d.day} {MESES_CORTOS[d.month]} {d.year}"
    return f"{d.day} de {MESES_LARGOS[d.month]} de {d.year}"


def convertir_a_kg(cantidad: float, unidad: str) -> float:
    u = unidad.lower()
    if "arroba" in u:
        return float(cantidad) * KG_POR_ARROBA
    if "carga" in u:
        return float(cantidad) * KG_POR_CARGA
    return float(cantidad)


def cargar_tabla_fr(tabla_fr_json: str | None) -> dict[int, float]:
    if not tabla_fr_json or pd.isna(tabla_fr_json):
        return {}
    try:
        raw = json.loads(tabla_fr_json)
        return {int(k): float(v) for k, v in raw.items()}
    except Exception:
        return {}


def precio_carga_por_fr(
    precio_carga_fr94: float,
    fr: float,
    pasilla_kg: float | None = None,
    tabla_fr: dict[int, float] | None = None,
) -> tuple[float, str]:
    """
    Devuelve (precio estimado por carga de 125 kg al factor `fr`, metodo_usado).

    1) Si `tabla_fr` (extraída del PDF oficial de FedeCafé) tiene el FR exacto, lo usa directo.
    2) Si no, aplica la ecuación física de trilla estándar colombiana (125 kg CPS ≈ 100 kg almendra
       + 25 kg cisco; 70 kg excelso por cada FR kg de CPS), ajustando excelso vs. pasilla contenida.
    """
    fr_val = max(80.0, min(120.0, float(fr)))
    if tabla_fr and float(fr_val).is_integer() and int(fr_val) in tabla_fr:
        return float(tabla_fr[int(fr_val)]), "tabla oficial PDF FedeCafé"

    p_pas = float(pasilla_kg) if (pasilla_kg is not None and not pd.isna(pasilla_kg) and pasilla_kg > 0) else 0.0
    e_94 = KG_POR_CARGA * KG_EXCELSO_SACO / FR_BASE
    pas_94 = max(0.0, KG_ALMENDRA_EST - e_94)
    p_excelso_imp = (float(precio_carga_fr94) - pas_94 * p_pas) / e_94

    e_fr = min(KG_ALMENDRA_EST, KG_POR_CARGA * KG_EXCELSO_SACO / fr_val)
    pas_fr = max(0.0, KG_ALMENDRA_EST - e_fr)
    precio_fr = max(0.0, e_fr * p_excelso_imp + pas_fr * p_pas)
    return precio_fr, "estimación por fórmula base (almendra ~80% y pasilla contenida)"


def calcular_liquidacion_cafe(
    cantidad: float,
    unidad: str,
    fr: float,
    precio_carga_fr94: float,
    pasilla_kg: float | None = None,
    tabla_fr: dict[int, float] | None = None,
    descuento_kg: float = 0.0,
) -> dict:
    """Calcula en 2 segundos cuánto deberían pagar aprox. al productor antes o después de acopio/flete."""
    kg = max(0.0, convertir_a_kg(cantidad, unidad))
    cargas = kg / KG_POR_CARGA
    arrobas = kg / KG_POR_ARROBA

    p_carga_fr, metodo = precio_carga_por_fr(precio_carga_fr94, fr, pasilla_kg=pasilla_kg, tabla_fr=tabla_fr)
    p_kg_bruto = p_carga_fr / KG_POR_CARGA
    p_arroba_bruto = p_carga_fr / 10.0

    total_bruto = kg * p_kg_bruto
    desc_total = kg * max(0.0, float(descuento_kg or 0.0))
    total_neto = max(0.0, total_bruto - desc_total)
    diferencia_vs_94 = (p_carga_fr - float(precio_carga_fr94)) * cargas

    return {
        "kg": kg,
        "arrobas": arrobas,
        "cargas": cargas,
        "fr": float(fr),
        "metodo": metodo,
        "precio_carga_fr": p_carga_fr,
        "precio_arroba_fr": p_arroba_bruto,
        "precio_kg_fr": p_kg_bruto,
        "total_bruto": total_bruto,
        "descuento_total": desc_total,
        "total_neto": total_neto,
        "diferencia_vs_94": diferencia_vs_94,
    }


def resumen_cafe_hoy(df_cafe: pd.DataFrame) -> dict:
    """Resume la última cotización disponible frente al día anterior guardado."""
    if df_cafe.empty:
        return {}
    df = df_cafe.sort_values("fecha").reset_index(drop=True)
    hoy = df.iloc[-1]
    ayer = df.iloc[-2] if len(df) >= 2 else None

    diff_cop = None
    diff_pct = None
    if ayer is not None and pd.notna(hoy["precio_carga_fr94"]) and pd.notna(ayer["precio_carga_fr94"]):
        diff_cop = float(hoy["precio_carga_fr94"]) - float(ayer["precio_carga_fr94"])
        if float(ayer["precio_carga_fr94"]) > 0:
            diff_pct = diff_cop / float(ayer["precio_carga_fr94"])

    return {
        "hoy": hoy,
        "ayer": ayer,
        "diff_cop": diff_cop,
        "diff_pct": diff_pct,
        "precio_arroba_94": float(hoy["precio_carga_fr94"]) / 10.0 if pd.notna(hoy["precio_carga_fr94"]) else None,
        "precio_kg_94": float(hoy["precio_carga_fr94"]) / KG_POR_CARGA if pd.notna(hoy["precio_carga_fr94"]) else None,
    }


def equivalencia_panela(precio_presentacion: float | None, peso_kg: float | None) -> dict:
    if precio_presentacion is None or pd.isna(precio_presentacion):
        return {"precio_pres": None, "peso_kg": peso_kg, "precio_kg": None}
    p_kg = (float(precio_presentacion) / float(peso_kg)) if (peso_kg and float(peso_kg) > 0) else None
    return {
        "precio_pres": float(precio_presentacion),
        "peso_kg": float(peso_kg) if peso_kg else None,
        "precio_kg": p_kg,
    }


def texto_whatsapp(
    cafe_res: dict,
    ultimo_panela_prod: pd.DataFrame,
    ultimo_panela_may: pd.DataFrame,
    calc_ejemplo: dict | None = None,
) -> str:
    """Genera un mensaje corto y claro para pegar en WhatsApp (productor de Vergara, Cundinamarca)."""
    lineas = ["*Resumen Agro · Café y Panela (Vergara, Cund.)*"]

    if cafe_res:
        hoy = cafe_res["hoy"]
        ayer = cafe_res["ayer"]
        lineas.append("")
        lineas.append(f"☕ *Café (FedeCafé · {fecha_bonita(hoy['fecha'], corta=True)})*")
        lineas.append(f"• Carga 125 kg (FR 94): *{pesos(hoy['precio_carga_fr94'])}*")
        lineas.append(
            f"• Arroba (12,5 kg): {pesos(cafe_res['precio_arroba_94'])} | Kilo: {pesos(cafe_res['precio_kg_94'])}"
        )
        if cafe_res["diff_cop"] is not None and ayer is not None:
            flecha = "▲ Subió" if cafe_res["diff_cop"] > 0 else ("▼ Bajó" if cafe_res["diff_cop"] < 0 else "• Igual")
            lineas.append(
                f"• Frente al {fecha_bonita(ayer['fecha'], corta=True)}: {flecha} "
                f"{pesos(abs(cafe_res['diff_cop']))} ({pct(cafe_res['diff_pct'])})"
            )
        extras = []
        if pd.notna(hoy.get("contrato_c_us_lb")):
            extras.append(f"Bolsa NY: {float(hoy['contrato_c_us_lb']):.2f} US¢/lb".replace(".", ","))
        if pd.notna(hoy.get("pasilla_kg")):
            extras.append(f"Pasilla: {pesos(hoy['pasilla_kg'])}/kg")
        if pd.notna(hoy.get("trm")):
            extras.append(f"TRM: {pesos(hoy['trm'])}")
        if extras:
            lineas.append("• " + " | ".join(extras))

        if calc_ejemplo:
            lineas.append(
                f"• Cálculo rápido ({calc_ejemplo['kg']:g} kg, FR {calc_ejemplo['fr']:g}): "
                f"*{pesos(calc_ejemplo['total_neto'])}* aprox."
            )

    if not ultimo_panela_prod.empty:
        cundi = ultimo_panela_prod[
            ultimo_panela_prod["departamento"].str.lower().str.contains("cundinamarca", na=False)
        ]
        if not cundi.empty:
            f_c = cundi["fecha_corte"].iloc[0]
            lineas.append("")
            lineas.append(f"🍯 *Panela al productor · Cundinamarca ({fecha_bonita(f_c, corta=True)})*")
            for _, r in cundi[cundi["fecha_corte"] == f_c].iterrows():
                lineas.append(f"• {str(r['tipo']).capitalize()}: *{pesos(r['precio_kg'])}/kg* (SIPA · Fedepanela)")
    else:
        lineas.append("")
        lineas.append("🍯 *Panela (Cundinamarca):* pendiente de cargar el último boletín semanal de SIPA · Fedepanela.")

    if not ultimo_panela_may.empty:
        r = ultimo_panela_may.iloc[0]
        p_kg_txt = f" (~{pesos(r['precio_kg'])}/kg)" if pd.notna(r.get("precio_kg")) else ""
        lineas.append(
            f"• Ref. mayorista ({r['fuente']} · {fecha_bonita(r['fecha'], corta=True)}): "
            f"{r['presentacion']} {pesos(r['precio_presentacion'])}{p_kg_txt}"
        )

    lineas.append("")
    lineas.append("_Referencia informativa antes de acopio y flete. No reemplaza la liquidación de la cooperativa._")
    return "\n".join(lineas)
