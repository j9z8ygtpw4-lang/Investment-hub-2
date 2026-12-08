import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime

# --- CONFIGURACIÓN DE PANTALLA MÓVIL ---
st.set_page_config(
    page_title="Investment Hub",
    page_icon="📈",
    layout="centered",
    initial_sidebar_state="collapsed"
)

# Estilo visual adaptado a móvil (tarjetas limpias y botones grandes)
st.markdown("""
    <style>
    .block-container { padding-top: 1.2rem; padding-bottom: 3rem; max-width: 600px; }
    .stTabs [data-baseweb="tab-list"] { gap: 6px; justify-content: space-between; }
    .stTabs [data-baseweb="tab"] { padding: 8px 10px; font-size: 14px; font-weight: 600; }
    div[data-testid="stMetricValue"] { font-size: 1.3rem; }
    </style>
""", unsafe_allow_html=True)

# --- LISTA INICIAL DE EMPRESAS (WATCHLIST) ---
if "watchlist" not in st.session_state:
    st.session_state.watchlist = ["PLTR", "DUOL", "HIMS"]

def safe_get(info: dict, key: str, default=0.0):
    val = info.get(key)
    return float(val) if val is not None else default

# --- MOTOR 1: GROWTH (FUNDAMENTAL Y ESCENARIOS) ---
@st.cache_data(ttl=1800, show_spinner=False)
def analizar_growth(ticker: str) -> dict:
    stock = yf.Ticker(ticker)
    info = stock.info
    if not info or ("currentPrice" not in info and "regularMarketPrice" not in info):
        return {"ticker": ticker, "error": True}

    nombre = info.get("shortName", ticker)
    sector = info.get("sector", "No especificado")
    resumen = info.get("longBusinessSummary", "Sin descripción disponible.")
    precio = safe_get(info, "currentPrice") or safe_get(info, "regularMarketPrice")
    mcap = safe_get(info, "marketCap")

    crec_ingresos = safe_get(info, "revenueGrowth") * 100
    crec_beneficios = safe_get(info, "earningsGrowth") * 100
    margen_op = safe_get(info, "operatingMargins") * 100
    margen_neto = safe_get(info, "profitMargins") * 100
    roe = safe_get(info, "returnOnEquity") * 100

    fcf = safe_get(info, "freeCashflow")
    deuda = safe_get(info, "totalDebt")
    caja = safe_get(info, "totalCash")
    deuda_neta = deuda - caja
    fcf_yield = (fcf / mcap * 100) if mcap > 0 else 0.0

    per_actual = safe_get(info, "trailingPE")
    per_futuro = safe_get(info, "forwardPE")

    # Puntuación 0-100
    pts_calidad = (15 if margen_op >= 20 else (8 if margen_op >= 10 else 0)) + (15 if roe >= 18 else (8 if roe >= 10 else 0))
    pts_crec = (15 if crec_ingresos >= 15 else (8 if crec_ingresos >= 7 else 0)) + (15 if crec_beneficios >= 15 else (8 if crec_beneficios >= 7 else 0))
    pts_salud = (10 if fcf > 0 else 0) + (10 if (deuda_neta <= 0 or (fcf > 0 and deuda_neta / fcf < 2.5)) else (5 if (fcf > 0 and deuda_neta / fcf < 4.5) else 0))
    pts_val = (12 if 0 < per_futuro <= 18 else (7 if 18 < per_futuro <= 28 else (3 if 28 < per_futuro <= 38 else 0))) + (8 if fcf_yield >= 4.5 else (4 if fcf_yield >= 2.5 else 0))
    score = pts_calidad + pts_crec + pts_salud + pts_val

    # Escenarios 3 años
    eps_futuro = safe_get(info, "forwardEps")
    if eps_futuro <= 0 and per_actual > 0:
        eps_futuro = precio / per_actual

    tasa_base = max(min(crec_ingresos / 100, 0.25), 0.05)
    escenarios = None
    potencial_base = 0.0

    if eps_futuro > 0:
        p_pes = round((eps_futuro * ((1 + tasa_base * 0.5) ** 2)) * 16, 2)
        p_bas = round((eps_futuro * ((1 + tasa_base) ** 2)) * 22, 2)
        p_opt = round((eps_futuro * ((1 + tasa_base * 1.25) ** 2)) * 28, 2)
        potencial_base = round(((p_bas / precio) - 1) * 100, 1)
        escenarios = {
            "Pesimista": (p_pes, round(((p_pes / precio) - 1) * 100, 1)),
            "Base": (p_bas, potencial_base),
            "Optimista": (p_opt, round(((p_opt / precio) - 1) * 100, 1)),
        }

    if per_futuro == 0:
        estado_val = "Sin beneficios consolidados para PER"
    elif per_futuro < 20 and potencial_base > 25:
        estado_val = "Barata frente a su crecimiento"
    elif per_futuro <= 32 and potencial_base >= 15:
        estado_val = "Valoración razonable"
    else:
        estado_val = "Exigente / Cara hoy"

    if score >= 80 and potencial_base >= 20:
        veredicto = "Oportunidad sólida: alta calidad y potencial."
    elif score >= 65 and potencial_base < 15:
        veredicto = "Gran negocio, pero valoración exigente hoy."
    elif score >= 55:
        veredicto = "Interesante para vigilar en watchlist."
    else:
        veredicto = "Riesgo elevado o fundamentales en consolidación."

    riesgos = []
    if per_futuro > 35:
        riesgos.append("Múltiplo exigente: sensible a cualquier desaceleración.")
    if deuda_neta > 0 and fcf > 0 and (deuda_neta / fcf) > 3:
        riesgos.append("Deuda elevada respecto a su generación de caja.")
    if fcf <= 0:
        riesgos.append("Flujo de caja libre negativo actualmente.")
    if not riesgos:
        riesgos.append("Volatilidad propia de empresas de alto crecimiento y competencia.")

    return {
        "error": False,
        "ticker": ticker,
        "nombre": nombre,
        "sector": sector,
        "precio": round(precio, 2),
        "mcap_B": round(mcap / 1e9, 2),
        "score": score,
        "desglose": {"Calidad": pts_calidad, "Crecimiento": pts_crec, "Salud": pts_salud, "Valoración": pts_val},
        "crec_ingresos": round(crec_ingresos, 1),
        "crec_beneficios": round(crec_beneficios, 1),
        "margen_op": round(margen_op, 1),
        "margen_neto": round(margen_neto, 1),
        "roe": round(roe, 1),
        "fcf_M": round(fcf / 1e6, 1),
        "fcf_yield": round(fcf_yield, 2),
        "deuda_neta_M": round(deuda_neta / 1e6, 1),
        "per_actual": round(per_actual, 1),
        "per_futuro": round(per_futuro, 1),
        "estado_val": estado_val,
        "veredicto": veredicto,
        "escenarios": escenarios,
        "riesgos": riesgos,
        "resumen": resumen[:400] + "..."
    }

