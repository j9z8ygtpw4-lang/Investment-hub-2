import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime

st.set_page_config(page_title="Investment Hub", page_icon="📈", layout="centered")
if "watchlist" not in st.session_state:
    st.session_state.watchlist = ["PLTR", "DUOL", "HIMS"]

def get_val(info, key, default=0.0):
    try:
        v = info.get(key)
        return float(v) if v is not None else default
    except Exception:
        return default

@st.cache_data(ttl=1800, show_spinner=False)
def run_growth(tk):
    try:
        s = yf.Ticker(tk)
        info = s.info or {}
        p = get_val(info, "currentPrice") or get_val(info, "regularMarketPrice")
        if p <= 0:
            h = s.history(period="5d")
            p = float(h["Close"].iloc[-1]) if not h.empty else 0.0
        if p <= 0:
            return {"error": True}

        mcap = get_val(info, "marketCap")
        ci, cb = get_val(info, "revenueGrowth") * 100, get_val(info, "earningsGrowth") * 100
        mo, roe = get_val(info, "operatingMargins") * 100, get_val(info, "returnOnEquity") * 100
        fcf = get_val(info, "freeCashflow")
        dn = get_val(info, "totalDebt") - get_val(info, "totalCash")
        pf = get_val(info, "forwardPE")
        fy = (fcf / mcap * 100) if mcap > 0 else 0.0

        sc = (15 if mo >= 20 else (8 if mo >= 10 else 0)) + (15 if roe >= 18 else (8 if roe >= 10 else 0))
        sc += (15 if ci >= 15 else (8 if ci >= 7 else 0)) + (15 if cb >= 15 else (8 if cb >= 7 else 0))
        sc += (10 if fcf > 0 else 0) + (10 if (dn <= 0 or (fcf > 0 and dn / fcf < 2.5)) else 0)
        sc += (12 if 0 < pf <= 18 else (7 if 18 < pf <= 28 else 3)) + (8 if fy >= 4.5 else (4 if fy >= 2.5 else 0))

        eps = get_val(info, "forwardEps")
        tasa = max(min(ci / 100, 0.25), 0.05)
        esc, pot = None, 0.0
        if eps > 0:
            p1 = round((eps * ((1 + tasa * 0.5) ** 2)) * 16, 2)
            p2 = round((eps * ((1 + tasa) ** 2)) * 22, 2)
            p3 = round((eps * ((1 + tasa * 1.25) ** 2)) * 28, 2)
            pot = round(((p2 / p) - 1) * 100, 1)
            esc = {"Pes": (p1, round(((p1/p)-1)*100, 1)), "Base": (p2, pot), "Opt": (p3, round(((p3/p)-1)*100, 1))}

        ver = "Oportunidad sólida." if (sc >= 75 and pot >= 20) else ("Gran empresa, valoración exigente." if sc >= 65 else "Vigilar en watchlist.")
        return {"error": False, "tk": tk, "nom": info.get("shortName", tk), "p": round(p, 2), "sc": sc, "ci": round(ci, 1), "mo": round(mo, 1), "roe": round(roe, 1), "fcf": round(fcf/1e6, 1), "dn": round(dn/1e6, 1), "pf": round(pf, 1), "ver": ver, "esc": esc}
    except Exception:
        return {"error": True}

@st.cache_data(ttl=900, show_spinner=False)
def run_income(tk):
    try:
        s = yf.Ticker(tk)
        h = s.history(period="6mo")
        if h.empty or len(h) < 30 or not s.options:
            return []
        p = float(h["Close"].iloc[-1])
        delta = h["Close"].diff()
        rs = delta.clip(lower=0).rolling(14).mean() / (-delta.clip(upper=0).rolling(14).mean())
        rsi = round(float((100 - (100 / (1 + rs))).iloc[-1]), 1)

        ops, hoy = [], datetime.now()
        for exp in s.options[:4]:
            dias = (datetime.strptime(exp, "%Y-%m-%d") - hoy).days
            if not (14 <= dias <= 48):
                continue
            ch = s.option_chain(exp)
            for _, r in ch.puts[(ch.puts["strike"] <= p * 0.95) & (ch.puts["strike"] >= p * 0.85) & (ch.puts["bid"] > 0.1)].head(2).iterrows():
                k, bid, ask = float(r["strike"]), float(r["bid"]), float(r["ask"])
                prima = round(((bid + ask) / 2 if ask > 0 else bid) * 100, 2)
                rent = round((prima / (k * 100)) * 100, 2)
                dist = round(((p - k) / p) * 100, 1)
                sc = min(100, int((rent * (365 / dias) * 1.3) + (dist * 2.5) + (15 if rsi < 45 else 5)))
                ops.append({"tk": tk, "est": "Cash-Secured PUT", "dias": dias, "k": k, "prima": prima, "rent": rent, "dist": dist, "sc": sc, "pq": f"RSI en {rsi}, margen de caída del {dist}% hasta strike {k}$.", "gan": f"Cobras {prima}$ ({rent}% en {dias}d) si cierra sobre {k}$.", "rie": f"Si cae bajo {k}$, compras 100 acciones a {round(k - prima/100, 2)}$. Pérdida máx: {round(k*100 - prima, 2)}$.", "ges": "Cerrar recomprando al ganar 50%-65% de la prima."})
            for _, r in ch.calls[(ch.calls["strike"] >= p * 1.05) & (ch.calls["strike"] <= p * 1.15) & (ch.calls["bid"] > 0.1)].head(2).iterrows():
                k, bid, ask = float(r["strike"]), float(r["bid"]), float(r["ask"])
                prima = round(((bid + ask) / 2 if ask > 0 else bid) * 100, 2)
                rent = round((prima / (p * 100)) * 100, 2)
                dist = round(((k - p) / p) * 100, 1)
                sc = min(100, int((rent * (365 / dias) * 1.4) + (dist * 2.2) + (10 if rsi > 60 else 0)))
                ops.append({"tk": tk, "est": "Covered CALL", "dias": dias, "k": k, "prima": prima, "rent": rent, "dist": dist, "sc": sc, "pq": f"RSI en {rsi}, margen de subida del {dist}% hasta {k}$.", "gan": f"Ingresas {prima}$ extra sobre 100 acciones ({rent}% en {dias}d).", "rie": f"Si supera {k}$, vendes tus 100 acciones a {k}$.", "ges": "Cerrar si la prima baja 50% o rolar hacia arriba."})
        return sorted(ops, key=lambda x: x["sc"], reverse=True)
    except Exception:
        return []

