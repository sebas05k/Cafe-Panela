"""Precios de panela y café para productores de Vergara."""
from datetime import datetime, timedelta, timezone

import pandas as pd
import plotly.express as px
import streamlit as st

from agro import analisis, consultas

st.set_page_config(page_title="Precios Vergara: panela y café", page_icon="🌱")
st.markdown("""<style>
html, body, [data-testid="stMarkdownContainer"] p, label p {font-size:1.15rem}
.precio {background:#FFF3D6;color:#2B1B05;border-radius:14px;padding:1.1rem;text-align:center}
.precio b {display:block;font-size:2.8rem;line-height:1.2}
</style>""", unsafe_allow_html=True)

ok, motivo = consultas.db_valida()
if not ok:
    st.error(f"No se pudieron abrir los precios: {motivo}")
    st.stop()


@st.cache_data
def cargar(version):
    return consultas.cargar_cafe(), consultas.cargar_panela_productor()


cafe, panela = cargar(consultas.db_version())
HOY = datetime.now(timezone(timedelta(hours=-5))).date()


def letrero(titulo, valor, detalle):
    st.markdown(f"<div class='precio'>{titulo}<b>{valor}</b>{detalle}</div>", unsafe_allow_html=True)


def cambio(actual, antes):
    d = actual - antes
    if not d:
        return "Igual que la vez anterior"
    return f"{'▲ Subió' if d > 0 else '▼ Bajó'} {analisis.pesos(abs(d))}"


def aviso(fecha, limite):
    dias = (HOY - fecha.date()).days
    if dias > limite:
        st.warning(f"Ojo: este precio tiene {dias} días. Pregunte antes de vender.")


def grafica(df, **kw):
    meses = st.radio("Ver", [3, 12, 36], format_func={3: "3 meses", 12: "1 año", 36: "3 años"}.get, horizontal=True)
    df = df[df["fecha"] >= pd.Timestamp(HOY) - pd.DateOffset(months=meses)]
    fig = px.line(df, x="fecha", y="precio", labels={"fecha": "", "precio": "Pesos", "tipo": ""}, **kw)
    fig.update_layout(height=320, margin=dict(l=0, r=0, t=10, b=0), separators=",.",
                      legend=dict(orientation="h"))
    fig.update_yaxes(tickformat=",.0f")
    st.plotly_chart(fig)


st.title("Precios en Vergara")
producto = st.radio("¿Qué va a vender?", ["Panela", "Café"], horizontal=True)
mensaje = ""

if producto == "Panela":
    tipo = st.radio("¿Qué panela?", ["corriente", "especial"], horizontal=True,
                    format_func={"corriente": "Corriente", "especial": "Especial (pulverizada o pastilla)"}.get)
    df = panela[panela["departamento"] == "Cundinamarca"].copy()
    df["fecha"] = pd.to_datetime(df["fecha_corte"])
    df = df.rename(columns={"precio_kg": "precio"}).sort_values("fecha")
    serie = df[df["tipo"] == tipo]
    if serie.empty:
        st.info("Todavía no hay precios de esta panela.")
    else:
        u = serie.iloc[-1]
        antes = serie.iloc[-2]["precio"] if len(serie) > 1 else u["precio"]
        f = u["fecha"].strftime("%d/%m/%Y")
        letrero("Un kilo en Cundinamarca", analisis.pesos(u["precio"]), f"{cambio(u['precio'], antes)}<br>Semana del {f}")
        aviso(u["fecha"], 17)
        kilos = st.number_input("¿Cuántos kilos lleva?", min_value=1, value=100, step=10)
        total = analisis.pesos(kilos * u["precio"])
        letrero(f"Por {kilos} kilos serían cerca de", total, "Sin descontar flete ni comisión")
        mensaje = f"Panela {tipo} en Cundinamarca (semana del {f}): {analisis.pesos(u['precio'])} el kilo. Fuente: SIPA Fedepanela."
        st.subheader("Cómo ha cambiado")
        grafica(df, color="tipo")
else:
    res = analisis.resumen_cafe_hoy(cafe)
    if not res:
        st.info("Todavía no hay precios de café.")
    else:
        h, ayer = res["hoy"], res["ayer"]
        fecha = pd.Timestamp(h["fecha"])
        f = fecha.strftime("%d/%m/%Y")
        letrero("Una carga (125 kg, factor 94)", analisis.pesos(h["precio_carga_fr94"]),
                (cambio(h["precio_carga_fr94"], ayer["precio_carga_fr94"]) if ayer is not None else "") + f"<br>Precio del {f}")
        aviso(fecha, 4)
        arrobas = st.number_input("¿Cuántas arrobas lleva?", min_value=1.0, value=10.0, step=1.0)
        fr = st.number_input("Factor de rendimiento (si no lo sabe, deje 94)", 82.0, 110.0, 94.0, 1.0)
        c = analisis.calcular_liquidacion_cafe(
            cantidad=arrobas, unidad="Arrobas (12,5 kg)", fr=fr,
            precio_carga_fr94=float(h["precio_carga_fr94"]),
            pasilla_kg=h.get("pasilla_kg") if pd.notna(h.get("pasilla_kg")) else None,
            tabla_fr=analisis.cargar_tabla_fr(h.get("tabla_fr_json")), descuento_kg=0)
        letrero(f"Por {arrobas:g} arrobas serían cerca de", analisis.pesos(c["total_neto"]), "Sin descontar flete ni comisión")
        mensaje = f"Café pergamino seco ({f}): {analisis.pesos(h['precio_carga_fr94'])} la carga. Fuente: FedeCafé."
        st.subheader("Cómo ha cambiado")
        d = cafe.assign(fecha=pd.to_datetime(cafe["fecha"]), precio=cafe["precio_carga_fr94"]).sort_values("fecha")
        grafica(d)

if mensaje:
    st.subheader("Compartir por WhatsApp")
    st.link_button("Enviar este precio", "https://wa.me/?text=" + __import__("urllib.parse").parse.quote(mensaje))
st.caption("Precios de referencia: el comprador puede pagar distinto. Panela: SIPA Fedepanela. Café: Federación de Cafeteros.")
