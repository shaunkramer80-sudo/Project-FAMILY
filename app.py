import os, glob
import streamlit as st
import pandas as pd
import numpy as np
import kagglehub
from sklearn.ensemble import HistGradientBoostingRegressor

st.set_page_config(page_title="Project FAMILY", layout="centered")
st.title("Project FAMILY | NBA Brain")
st.caption("1947–2026 ML + Full Box Score & Player Props")

def parse_minutes(series):
    def _conv(val):
        if pd.isna(val):
            return 0.0
        s = str(val).strip()
        if ":" in s:
            parts = s.split(":")
            try:
                return float(parts[0]) + float(parts[1]) / 60.0
            except ValueError:
                return 0.0
        try:
            return float(s)
        except ValueError:
            return 0.0
    return series.map(_conv)

@st.cache_resource(show_spinner="Loading 79 yrs of games & player box scores...")
def load_brain():
    path = kagglehub.dataset_download(
        "eoinamoore/historical-nba-data-and-player-box-scores"
    )
    files = {
        os.path.basename(f).lower(): f
        for f in glob.glob(os.path.join(path, "*.csv"))
    }

    # 1. Load 1947-2026 Games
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

    for col, pre in [(ht, "h_"), (at, "a_")]:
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

    max_dt = tg["dt"].max()
    recent_t = tg[tg["dt"] >= max_dt - pd.Timedelta(days=120)]
    teams = sorted([t for t in recent_t["team"].dropna().unique() if "76ers" not in t])

    # 2. Load recent PlayerStatistics.csv (chunked to stay light on RAM)
    p_df = pd.DataFrame()
    if "playerstatistics.csv" in files:
        p_path = files["playerstatistics.csv"]
        hdr = pd.read_csv(p_path, nrows=0).columns.tolist()
        low = {c.lower(): c for c in hdr}

        def pick(keys):
            for k in keys:
                for lc, orig in low.items():
                    if k in lc:
                        return orig
            return None

        c_dt = pick(["gamedate", "date"])
        c_fn = pick(["firstname"])
        c_ln = pick(["lastname"])
        c_nm = pick(["playername", "name"])
        c_tm = pick(["playerteamname", "teamname", "team"])
        c_min = pick(["numminutes", "minutes", "min"])
        c_pts = pick(["points", "pts"])
        c_fga = pick(["fieldgoalsattempted", "fga"])
        c_3pa = pick(["threepointersattempted", "3pa", "fg3a"])
        c_reb = pick(["reboundstotal", "reb"])
        c_ast = pick(["assists", "ast"])

        use = list({c for c in [c_dt, c_fn, c_ln, c_nm, c_tm, c_min, c_pts, c_fga, c_3pa, c_reb, c_ast] if c})
        cutoff = max_dt - pd.Timedelta(days=60)
        chunks = []
        for ch in pd.read_csv(p_path, usecols=use, chunksize=100000, low_memory=False):
            ch["dt"] = pd.to_datetime(ch[c_dt], errors="coerce", utc=True).dt.tz_localize(None)
            sub = ch[ch["dt"] >= cutoff].copy()
            if len(sub):
                chunks.append(sub)
        if chunks:
            p_df = pd.concat(chunks, ignore_index=True)
            if c_fn and c_ln:
                p_df["player"] = p_df[c_fn].fillna("") + " " + p_df[c_ln].fillna("")
            else:
                p_df["player"] = p_df[c_nm].fillna("Unknown")
            p_df["player"] = p_df["player"].str.strip()
            p_df["team"] = p_df[c_tm].astype(str)
            p_df["min"] = parse_minutes(p_df[c_min]) if c_min else 0.0
            for tgt, src in [("pts", c_pts), ("fga", c_fga), ("tpa", c_3pa), ("reb", c_reb), ("ast", c_ast)]:
                p_df[tgt] = pd.to_numeric(p_df[src], errors="coerce").fillna(0) if src else 0.0
            p_df = p_df[p_df["min"] > 0]

    return m_tot, m_mar, tg, p_df, teams, len(g)

m_tot, m_mar, tg, p_df, teams, total_games = load_brain()
st.success(f"Brain Ready: {total_games:,} NBA games + Player Box Scores")

def team_form(team):
    sub = tg[tg["team"] == team].tail(10)
    return sub["pf"].mean(), sub["pa"].mean()

def get_rotation(team):
    if p_df.empty:
        return pd.DataFrame()
    sub = p_df[p_df["team"].str.contains(team, case=False, na=False)]
    if sub.empty:
        return pd.DataFrame()
    agg = sub.groupby("player", as_index=False).agg(
        gp=("min", "count"),
        min=("min", "mean"),
        pts=("pts", "mean"),
        fga=("fga", "mean"),
        tpa=("tpa", "mean"),
        reb=("reb", "mean"),
        ast=("ast", "mean"),
    )
    return agg[agg["gp"] >= 2].sort_values("min", ascending=False).head(11)

