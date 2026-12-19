"""
app.py — Precios de Café y Panela para productores (Vergara, Cundinamarca).

Ejecutar en local:   streamlit run app.py
"""

from __future__ import annotations

import html
from datetime import timedelta, timezone

import pandas as pd
import plotly.express as px
import streamlit as st

from agro import analisis, consultas

st.set_page_config(page_title="Café y Panela · Vergara", page_icon="☕", layout="wide")

VERDE = "#2E5A36"
CAFE = "#6D4C41"
MIEL = "#B87318"
ROJO = "#B71C1C"
TZ_BOGOTA = timezone(timedelta(hours=-5))

st.markdown(
    f"""
    <style>
      button[data-baseweb="tab"][aria-selected="true"] {{
        color: {VERDE} !important;
        border-bottom-color: {VERDE} !important;
      }}
      div[data-baseweb="tab-highlight"] {{ background-color: {VERDE} !important; }}
      .hero-box {{
        background: #EEF3EC;
        border: 1px solid #CFDCCF;
        border-left: 5px solid {VERDE};
        border-radius: 10px;
        padding: 0.85rem 1rem;
        margin: 0.35rem 0 1rem 0;
        color: #1B281E;
        line-height: 1.45;
      }}
      .card {{
        background: #FFFFFF;
        border: 1px solid #DCE2D8;
        border-radius: 10px;
        padding: 0.85rem 0.95rem;
        margin-bottom: 0.5rem;
        height: 100%;
      }}
      .card-main {{ border-top: 4px solid {CAFE}; }}
      .card-panela {{ border-top: 4px solid {MIEL}; }}
      .card-lbl {{
        font-size: 0.78rem;
        font-weight: 700;
        text-transform: uppercase;
        color: #4E5B50;
        letter-spacing: 0.02em;
      }}
      .card-val {{
        font-size: 1.65rem;
        font-weight: 800;
        color: #1A221B;
        margin: 0.15rem 0;
        line-height: 1.15;
      }}
      .card-sub {{ font-size: 0.88rem; color: #364538; font-weight: 600; }}
      .card-meta {{ font-size: 0.79rem; color: #5B675D; margin-top: 0.25rem; }}
      .badge-up {{ background: #E8F5E9; color: #2E7D32; padding: 0.14rem 0.5rem; border-radius: 999px; font-size: 0.78rem; font-weight: 700; }}
      .badge-dn {{ background: #FFEBEE; color: {ROJO}; padding: 0.14rem 0.5rem; border-radius: 999px; font-size: 0.78rem; font-weight: 700; }}
      .badge-eq {{ background: #ECEFF1; color: #455A64; padding: 0.14rem 0.5rem; border-radius: 999px; font-size: 0.78rem; font-weight: 700; }}
    </style>
    """,
    unsafe_allow_html=True,
)


def _card(lbl: str, val: str, sub: str, meta: str = "", cls: str = "", badge_html: str = "") -> str:
    m_html = f"<div class='card-meta'>{html.escape(meta)}</div>" if meta else ""
    return (
        f"<div class='card {cls}'>"
        f"<div class='card-lbl'>{html.escape(lbl)}</div>"
        f"<div class='card-val'>{html.escape(val)}</div>"
        f"<div class='card-sub'>{html.escape(sub)}</div>"
        f"{badge_html}{m_html}</div>"
    )


def _hora_bogota(ts_iso) -> str:
    if not ts_iso or pd.isna(ts_iso):
        return "—"
    try:
        dt = pd.Timestamp(ts_iso)
        if dt.tzinfo is None:
            dt = dt.tz_localize("UTC")
        return dt.tz_convert(TZ_BOGOTA).strftime("%d/%m/%Y %I:%M %p")
    except Exception:
        return str(ts_iso)


_ok, _motivo = consultas.db_valida()
if not _ok:
    st.error("No se pudo abrir la base de precios.")
    with st.expander("Detalle técnico"):
        st.write(_motivo)
    st.stop()

V = consultas.db_version()


@st.cache_data(show_spinner="Cargando precios…")
def _cafe(v):
    return consultas.cargar_cafe()


