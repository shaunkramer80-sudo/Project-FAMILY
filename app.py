import os, glob
import streamlit as st
import pandas as pd
import numpy as np
import kagglehub
from sklearn.ensemble import HistGradientBoostingRegressor

st.set_page_config(page_title="Project FAMILY", layout="centered")
st.title("Project FAMILY | NBA Brain")
st.caption("1947–2026 ML Engine • Blacklist: 76ers")

@st.cache_resource(show_spinner="Training on 79 years of NBA history...")
def load_brain():
    path = kagglehub.dataset_download(
        "eoinamoore/historical-nba-data-and-player-box-scores"
    )
    files = {
        os.path.basename(f).lower(): f
        for f in glob.glob(os.path.join(path, "*.csv"))
    }
    g = pd.read_csv(files["games.csv"], low_memory=False)
    g.columns = [c.lower() for c in g.columns]

    d_col = next(c for c in g.columns if "date" in c)
    hs = next(c for c in g.columns if "home" in c and "score" in c)
    as_ = next(c for c in g.columns if "away" in c and "score" in c)
    ht = next(
        c for c in g.columns
        if "home" in c and ("name" in c or "team" in c)
        and "id" not in c and "city" not in c
    )
    at = next(
        c for c in g.columns
        if "away" in c and ("name" in c or "team" in c)
        and "id" not in c and "city" not in c
    )

    g["dt"] = pd.to_datetime(g[d_col], errors="coerce", utc=True).dt.tz_localize(None)
    g = g.dropna(subset=["dt", hs, as_]).sort_values("dt").copy()
    g["year"] = g["dt"].dt.year
    g["total"] = g[hs] + g[as_]
    g["margin"] = g[hs] - g[as_]

    h_df = g[["dt", ht, hs, as_]].rename(columns={ht: "team", hs: "pf", as_: "pa"})
    a_df = g[["dt", at, as_, hs]].rename(columns={at: "team", as_: "pf", hs: "pa"})
    tg = pd.concat([h_df, a_df]).sort_values(["team", "dt"])

    tg["pf10"] = tg.groupby("team")["pf"].transform(
        lambda s: s.shift(1).rolling(10, min_periods=3).mean()
    )
    tg["pa10"] = tg.groupby("team")["pa"].transform(
        lambda s: s.shift(1).rolling(10, min_periods=3).mean()
    )
    tg["rest"] = tg.groupby("team")["dt"].diff().dt.days.clip(upper=7).fillna(3)
    tg["b2b"] = (tg["rest"] == 1).astype(int)

    for side, col, pre in [("h", ht, "h_"), ("a", at, "a_")]:
        g = g.merge(
            tg[["dt", "team", "pf10", "pa10", "rest", "b2b"]],
            left_on=["dt", col], right_on=["dt", "team"], how="left"
        ).rename(columns={
            "pf10": f"{pre}pf", "pa10": f"{pre}pa",
            "rest": f"{pre}rest", "b2b": f"{pre}b2b"
        }).drop(columns=["team"])

    feats = ["year", "h_pf", "h_pa", "a_pf", "a_pa", "h_rest", "a_rest", "h_b2b", "a_b2b"]
    g = g.dropna(subset=feats)

    m_tot = HistGradientBoostingRegressor(max_depth=5, learning_rate=0.05, max_iter=200, random_state=42)
    m_mar = HistGradientBoostingRegressor(max_depth=5, learning_rate=0.05, max_iter=200, random_state=42)
    m_tot.fit(g[feats], g["total"])
    m_mar.fit(g[feats], g["margin"])

    recent = tg[tg["dt"] >= tg["dt"].max() - pd.Timedelta(days=120)]
    teams = sorted([t for t in recent["team"].dropna().unique() if "76ers" not in t])
    return m_tot, m_mar, tg, teams, len(g)

m_tot, m_mar, tg, teams, total_games = load_brain()
st.success(f"Brain Ready: {total_games:,} NBA games loaded")

def form(team):
    sub = tg[tg["team"] == team].tail(10)
    return sub["pf"].mean(), sub["pa"].mean()

away = st.selectbox("Away Team", teams, index=teams.index("Spurs") if "Spurs" in teams else 0)
home = st.selectbox("Home Team", teams, index=teams.index("Celtics") if "Celtics" in teams else 1)
neutral = st.checkbox("Neutral Site (e.g. NBA Cup Final)", value=True)
vegas_tot = st.number_input("Vegas Total", value=214.5, step=0.5)
vegas_spr = st.number_input("Home Spread (negative = Home fav)", value=2.5, step=0.5)

if st.button("RUN PREDICTION", type="primary", use_container_width=True):
    a_pf, a_pa = form(away)
    h_pf, h_pa = form(home)

    r1 = pd.DataFrame([{"year": 2026, "h_pf": h_pf, "h_pa": h_pa, "a_pf": a_pf, "a_pa": a_pa, "h_rest": 2, "a_rest": 2, "h_b2b": 0, "a_b2b": 0}])
    if neutral:
        r2 = pd.DataFrame([{"year": 2026, "h_pf": a_pf, "h_pa": a_pa, "a_pf": h_pf, "a_pa": h_pa, "h_rest": 2, "a_rest": 2, "h_b2b": 0, "a_b2b": 0}])
        p_tot = (m_tot.predict(r1)[0] + m_tot.predict(r2)[0]) / 2
        p_mar = (m_mar.predict(r1)[0] - m_mar.predict(r2)[0]) / 2
    else:
        p_tot = m_tot.predict(r1)[0]
        p_mar = m_mar.predict(r1)[0]

    tot_side = "UNDER" if p_tot < vegas_tot else "OVER"
    alt_tot = vegas_tot + 4.5 if tot_side == "UNDER" else vegas_tot - 4.5
    spr_pick = f"{home} {vegas_spr:+.1f}" if (p_mar + vegas_spr) > 0 else f"{away} {-vegas_spr:+.1f}"

    st.divider()
    st.metric("Projected Total", f"{p_tot:.1f}", f"{p_tot - vegas_tot:+.1f} vs Vegas")
    st.metric(f"{home} Margin", f"{p_mar:+.1f}", f"Vegas: {-vegas_spr:+.1f}")
    st.info(f"**TOTAL LEAN:** Alt {tot_side} {alt_tot:.1f}\n\n**SPREAD LEAN:** {spr_pick}")
    st.caption(f"{away} L10: {a_pf:.1f} PF / {a_pa:.1f} PA | {home} L10: {h_pf:.1f} PF / {h_pa:.1f} PA")