def project_players(rot_df, out_list, target_pts):
    if rot_df.empty:
        return pd.DataFrame()
    act = rot_df[~rot_df["player"].isin(out_list)].head(9).copy()
    if act.empty:
        return pd.DataFrame()
    min_scale = 240.0 / max(act["min"].sum(), 1.0)
    act["MIN"] = (act["min"] * min_scale).clip(upper=42.0).round(1)
    pts_scale = target_pts / max((act["pts"] * min_scale).sum(), 1.0)
    act["PTS"] = (act["pts"] * min_scale * pts_scale).round(1)
    act["FGA"] = (act["fga"] * min_scale * pts_scale).round(1)
    act["3PA"] = (act["tpa"] * min_scale * pts_scale).round(1)
    act["REB"] = (act["reb"] * min_scale).round(1)
    act["AST"] = (act["ast"] * min_scale).round(1)
    return act[["player", "MIN", "PTS", "FGA", "3PA", "REB", "AST"]].rename(columns={"player": "Player"})

def split_quarters(score):
    weights = [0.256, 0.252, 0.248, 0.244]
    qs = [int(round(score * w)) for w in weights]
    qs[3] += int(round(score)) - sum(qs)
    return qs

away = st.selectbox("Away Team", teams, index=teams.index("Spurs") if "Spurs" in teams else 0)
home = st.selectbox("Home Team", teams, index=teams.index("Celtics") if "Celtics" in teams else 1)
neutral = st.checkbox("Neutral Site (e.g. NBA Cup Final)", value=True)
vegas_tot = st.number_input("Vegas Total", value=214.5, step=0.5)
vegas_spr = st.number_input("Home Spread (negative = Home fav)", value=2.5, step=0.5)

a_rot = get_rotation(away)
h_rot = get_rotation(home)

with st.expander("Injury / OUT List (Redistributes Minutes & Shots)"):
    a_out = st.multiselect(f"{away} Players OUT", a_rot["player"].tolist() if not a_rot.empty else [])
    h_out = st.multiselect(f"{home} Players OUT", h_rot["player"].tolist() if not h_rot.empty else [])

if st.button("RUN FULL BOX SCORE", type="primary", use_container_width=True):
    a_pf, a_pa = team_form(away)
    h_pf, h_pa = team_form(home)

    r1 = pd.DataFrame([{"year": 2026, "h_pf": h_pf, "h_pa": h_pa, "a_pf": a_pf, "a_pa": a_pa, "h_rest": 2, "a_rest": 2, "h_b2b": 0, "a_b2b": 0}])
    if neutral:
        r2 = pd.DataFrame([{"year": 2026, "h_pf": a_pf, "h_pa": a_pa, "a_pf": h_pf, "a_pa": h_pa, "h_rest": 2, "a_rest": 2, "h_b2b": 0, "a_b2b": 0}])
        p_tot = (m_tot.predict(r1)[0] + m_tot.predict(r2)[0]) / 2
        p_mar = (m_mar.predict(r1)[0] - m_mar.predict(r2)[0]) / 2
    else:
        p_tot = m_tot.predict(r1)[0]
        p_mar = m_mar.predict(r1)[0]

    h_score = (p_tot + p_mar) / 2
    a_score = (p_tot - p_mar) / 2
    a_qs = split_quarters(a_score)
    h_qs = split_quarters(h_score)

    st.divider()
    st.subheader("Projected Box Score")
    box = pd.DataFrame([
        {"Team": away, "Q1": a_qs[0], "Q2": a_qs[1], "Q3": a_qs[2], "Q4": a_qs[3], "Final": sum(a_qs)},
        {"Team": home, "Q1": h_qs[0], "Q2": h_qs[1], "Q3": h_qs[2], "Q4": h_qs[3], "Final": sum(h_qs)},
    ])
    st.dataframe(box, hide_index=True, use_container_width=True)

    tot_side = "UNDER" if p_tot < vegas_tot else "OVER"
    alt_tot = vegas_tot + 4.5 if tot_side == "UNDER" else vegas_tot - 4.5
    spr_pick = f"{home} {vegas_spr:+.1f}" if (p_mar + vegas_spr) > 0 else f"{away} {-vegas_spr:+.1f}"
    st.info(f"**TOTAL:** {p_tot:.1f} (Alt {tot_side} {alt_tot:.1f})  |  **SPREAD:** {spr_pick}")

    st.subheader(f"{away} Projected Player Props")
    st.dataframe(project_players(a_rot, a_out, sum(a_qs)), hide_index=True, use_container_width=True)

    st.subheader(f"{home} Projected Player Props")
    st.dataframe(project_players(h_rot, h_out, sum(h_qs)), hide_index=True, use_container_width=True)