@st.cache_data(show_spinner=False)
def _panela_prod(v):
    return consultas.cargar_panela_productor()


@st.cache_data(show_spinner=False)
def _panela_may(v):
    return consultas.cargar_panela_mayorista()


@st.cache_data(show_spinner=False)
def _cargas(v):
    return consultas.cargar_cargas()


df_cafe = _cafe(V)
df_p_prod = _panela_prod(V)
df_p_may = _panela_may(V)
cafe_res = analisis.resumen_cafe_hoy(df_cafe)

st.title("☕ Café y Panela · Vergara, Cundinamarca")
st.markdown(
    "<div class='hero-box'>"
    "<strong>¿Qué muestra esta herramienta?</strong> El precio oficial de referencia del café pergamino seco "
    "(FedeCafé) con calculadora por kilos/arrobas y factor de rendimiento, junto con el seguimiento de panela "
    "(productor en Cundinamarca vs. mayorista en Corabastos). "
    "<em>No reemplaza el descuento de acopio, flete ni liquidación final de la cooperativa.</em>"
    "</div>",
    unsafe_allow_html=True,
)

tab_cafe, tab_panela, tab_wa = st.tabs(["☕ Café y calculadora", "🍯 Panela (Cundinamarca vs. Corabastos)", "📲 Resumen WhatsApp"])

calc_para_wa = None