st.title("📈 Investment Hub")
t1, t2, t3, t4 = st.tabs(["🏠 Inicio", "🚀 Growth", "💰 Income", "⭐ Lista"])
dg, di = [], []
for tk in st.session_state.watchlist:
    g = run_growth(tk)
    if not g.get("error"):
        dg.append(g)
    di.extend(run_income(tk))
dg.sort(key=lambda x: x["sc"], reverse=True)
di.sort(key=lambda x: x["sc"], reverse=True)

with t1:
    c1, c2 = st.columns(2)
    c1.metric("Empresas", len(st.session_state.watchlist))
    c2.metric("Opciones", len(di))
    for e in dg[:3]:
        with st.container(border=True):
            st.markdown(f"**{e['tk']}** ({e['nom']}) — **{e['sc']}/100** • {e['ver']}")
    for o in di[:3]:
        with st.container(border=True):
            st.markdown(f"**{o['tk']}** • {o['est']} {o['k']}$ ({o['dias']}d) — **+{o['rent']}%** ({o['prima']}$)")

with t2:
    for i, e in enumerate(dg, 1):
        with st.expander(f"#{i} {e['tk']} — {e['sc']}/100 ({e['p']}$)", expanded=(i == 1)):
            st.info(e["ver"])
            c1, c2, c3 = st.columns(3)
            c1.metric("Crec. Ing", f"{e['ci']}%")
            c2.metric("Margen Op", f"{e['mo']}%")
            c3.metric("PER Fut", f"{e['pf']}x")
            c4, c5, c6 = st.columns(3)
            c4.metric("FCF", f"{e['fcf']}M$")
            c5.metric("Deuda Neta", f"{e['dn']}M$")
            c6.metric("ROE", f"{e['roe']}%")
            if e["esc"]:
                e1, e2, e3 = st.columns(3)
                e1.metric("Pesimista", f"{e['esc']['Pes'][0]}$", f"{e['esc']['Pes'][1]}%")
                e2.metric("Base", f"{e['esc']['Base'][0]}$", f"{e['esc']['Base'][1]}%")
                e3.metric("Optimista", f"{e['esc']['Opt'][0]}$", f"{e['esc']['Opt'][1]}%")

with t3:
    fe = st.selectbox("Estrategia", ["Todas", "Cash-Secured PUT", "Covered CALL"])
    ft = st.selectbox("Empresa", ["Todas"] + st.session_state.watchlist)
    for o in [x for x in di if (fe == "Todas" or x["est"] == fe) and (ft == "Todas" or x["tk"] == ft)][:15]:
        with st.expander(f"{o['tk']} | {o['est']} {o['k']}$ ({o['dias']}d) → {o['prima']}$ ({o['rent']}%)"):
            st.markdown(f"**📌 Por qué:** {o['pq']}\n\n**✅ Ganancia:** {o['gan']}\n\n**⚠️ Riesgo:** {o['rie']}\n\n**🛠️ Gestión:** {o['ges']}")

with t4:
    nv = st.text_input("Añadir ticker (ej: NVDA, AAPL)", "").strip().upper()
    if st.button("➕ Añadir", use_container_width=True) and nv and nv not in st.session_state.watchlist:
        st.session_state.watchlist.append(nv)
        st.rerun()
    for tk in st.session_state.watchlist:
        c1, c2 = st.columns([3, 1])
        c1.write(f"**{tk}**")
        if c2.button("🗑️", key=f"d_{tk}"):
            st.session_state.watchlist.remove(tk)
            st.rerun()