# --- MOTOR 2: INCOME (TÉCNICO Y OPCIONES SIN LÍMITE DE CAPITAL) ---
def calcular_rsi(series: pd.Series, periodo: int = 14) -> float:
    delta = series.diff()
    ganancia = delta.clip(lower=0).rolling(window=periodo).mean()
    perdida = -delta.clip(upper=0).rolling(window=periodo).mean()
    rs = ganancia / perdida
    rsi = 100 - (100 / (1 + rs))
    return float(rsi.iloc[-1])

@st.cache_data(ttl=900, show_spinner=False)
def analizar_income(ticker: str) -> list[dict]:
    stock = yf.Ticker(ticker)
    hist = stock.history(period="1y")
    if hist.empty or len(hist) < 50:
        return []

    precio = float(hist["Close"].iloc[-1])
    sma_50 = float(hist["Close"].rolling(50).mean().iloc[-1])
    sma_200 = float(hist["Close"].rolling(200).mean().iloc[-1]) if len(hist) >= 200 else sma_50
    rsi = calcular_rsi(hist["Close"])
    soporte_30d = float(hist["Low"].tail(30).min())

    retornos = np.log(hist["Close"] / hist["Close"].shift(1)).dropna()
    hv_30d = float(retornos.tail(30).std() * np.sqrt(252) * 100)

    if precio > sma_50 and sma_50 > sma_200:
        tendencia = "Alcista consolidada"
    elif precio < sma_50 and rsi < 38:
        tendencia = "Retroceso con sobreventa (posible rebote)"
    elif precio <= soporte_30d * 1.03:
        tendencia = "Apoyándose en soporte de 30 días"
    else:
        tendencia = "Lateral / Consolidación"

    vencimientos = stock.options
    if not vencimientos:
        return []

    oportunidades = []
    hoy = datetime.now()

    for exp_str in vencimientos:
        exp_date = datetime.strptime(exp_str, "%Y-%m-%d")
        dias = (exp_date - hoy).days
        if not (14 <= dias <= 48):
            continue

        try:
            chain = stock.option_chain(exp_str)
            puts = chain.puts
            calls = chain.calls
        except Exception:
            continue

        # 1. Cash-Secured PUT
        puts_f = puts[
            (puts["strike"] <= precio * 0.95) &
            (puts["strike"] >= precio * 0.85) &
            (puts["bid"] > 0.15) &
            (puts["openInterest"] >= 15)
        ]
        for _, row in puts_f.head(3).iterrows():
            strike = float(row["strike"])
            bid, ask = float(row["bid"]), float(row["ask"])
            if ask > 0 and (ask - bid) / ask > 0.35:
                continue

            prima_acc = round((bid + ask) / 2 if ask > 0 else bid, 2)
            prima_tot = round(prima_acc * 100, 2)
            capital = round(strike * 100, 2)
            rent_pct = round((prima_tot / capital) * 100, 2)
            rent_anual = round(rent_pct * (365 / dias), 1)
            dist_pct = round(((precio - strike) / precio) * 100, 1)
            iv = round(float(row.get("impliedVolatility", 0)) * 100, 1)
            perdida_max = round(capital - prima_tot, 2)

            score = min(100, int((rent_anual * 1.3) + (dist_pct * 2.5) + (15 if rsi < 45 else 5) + (10 if iv > hv_30d else 0)))

            oportunidades.append({
                "ticker": ticker,
                "estrategia": "Cash-Secured PUT",
                "vencimiento": exp_str,
                "dias": dias,
                "strike": strike,
                "precio": round(precio, 2),
                "prima": prima_tot,
                "rent_pct": rent_pct,
                "rent_anual": rent_anual,
                "capital": capital,
                "perdida_max": f"{perdida_max:,.2f} $",
                "dist_pct": dist_pct,
                "iv": iv,
                "score": score,
                "por_que": f"Tendencia: {tendencia}. RSI en {round(rsi, 1)} y volatilidad implícita del {iv}% (vs histórica {round(hv_30d, 1)}%).",
                "ganancia": f"Cobras {prima_tot:,.2f} $ ({rent_pct}% en {dias} días) si {ticker} cierra por encima de {strike} $.",
                "riesgo_desc": f"Si cae bajo {strike} $, compras 100 acciones a {round(strike - prima_acc, 2)} $ efectivos. Pérdida máxima teórica: {perdida_max:,.2f} $.",
                "gestion": "Cerrar recomprando la PUT si aseguras el 50%-65% de la prima antes del vencimiento, o aceptar las acciones."
            })