# ═════════════════════════ CAFÉ Y CALCULADORA ════════════════════════════════
with tab_cafe:
    if not cafe_res:
        st.info("Todavía no hay cotizaciones de café cargadas en la base de datos.")
    else:
        hoy = cafe_res["hoy"]
        ayer = cafe_res["ayer"]
        f_hoy = analisis.fecha_bonita(hoy["fecha"])

        diff_badge = ""
        if cafe_res["diff_cop"] is not None and ayer is not None:
            d_cop = cafe_res["diff_cop"]
            cls = "badge-up" if d_cop > 0 else ("badge-dn" if d_cop < 0 else "badge-eq")
            flecha = "▲ Subió" if d_cop > 0 else ("▼ Bajó" if d_cop < 0 else "• Sin cambio")
            diff_badge = (
                f"<div style='margin-top:0.35rem'><span class='{cls}'>"
                f"{flecha} {analisis.pesos(abs(d_cop))} ({analisis.pct(cafe_res['diff_pct'])}) "
                f"vs. {analisis.fecha_bonita(ayer['fecha'], corta=True)}</span></div>"
            )

        c1, c2, c3, c4 = st.columns(4)
        with c1:
            st.markdown(
                _card(
                    "Carga 125 kg (FR 94)",
                    analisis.pesos(hoy["precio_carga_fr94"]),
                    f"Referencia FedeCafé · {f_hoy}",
                    meta=f"Arroba: {analisis.pesos(cafe_res['precio_arroba_94'])} · Kilo: {analisis.pesos(cafe_res['precio_kg_94'])}",
                    cls="card-main",
                    badge_html=diff_badge,
                ),
                unsafe_allow_html=True,
            )
        with c2:
            c_txt = (
                f"{float(hoy['contrato_c_us_lb']):.2f} US¢/lb".replace(".", ",")
                if pd.notna(hoy.get("contrato_c_us_lb"))
                else "—"
            )
            st.markdown(
                _card(
                    "Bolsa NY · Contrato C",
                    c_txt,
                    "Referencia internacional",
                    meta="FedeCafé ya lo convierte a pesos en la carga.",
                ),
                unsafe_allow_html=True,
            )
        with c3:
            st.markdown(
                _card(
                    "Pasilla contenida",
                    analisis.pesos(hoy.get("pasilla_kg")),
                    "Por kilo",
                    meta="Se usa al ajustar por factor de rendimiento.",
                ),
                unsafe_allow_html=True,
            )
        with c4:
            trm_txt = analisis.pesos(hoy.get("trm")) if pd.notna(hoy.get("trm")) else "Pendiente"
            st.markdown(
                _card(
                    "TRM del día",
                    trm_txt,
                    "Pesos por dólar",
                    meta="Fuente: Superfinanciera · Datos Abiertos.",
                ),
                unsafe_allow_html=True,
            )

        st.divider()
        st.subheader("🧮 Calculadora rápida de pago (para celular)")
        st.caption(
            "Mete cuántos kilos o arrobas llevas y el factor de rendimiento (FR) que te dio la trilla "
            "para estimar tu pago antes de descuentos de cooperativa o flete."
        )

        tabla_fr = analisis.cargar_tabla_fr(hoy.get("tabla_fr_json"))
        k1, k2, k3, k4 = st.columns([1, 1, 1, 1.1])
        unidad_cafe = k1.selectbox("Unidad", ["Kilos (kg)", "Arrobas (12,5 kg)", "Cargas (125 kg)"], index=1)
        default_cant = 10.0 if "Arrobas" in unidad_cafe else (125.0 if "Kilos" in unidad_cafe else 1.0)
        cantidad = k2.number_input("Cantidad que llevas", min_value=0.1, max_value=50000.0, value=default_cant, step=1.0)
        fr = k3.number_input(
            "Factor de rendimiento (FR)",
            min_value=82.0,
            max_value=110.0,
            value=94.0,
            step=1.0,
            help="Menor número = mejor calidad / mejor rendimiento (ej. 90 rinde más que 94).",
        )
        descuento_kg = k4.number_input(
            "Acopio / flete estimado ($/kg)",
            min_value=0,
            max_value=20000,
            value=0,
            step=50,
            help="Opcional. Déjalo en 0 para ver el valor puro de referencia.",
        )

        calc = analisis.calcular_liquidacion_cafe(
            cantidad=cantidad,
            unidad=unidad_cafe,
            fr=fr,
            precio_carga_fr94=float(hoy["precio_carga_fr94"]),
            pasilla_kg=hoy.get("pasilla_kg") if pd.notna(hoy.get("pasilla_kg")) else None,
            tabla_fr=tabla_fr,
            descuento_kg=descuento_kg,
        )
        calc_para_wa = calc

        r1, r2, r3 = st.columns(3)
        with r1:
            st.markdown(
                _card(
                    "Pago estimado neto" if descuento_kg > 0 else "Pago estimado de referencia",
                    analisis.pesos(calc["total_neto"]),
                    f"{calc['kg']:g} kg ({calc['arrobas']:g} @ · {calc['cargas']:.2f} cargas)".replace(".", ","),
                    meta=f"Descuento aplicado: {analisis.pesos(calc['descuento_total'])}" if descuento_kg > 0 else "Antes de acopio, cooperativa o flete",
                    cls="card-main",
                ),
                unsafe_allow_html=True,
            )
        with r2:
            st.markdown(
                _card(
                    f"Equivalente con FR {calc['fr']:g}",
                    f"{analisis.pesos(calc['precio_carga_fr'])} / carga",
                    f"Arroba: {analisis.pesos(calc['precio_arroba_fr'])} · Kilo: {analisis.pesos(calc['precio_kg_fr'])}",
                    meta=f"Método: {calc['metodo']}",
                ),
                unsafe_allow_html=True,
            )
        with r3:
            dif_txt = analisis.pesos(calc["diferencia_vs_94"])
            sub_dif = "Premio por mejor trilla" if calc["diferencia_vs_94"] > 0 else (
                "Castigo frente a FR 94" if calc["diferencia_vs_94"] < 0 else "Igual a referencia FR 94"
            )
            st.markdown(
                _card(
                    "Diferencia vs. FR 94",
                    dif_txt,
                    sub_dif,
                    meta="A menor FR, menos pergamino se necesita para 70 kg de excelso.",
                ),
                unsafe_allow_html=True,
            )

        with st.expander("📋 Ver tabla rápida por factor de rendimiento (88 a 100)", expanded=False):
            filas_fr = []
            for f_i in [88, 90, 92, 94, 96, 98, 100]:
                pc, met = analisis.precio_carga_por_fr(
                    float(hoy["precio_carga_fr94"]),
                    f_i,
                    pasilla_kg=hoy.get("pasilla_kg") if pd.notna(hoy.get("pasilla_kg")) else None,
                    tabla_fr=tabla_fr,
                )
                filas_fr.append({
                    "Factor (FR)": f_i,
                    "Carga (125 kg)": analisis.pesos(pc),
                    "Arroba (12,5 kg)": analisis.pesos(pc / 10.0),
                    "Kilo": analisis.pesos(pc / 125.0),
                    "Fuente": "PDF oficial" if "PDF" in met else "Estimación base",
                })
            st.dataframe(pd.DataFrame(filas_fr), hide_index=True)

        st.divider()
        st.subheader("📈 Evolución del precio interno (carga 125 kg · FR 94)")
        if df_cafe["fecha"].nunique() < 2:
            st.info("La gráfica aparecerá automáticamente cuando haya dos o más días registrados.")
        else:
            fig = px.line(
                df_cafe,
                x="fecha",
                y="precio_carga_fr94",
                markers=True,
                color_discrete_sequence=[CAFE],
                labels={"fecha": "", "precio_carga_fr94": "$/carga (125 kg)"},
            )
            fig.update_layout(
                height=340,
                margin=dict(l=0, r=0, t=10, b=0),
                separators=",.",
                yaxis=dict(tickprefix="$", tickformat=",.0f"),
            )
            st.plotly_chart(fig)

        st.caption(
            "Referencia local en Vergara: **COODECAFEC** (Cooperativa Departamental de Cafeteros de Cundinamarca · "
            "contacto público: `320 4902793`). El precio en ventanilla puede variar por servicio de acopio o café especial."
        )

