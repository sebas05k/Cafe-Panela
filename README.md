# ☕🍯 Precios de Café y Panela · Vergara, Cundinamarca

Herramienta ciudadana (GitHub Actions + SQLite + Streamlit) pensada para productores de café y panela de **Vergara, Cundinamarca**. Mismo patrón liviano que `precios-sipsa`, en un repositorio independiente.

## Qué incluye hoy

- **☕ Café y calculadora (funcional):**
  - Carga diaria automática desde `federaciondecafeteros.org` (HTML + descubrimiento automático de `precio_cafe.pdf`) y TRM oficial desde Datos Abiertos (`datos.gov.co`, dataset `32sa-8pi3`).
  - Calculadora para celular: ingresa **kilos, arrobas (12,5 kg) o cargas (125 kg)**, **factor de rendimiento (FR)** y un descuento opcional (`$/kg` por acopio/flete) para estimar el pago en 2 segundos.
  - Cuando el PDF oficial trae la tabla por FR, usa esos valores directos; si no, aplica la ecuación base colombiana de trilla (125 kg CPS ≈ 100 kg de almendra + 25 kg de cisco, ajustada por el precio de la pasilla contenida) y lo indica claramente.
- **🍯 Panela (conectores MVP + conversor listo):**
  - Comparador lado a lado entre precio pagado al productor en **Cundinamarca** (`sipa.org.co` · Fedepanela) y mayorista (**Corabastos** / **DANE SIPSA semanal**).
  - Conversor de cajas/bultos a `$/kg` configurable (para no comparar cajas como si fueran kilos).
- **📲 Resumen para WhatsApp:** tarjeta lista para copiar y pegar con el café de hoy vs. ayer, cálculo rápido opcional y último reporte semanal de panela disponible.

## Base inicial incluida

`datos/cafe_panela.db` arranca con las dos referencias verificadas de FedeCafé (`2026-12-17` y `2026-12-18`, marcadas como `origen = semilla_manual`) para que la app muestre comparativo hoy vs. ayer desde el primer arranque. En cuanto corra `scripts/actualizar_cafe.py`, la base se actualiza automáticamente con los datos en vivo.

## Primeros pasos

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt -r requirements-pipeline.txt
python tests/test_agro.py
streamlit run app.py
```

### Probar los conectores a mano

```bash
# Café (en vivo):
python scripts/actualizar_cafe.py

# Café (si quieres validar con un HTML o PDF descargado manualmente):
python scripts/actualizar_cafe.py --pdf ~/Descargas/precio_cafe.pdf

# Panela productor (PDF semanal de sipa.org.co):
python scripts/actualizar_panela_sipa.py --archivo ~/Descargas/sipa_panela.pdf --fecha 2026-12-18

# Panela mayorista (boletín diario Corabastos y/o Excel semanal DANE SIPSA):
python scripts/actualizar_panela_mayorista.py --corabastos ~/Descargas/boletin.pdf --fecha 2026-12-18 --peso-caja 20
python scripts/actualizar_panela_mayorista.py --dane-semanal ~/Descargas/anex-SIPSASemanal.xlsx --fecha 2026-12-18
```

## Publicar en GitHub + Streamlit Cloud

1. Crea un repo nuevo (ej. `cafe-panela-vergara`) y sube **todo el contenido**, incluidas las carpetas ocultas `.github/`, `.streamlit/` y `datos/cafe_panela.db`.
2. Ve a **Settings → Actions → General → Workflow permissions → Read and write**.
3. Lanza **Actions → Actualizar precios de café y panela → Run workflow** para verificar la primera descarga real de FedeCafé + TRM.
4. En <https://share.streamlit.io> crea la app apuntando a `app.py`.

## Aclaración de fuentes y alcance

- El precio oficial de FedeCafé es **de referencia antes de descuentos de cooperativa, acopio o flete** (y antes de primas por cafés especiales).
- Referencia local en Vergara: **COODECAFEC** (Cooperativa Departamental de Cafeteros de Cundinamarca, contacto público `320 4902793`).
- Los conectores de panela (`panela_sipa.py` y `panela_mayorista.py`) se entregan en modo conservador para probar contra los PDFs reales antes de automatizarlos en cron.