# ═════════════════════════ PANELA ════════════════════════════════════════════
with tab_panela:
    st.subheader("Comparador de unidades: productor vs. mayorista")
    st.caption(
        "El precio pagado al productor (SIPA · Fedepanela) y el de Corabastos **no son lo mismo**: "
        "el mayorista incluye empaque, transporte y margen de bodega. Aquí puedes llevar cajas o bultos a **$/kg**."
    )

    p_col1, p_col2 = st.columns(2)
    with p_col1:
        st.markdown("**Pagado al productor · Cundinamarca (SIPA · Fedepanela)**")
        if df_p_prod.empty:
            st.markdown(
                _card(
                    "SIPA · Fedepanela",
                    "Pendiente de carga",
                    "Último boletín semanal de Cundinamarca",
                    meta="Carga el PDF semanal de sipa.org.co con el script actualizar_panela_sipa.py para verlo aquí.",
                    cls="card-panela",
                ),
                unsafe_allow_html=True,
            )
        else:
            for _, r in df_p_prod.head(4).iterrows():
                st.markdown(
                    _card(
                        f"Panela {r['tipo']} · {r['departamento']}",
                        f"{analisis.pesos(r['precio_kg'])}/kg",
                        f"Corte: {analisis.fecha_bonita(r['fecha_corte'], corta=True)}",
                        meta=str(r.get("periodo_texto") or ""),
                        cls="card-panela",
                    ),
                    unsafe_allow_html=True,
                )

    with p_col2:
        st.markdown("**Mayorista · Corabastos / DANE SIPSA**")
        if df_p_may.empty:
            st.markdown(
                _card(
                    "Referencia mayorista",
                    "Pendiente de carga",
                    "Corabastos (diario) o SIPSA semanal (DANE)",
                    meta="Carga tu boletín de Corabastos o Excel semanal del DANE con actualizar_panela_mayorista.py.",
                    cls="card-panela",
                ),
                unsafe_allow_html=True,
            )
        else:
            for _, r in df_p_may.head(4).iterrows():
                peso_txt = f"{float(r['peso_kg_ref']):g} kg" if pd.notna(r.get("peso_kg_ref")) else "peso sin confirmar"
                kg_txt = f"Equiv.: {analisis.pesos(r['precio_kg'])}/kg" if pd.notna(r.get("precio_kg")) else "Indica el peso para comparar $/kg"
                st.markdown(
                    _card(
                        f"{r['fuente']} · {r['presentacion']}",
                        analisis.pesos(r["precio_presentacion"]),
                        kg_txt,
                        meta=f"{analisis.fecha_bonita(r['fecha'], corta=True)} · Presentación: {peso_txt}",
                        cls="card-panela",
                    ),
                    unsafe_allow_html=True,
                )

    st.divider()
    st.markdown("**Conversor rápido de caja / bulto de panela a $/kg**")
    cp1, cp2, cp3 = st.columns([1.2, 1, 1.2])
    precio_caja = cp1.number_input("Precio de la caja o bulto ($)", min_value=0, max_value=1_000_000, value=100_000, step=1_000)
    peso_caja_kg = cp2.number_input(
        "Peso neto real de la caja/bulto (kg)",
        min_value=0.5,
        max_value=200.0,
        value=20.0,
        step=0.5,
        help="Ajusta al peso exacto de tu presentación (ej. caja de 20 unidades de 1 kg = 20 kg, o 24 × 500 g = 12 kg).",
    )
    eq = analisis.equivalencia_panela(precio_caja, peso_caja_kg)
    with cp3:
        st.markdown(
            _card(
                "Equivalente por kilo",
                f"{analisis.pesos(eq['precio_kg'])}/kg",
                f"{analisis.pesos(eq['precio_pres'])} ÷ {peso_caja_kg:g} kg".replace(".", ","),
                meta="Ejemplo ilustrativo editable (no es un precio del día).",
                cls="card-panela",
            ),
            unsafe_allow_html=True,
        )

# ═════════════════════════ WHATSAPP ══════════════════════════════════════════
with tab_wa:
    st.subheader("📲 Mensaje listo para WhatsApp")
    st.caption("Toca el botón de copiar en la esquina superior derecha del recuadro y pégalo en un grupo o chat.")
    incluir_calc = st.checkbox("Incluir mi cálculo rápido de café en el mensaje", value=True)
    msg = analisis.texto_whatsapp(
        cafe_res=cafe_res,
        ultimo_panela_prod=df_p_prod,
        ultimo_panela_may=df_p_may,
        calc_ejemplo=calc_para_wa if incluir_calc else None,
    )
    st.code(msg, language=None)

# ═════════════════════════ INFO TÉCNICA DISCRETA ═════════════════════════════
st.divider()
with st.expander("ℹ️ Registro de actualizaciones y origen de los datos", expanded=False):
    st.caption(
        "Fuentes previstas: FedeCafé (diario), Superfinanciera / Datos Abiertos TRM (diario), "
        "SIPA · Fedepanela (semanal) y Corabastos / DANE SIPSA semanal."
    )
    if not df_cafe.empty:
        st.markdown("**Histórico cargado de café**")
        vis = pd.DataFrame({
            "Fecha": [analisis.fecha_bonita(f, corta=True) for f in df_cafe["fecha"]],
            "Carga FR 94": [analisis.pesos(v) for v in df_cafe["precio_carga_fr94"]],
            "Pasilla / kg": [analisis.pesos(v) for v in df_cafe["pasilla_kg"]],
            "Bolsa NY (US¢/lb)": [f"{float(v):.2f}".replace(".", ",") if pd.notna(v) else "—" for v in df_cafe["contrato_c_us_lb"]],
            "TRM": [analisis.pesos(v) for v in df_cafe["trm"]],
            "Origen": df_cafe["origen"].fillna("—"),
        })
        st.dataframe(vis, hide_index=True)

    cargas = _cargas(V)
    if not cargas.empty:
        st.markdown("**Últimas ejecuciones**")
        cv = pd.DataFrame({
            "Módulo": cargas["modulo"],
            "Fecha ref.": cargas["fecha_ref"].fillna("—"),
            "Estado": cargas["estado"],
            "Detalle": cargas["detalle"].fillna("—"),
            "Actualizado (Bogotá)": [_hora_bogota(t) for t in cargas["cargado_en"]],
        })
        st.dataframe(cv, hide_index=True)
