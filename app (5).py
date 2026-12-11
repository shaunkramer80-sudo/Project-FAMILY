import os, glob, re
import datetime as dt_mod
import xml.etree.ElementTree as ET
from urllib.parse import quote_plus
import requests
import streamlit as st
import pandas as pd
import numpy as np
import kagglehub
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.preprocessing import StandardScaler
from sklearn.neighbors import NearestNeighbors

st.set_page_config(page_title="Project FAMILY", layout="centered")

# --- MOBILE-FIRST CSS (Flashing Marquee Banner + Clean Cards) ---
st.markdown("""
<style>
@keyframes pulseGlow {
    0% { box-shadow: 0 0 6px #ff4b4b, 0 0 12px #ff9f1c; border-color: #ff4b4b; }
    50% { box-shadow: 0 0 18px #ff9f1c, 0 0 28px #ff4b4b; border-color: #ffdd00; }
    100% { box-shadow: 0 0 6px #ff4b4b, 0 0 12px #ff9f1c; border-color: #ff4b4b; }
}
.marquee-banner {
    background: linear-gradient(135deg, #1a0b0e 0%, #2d1418 50%, #1a1205 100%);
    border: 2px solid #ff4b4b;
    border-radius: 12px;
    padding: 14px 16px;
    margin-bottom: 12px;
    animation: pulseGlow 1.8s infinite;
    text-align: center;
}
.marquee-tag {
    display: inline-block;
    background: #ff4b4b;
    color: #ffffff;
    font-weight: 800;
    font-size: 11px;
    letter-spacing: 1px;
    padding: 3px 9px;
    border-radius: 20px;
    margin-bottom: 6px;
}
.marquee-title {
    font-size: 20px;
    font-weight: 800;
    color: #ffffff;
    margin: 2px 0;
}
.marquee-sub {
    font-size: 13px;
    color: #ffd166;
    font-weight: 600;
}
.score-banner {
    background: #141923;
    border: 1px solid #2b3548;
    border-radius: 12px;
    padding: 14px;
    text-align: center;
    margin: 8px 0 12px 0;
}
.score-big {
    font-size: 26px;
    font-weight: 900;
    color: #ffffff;
    letter-spacing: 0.5px;
}
.score-sub {
    font-size: 13px;
    color: #9aa8c0;
    margin-top: 4px;
}
</style>
""", unsafe_allow_html=True)

# --- HELPERS ---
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

def parse_clock_sec(val):
    if pd.isna(val):
        return None
    s = str(val).strip()
    m = re.match(r"PT(\d+)M([\d.]+)S", s)
    if m:
        return int(m.group(1)) * 60.0 + float(m.group(2))
    if ":" in s:
        parts = s.split(":")
        try:
            return float(parts[0]) * 60.0 + float(parts[1])
        except ValueError:
            return None
    return None

def fast_prior_games(dates_ns, window_days):
    days = dates_ns.astype("int64") // 86_400_000_000_000
    n = len(days)
    if n == 0:
        return np.array([], dtype=np.int32)
    left = np.searchsorted(days, days - window_days, side="left")
    return (np.arange(n) - left).astype(np.int32)

def match_team_name(raw_name, valid_teams):
    if not raw_name:
        return None
    low = raw_name.lower()
    for t in valid_teams:
        if t.lower() in low or low in t.lower():
            return t
    last_word = low.split()[-1]
    for t in valid_teams:
        if last_word in t.lower():
            return t
    return None

@st.cache_data(ttl=900, show_spinner=False)
def fetch_live_nba_slate(valid_teams):
    """Pulls today's live NBA games from ESPN public scoreboard API (no key required)."""
    games = []
    try:
        url = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"
        r = requests.get(url, timeout=6, headers={"User-Agent": "Mozilla/5.0"})
        if r.status_code == 200:
            data = r.json()
            for ev in data.get("events", []):
                comp = ev.get("competitions", [{}])[0]
                comps = comp.get("competitors", [])
                if len(comps) < 2:
                    continue
                home_c = next((c for c in comps if c.get("homeAway") == "home"), comps[0])
                away_c = next((c for c in comps if c.get("homeAway") == "away"), comps[1])
                h_raw = home_c.get("team", {}).get("shortDisplayName", "") or home_c.get("team", {}).get("displayName", "")
                a_raw = away_c.get("team", {}).get("shortDisplayName", "") or away_c.get("team", {}).get("displayName", "")
                if "76ers" in h_raw or "76ers" in a_raw:
                    continue
                h_team = match_team_name(h_raw, valid_teams)
                a_team = match_team_name(a_raw, valid_teams)
                if not h_team or not a_team:
                    continue

                notes = " ".join([n.get("headline", "") for n in comp.get("notes", [])])
                is_cup = any(k in (notes + " " + ev.get("name", "")).lower() for k in ["cup", "final", "championship", "playoff"])
                neutral = bool(comp.get("neutralSite", False) or is_cup)
                status_txt = comp.get("status", {}).get("type", {}).get("shortDetail", "Today")

                vegas_tot = 222.5
                vegas_spr = -2.5
                odds = comp.get("odds", [])
                if odds:
                    o0 = odds[0]
                    if o0.get("overUnder"):
                        try:
                            vegas_tot = float(o0["overUnder"])
                        except ValueError:
                            pass
                    if o0.get("spread") is not None:
                        try:
                            vegas_spr = float(o0["spread"])
                        except ValueError:
                            pass

                games.append({
                    "away": a_team,
                    "home": h_team,
                    "label": notes if notes else ("NBA Cup / Marquee" if is_cup else "NBA Slate"),
                    "time": status_txt,
                    "neutral": neutral,
                    "playoff": is_cup,
                    "vegas_tot": vegas_tot,
                    "vegas_spr": vegas_spr,
                    "featured": is_cup,
                })
    except Exception:
        pass
    return games

@st.cache_data(ttl=1800, show_spinner=False)
def fetch_team_intel(team_name):
    q = quote_plus(f'NBA "{team_name}" quote OR interview OR injury OR "NBA Cup" OR status')
    url = f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
    items = []
    try:
        r = requests.get(url, timeout=6, headers={"User-Agent": "Mozilla/5.0"})
        if r.status_code == 200:
            root = ET.fromstring(r.content)
            for item in root.findall(".//item")[:6]:
                title = item.findtext("title", "").strip()
                link = item.findtext("link", "").strip()
                pub = item.findtext("pubDate", "")[:16]
                if title:
                    items.append({"title": title, "link": link, "date": pub})
    except Exception:
        pass
    return items

def score_intel_feed(items):
    urgency_kw = ["revenge", "matters", "trophy", "banner", "statement", "locked in", "ready", "test", "history", "championship", "returns", "expected to play", "cleared"]
    injury_kw = ["out ", "ruled out", "questionable", "doubtful", "hamstring", "knee", "ankle", "strain", "injury", "blow", "sidelined", "misses"]
    fatigue_kw = ["fatigue", "tired", "slump", "skid", "frustrated", "back-to-back", "struggling"]
    u_hits, i_hits, f_hits = 0, 0, 0
    tagged = []
    for it in items:
        t_low = " " + it["title"].lower() + " "
        tags = []
        if any(k in t_low for k in injury_kw):
            i_hits += 1
            tags.append("INJ")
        if any(k in t_low for k in urgency_kw):
            u_hits += 1
            tags.append("LOCK-IN")
        if any(k in t_low for k in fatigue_kw):
            f_hits += 1
            tags.append("WEAR")
        tagged.append({**it, "tag": "/".join(tags) if tags else "NEWS"})
    net_pulse = float(np.clip(0.4 * u_hits - 0.5 * i_hits - 0.35 * f_hits, -2.0, 2.0))
    return {"items": tagged, "urgency": u_hits, "injury": i_hits, "fatigue": f_hits, "pulse": round(net_pulse, 1)}

@st.cache_resource(show_spinner="Waking up Project FAMILY Brain (1947–2026)...")
def load_brain():
    path = kagglehub.dataset_download("eoinamoore/historical-nba-data-and-player-box-scores")
    files = {os.path.basename(f).lower(): f for f in glob.glob(os.path.join(path, "*"))}

    g = pd.read_csv(files["games.csv"], low_memory=False)
    g.columns = [c.lower() for c in g.columns]

    gid_col = next((c for c in g.columns if "gameid" in c or c == "game_id"), None)
    d_col = next(c for c in g.columns if "date" in c)
    hs = next(c for c in g.columns if "home" in c and "score" in c)
    as_ = next(c for c in g.columns if "away" in c and "score" in c)
    ht = next(c for c in g.columns if "home" in c and ("name" in c or "team" in c) and "id" not in c and "city" not in c)
    at = next(c for c in g.columns if "away" in c and ("name" in c or "team" in c) and "id" not in c and "city" not in c)
    gtype_col = next((c for c in g.columns if "gametype" in c or "type" in c), None)

    g["dt"] = pd.to_datetime(g[d_col], errors="coerce", utc=True).dt.tz_localize(None)
    g = g.dropna(subset=["dt", hs, as_]).sort_values("dt").copy()
    g["gid"] = g[gid_col].astype(str) if gid_col else ""
    g["year"] = g["dt"].dt.year
    g["month"] = g["dt"].dt.month
    g["day_of_year"] = g["dt"].dt.dayofyear
    g["day_of_week"] = g["dt"].dt.dayofweek
    g["day_of_month"] = g["dt"].dt.day
    g["season"] = np.where(g["month"] >= 9, g["year"], g["year"] - 1)
    g["h_pts"] = g[hs].astype(float)
    g["a_pts"] = g[as_].astype(float)
    g["total"] = g["h_pts"] + g["a_pts"]
    g["margin"] = g["h_pts"] - g["a_pts"]
    g["is_playoff"] = g[gtype_col].astype(str).str.contains("playoff|cup|final", case=False, na=False).astype(int) if gtype_col else g["month"].isin([4, 5, 6]).astype(int)

    h_df = g[["dt", "gid", "season", ht, "h_pts", "a_pts"]].rename(columns={ht: "team", "h_pts": "pf", "a_pts": "pa"})
    h_df["is_home"] = 1
    a_df = g[["dt", "gid", "season", at, "a_pts", "h_pts"]].rename(columns={at: "team", "a_pts": "pf", "h_pts": "pa"})
    a_df["is_home"] = 0
    tg = pd.concat([h_df, a_df], ignore_index=True).sort_values(["team", "dt"]).reset_index(drop=True)

    tg["pf10"] = tg.groupby("team")["pf"].transform(lambda s: s.shift(1).rolling(10, min_periods=3).mean())
    tg["pa10"] = tg.groupby("team")["pa"].transform(lambda s: s.shift(1).rolling(10, min_periods=3).mean())
    tg["pf5"] = tg.groupby("team")["pf"].transform(lambda s: s.shift(1).rolling(5, min_periods=2).mean())
    tg["pa5"] = tg.groupby("team")["pa"].transform(lambda s: s.shift(1).rolling(5, min_periods=2).mean())
    tg["net10"] = tg["pf10"] - tg["pa10"]
    tg["pace_proxy"] = tg["pf10"] + tg["pa10"]
    tg["rest"] = tg.groupby("team")["dt"].diff().dt.days.clip(upper=7).fillna(3)
    tg["b2b"] = (tg["rest"] == 1).astype(int)
    tg["gp_season"] = tg.groupby(["team", "season"]).cumcount()

    g7_arr = np.zeros(len(tg), dtype=np.int32)
    g14_arr = np.zeros(len(tg), dtype=np.int32)
    for _, idx in tg.groupby("team", sort=False).groups.items():
        pos = np.asarray(idx)
        dts = tg["dt"].values[pos]
        g7_arr[pos] = fast_prior_games(dts, 7)
        g14_arr[pos] = fast_prior_games(dts, 14)
    tg["g7"] = g7_arr
    tg["g14"] = g14_arr

    merge_cols = ["dt", "team", "pf10", "pa10", "pf5", "pa5", "net10", "pace_proxy", "rest", "b2b", "gp_season", "g7", "g14"]
    tg_dedup = tg[merge_cols].drop_duplicates(subset=["dt", "team"], keep="last")
    for col, pre in [(ht, "h_"), (at, "a_")]:
        g = g.merge(tg_dedup, left_on=["dt", col], right_on=["dt", "team"], how="left").rename(columns={
            "pf10": f"{pre}pf10", "pa10": f"{pre}pa10", "pf5": f"{pre}pf5", "pa5": f"{pre}pa5",
            "net10": f"{pre}net10", "pace_proxy": f"{pre}pace", "rest": f"{pre}rest",
            "b2b": f"{pre}b2b", "gp_season": f"{pre}gp", "g7": f"{pre}g7", "g14": f"{pre}g14"
        }).drop(columns=["team"])

    feats = [
        "year", "month", "day_of_year", "day_of_week", "day_of_month", "is_playoff",
        "h_pf10", "h_pa10", "a_pf10", "a_pa10", "h_pf5", "h_pa5", "a_pf5", "a_pa5",
        "h_net10", "a_net10", "h_pace", "a_pace", "h_rest", "a_rest", "h_b2b", "a_b2b",
        "h_gp", "a_gp", "h_g7", "a_g7", "h_g14", "a_g14"
    ]
    g_model = g.dropna(subset=feats).copy()

    # PURE UNWEIGHTED 1947-2026 FIT
    m_tot = HistGradientBoostingRegressor(max_depth=6, learning_rate=0.04, max_iter=250, random_state=42)
    m_mar = HistGradientBoostingRegressor(max_depth=6, learning_rate=0.04, max_iter=250, random_state=42)
    m_tot.fit(g_model[feats], g_model["total"])
    m_mar.fit(g_model[feats], g_model["margin"])

    twin_feats = ["day_of_year", "day_of_week", "is_playoff", "h_gp", "a_gp", "h_g7", "a_g7", "h_pf10", "h_pa10", "a_pf10", "a_pa10", "h_net10", "a_net10"]
    twins_df = g_model[["dt", "year", ht, at, "h_pts", "a_pts", "total", "margin"] + twin_feats].copy()
    twins_df = twins_df.rename(columns={ht: "home_team", at: "away_team"})
    scaler = StandardScaler()
    nn = NearestNeighbors(n_neighbors=25, metric="euclidean").fit(scaler.fit_transform(twins_df[twin_feats]))

    max_dt = tg["dt"].max()
    recent_t = tg[tg["dt"] >= max_dt - pd.Timedelta(days=120)]
    teams = sorted([t for t in recent_t["team"].dropna().unique() if "76ers" not in t])

    # Load recent PlayerStatistics.csv (60 days)
    p_df = pd.DataFrame()
    if "playerstatistics.csv" in files:
        p_path = files["playerstatistics.csv"]
        hdr = pd.read_csv(p_path, nrows=0).columns.tolist()
        low = {c.lower(): c for c in hdr}
        def pick_p(keys):
            for k in keys:
                for lc, orig in low.items():
                    if k in lc:
                        return orig
            return None
        c_dt, c_fn, c_ln, c_nm = pick_p(["gamedate", "date"]), pick_p(["firstname"]), pick_p(["lastname"]), pick_p(["playername", "name"])
        c_tm, c_min, c_pts = pick_p(["playerteamname", "teamname", "team"]), pick_p(["numminutes", "minutes", "min"]), pick_p(["points", "pts"])
        c_fga, c_3pa, c_reb, c_ast = pick_p(["fieldgoalsattempted", "fga"]), pick_p(["threepointersattempted", "3pa", "fg3a"]), pick_p(["reboundstotal", "reb"]), pick_p(["assists", "ast"])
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
            p_df["player"] = (p_df[c_fn].fillna("") + " " + p_df[c_ln].fillna("")) if (c_fn and c_ln) else p_df[c_nm].fillna("Unknown")
            p_df["player"] = p_df["player"].str.strip()
            p_df["team"] = p_df[c_tm].astype(str)
            p_df["min"] = parse_minutes(p_df[c_min]) if c_min else 0.0
            for tgt, src in [("pts", c_pts), ("fga", c_fga), ("tpa", c_3pa), ("reb", c_reb), ("ast", c_ast)]:
                p_df[tgt] = pd.to_numeric(p_df[src], errors="coerce").fillna(0) if src else 0.0
            p_df = p_df[p_df["min"] > 0]

    pbp_path = files.get("playbyplay.parquet", None)
    return m_tot, m_mar, tg, p_df, twins_df, scaler, nn, teams, len(g_model), pbp_path

@st.cache_data(ttl=3600, show_spinner=False)
def extract_team_pbp_waves(pbp_path, team_name, game_id_home_map):
    if not pbp_path or not game_id_home_map:
        return None
    try:
        import pyarrow.parquet as pq
        low = {c.lower(): c for c in pq.read_schema(pbp_path).names}
        def pick(keys):
            for k in keys:
                for lc, orig in low.items():
                    if k == lc or k in lc:
                        return orig
            return None
        c_gid, c_per, c_clk, c_sh, c_sa = pick(["gameid", "game_id"]), pick(["period", "quarter"]), pick(["clock", "pctimestring"]), pick(["scorehome", "homescore"]), pick(["scoreaway", "awayscore"])
        if not all([c_gid, c_per, c_sh, c_sa]):
            return None
        use = [c for c in [c_gid, c_per, c_clk, c_sh, c_sa] if c]
        gids_str = list(game_id_home_map.keys())
        gids_int = [int(float(x)) for x in gids_str if x.replace(".", "", 1).isdigit()]
        df = pd.DataFrame()
        for vals in [gids_int, gids_str]:
            if not vals:
                continue
            try:
                tbl = pq.read_table(pbp_path, columns=use, filters=[(c_gid, "in", vals)])
                if tbl.num_rows > 0:
                    df = tbl.to_pandas()
                    break
            except Exception:
                continue
        if df.empty:
            return None
        df["gid_s"] = df[c_gid].astype(str).str.replace(r"\.0$", "", regex=True)
        df["per"] = pd.to_numeric(df[c_per], errors="coerce")
        df["sh"] = pd.to_numeric(df[c_sh], errors="coerce")
        df["sa"] = pd.to_numeric(df[c_sa], errors="coerce")
        df = df.dropna(subset=["per"]).copy()
        df["sec_rem"] = df[c_clk].map(parse_clock_sec) if c_clk else np.nan
        q_rows, first5_list, last5_list = [], [], []
        for gid_s, grp in df.groupby("gid_s"):
            is_h = game_id_home_map.get(gid_s, game_id_home_map.get(gid_s.zfill(10), None))
            if is_h is None:
                continue
            sc_col = "sh" if is_h == 1 else "sa"
            grp = grp.dropna(subset=[sc_col])
            end_sc = {q: float(grp[grp["per"] == q][sc_col].max()) for q in [1, 2, 3, 4] if not grp[grp["per"] == q].empty}
            if len(end_sc) == 4:
                q1, q2, q3, q4 = end_sc[1], max(0.0, end_sc[2] - end_sc[1]), max(0.0, end_sc[3] - end_sc[2]), max(0.0, end_sc[4] - end_sc[3])
                if q1 + q2 + q3 + q4 >= 60:
                    q_rows.append([q1, q2, q3, q4])
                q1g = grp[(grp["per"] == 1) & (grp["sec_rem"].notna())]
                if not q1g.empty:
                    early = q1g[q1g["sec_rem"] >= 420.0]
                    first5_list.append(float(early[sc_col].max()) if not early.empty else q1 * 0.42)
                q4g = grp[(grp["per"] == 4) & (grp["sec_rem"].notna())]
                if not q4g.empty:
                    b5 = q4g[q4g["sec_rem"] > 300.0]
                    sc5 = float(b5[sc_col].max()) if not b5.empty else end_sc[3]
                    last5_list.append(max(0.0, end_sc[4] - sc5))
        if len(q_rows) < 3:
            return None
        arr = np.array(q_rows)
        q_means = arr.mean(axis=0)
        return {
            "q_means": q_means,
            "q_stds": np.clip(arr.std(axis=0), 3.5, 9.0),
            "q_shares": q_means / max(q_means.sum(), 1.0),
            "first5_avg": float(np.mean(first5_list)) if first5_list else float(q_means[0] * 0.43),
            "last5_avg": float(np.mean(last5_list)) if last5_list else float(q_means[3] * 0.46),
        }
    except Exception:
        return None

m_tot, m_mar, tg, p_df, twins_df, scaler, nn, teams, total_games, pbp_path = load_brain()

def team_state_for_date(team, game_dt):
    sub = tg[(tg["team"] == team) & (tg["dt"] < game_dt)].sort_values("dt")
    l10, l5 = sub.tail(10), sub.tail(5)
    pf10, pa10 = l10["pf"].mean(), l10["pa"].mean()
    pf5, pa5 = l5["pf"].mean(), l5["pa"].mean()
    season_yr = game_dt.year if game_dt.month >= 9 else game_dt.year - 1
    gp_season = int((sub["season"] == season_yr).sum())
    g7 = int((sub["dt"] >= game_dt - pd.Timedelta(days=7)).sum())
    g14 = int((sub["dt"] >= game_dt - pd.Timedelta(days=14)).sum())
    rest = int(min((game_dt - sub["dt"].max()).days, 7)) if len(sub) else 3
    gid_map = {str(r.gid).replace(".0", ""): int(r.is_home) for r in sub.tail(15).itertuples() if r.gid and str(r.gid) != "nan"}
    return {
        "pf10": pf10, "pa10": pa10, "pf5": pf5, "pa5": pa5,
        "net10": pf10 - pa10, "pace": pf10 + pa10,
        "gp": gp_season, "g7": g7, "g14": g14, "rest": rest, "b2b": 1 if rest == 1 else 0,
        "gid_map": gid_map
    }

def get_quarter_profile(team, st_dict):
    pbp = extract_team_pbp_waves(pbp_path, team, st_dict["gid_map"])
    if pbp is not None:
        return pbp
    shares = np.array([0.262, 0.238, 0.258, 0.242])
    q_means = shares * st_dict["pf10"]
    return {"q_means": q_means, "q_stds": np.array([5.8, 5.4, 6.1, 6.4]), "q_shares": shares, "first5_avg": float(q_means[0] * 0.44), "last5_avg": float(q_means[3] * 0.47)}

def get_rotation(team, game_dt):
    if p_df.empty:
        return pd.DataFrame()
    sub = p_df[p_df["team"].str.contains(team, case=False, na=False)].copy()
    if sub.empty:
        return pd.DataFrame()
    sub14 = sub[sub["dt"] >= game_dt - pd.Timedelta(days=14)]
    load14 = sub14.groupby("player", as_index=False).agg(min14=("min", "sum"))
    agg = sub.groupby("player", as_index=False).agg(
        gp=("min", "count"), min=("min", "mean"), pts=("pts", "mean"),
        fga=("fga", "mean"), tpa=("tpa", "mean"), reb=("reb", "mean"), ast=("ast", "mean")
    ).merge(load14, on="player", how="left").fillna({"min14": 0.0})
    return agg[agg["gp"] >= 2].sort_values("min", ascending=False).head(11)

def realistic_player_box(rot_df, out_list, target_pts, scenario, playoff_mode):
    """Whole-number, realistic NBA box score that sums cleanly to the team's projected score."""
    if rot_df.empty:
        return pd.DataFrame()
    n_rot = 8 if playoff_mode else 9
    act = rot_df[~rot_df["player"].isin(out_list)].head(n_rot).copy().reset_index(drop=True)
    if act.empty:
        return pd.DataFrame()
    if playoff_mode and len(act) >= 5:
        act.loc[:4, "min"] = act.loc[:4, "min"] * 1.08

    # Scenario flavor on star usage
    if scenario == "Aggressive" and len(act) >= 2:
        act.loc[:1, "pts"] = act.loc[:1, "pts"] * 1.12
        act.loc[:1, "fga"] = act.loc[:1, "fga"] * 1.10
    elif scenario == "Conservative" and len(act) >= 2:
        act.loc[:1, "pts"] = act.loc[:1, "pts"] * 0.94

    min_scale = 240.0 / max(act["min"].sum(), 1.0)
    raw_min = np.clip(act["min"] * min_scale, 8.0, 42.0)
    int_min = np.rint(raw_min).astype(int)
    # Adjust top starter slightly so team minutes sum to 240
    int_min[0] += int(240 - int_min.sum())

    pts_scale = target_pts / max((act["pts"] * min_scale).sum(), 1.0)
    raw_pts = act["pts"] * min_scale * pts_scale
    int_pts = np.rint(raw_pts).astype(int)
    # Reconcile rounding diff onto the leading scorer so player PTS == Team Final Score
    int_pts[0] += int(target_pts - int_pts.sum())
    int_pts = np.clip(int_pts, 0, None)

    int_fga = np.rint(act["fga"] * min_scale * pts_scale).astype(int)
    int_3pa = np.minimum(np.rint(act["tpa"] * min_scale * pts_scale).astype(int), int_fga)
    int_reb = np.rint(act["reb"] * min_scale).astype(int)
    int_ast = np.rint(act["ast"] * min_scale).astype(int)

    return pd.DataFrame({
        "Player": act["player"],
        "MIN": int_min,
        "PTS": int_pts,
        "REB": int_reb,
        "AST": int_ast,
        "FGA": int_fga,
        "3PA": int_3pa,
    })

def run_game_engine(away, home, game_dt, neutral, playoff_mode, vegas_tot, vegas_spr, scenario, boost_50, a_out, h_out):
    a_st = team_state_for_date(away, game_dt)
    h_st = team_state_for_date(home, game_dt)
    a_prof = get_quarter_profile(away, a_st)
    h_prof = get_quarter_profile(home, h_st)
    is_po = 1 if playoff_mode else 0
    doy, dow, dom, mon = game_dt.dayofyear, game_dt.dayofweek, game_dt.day, game_dt.month

    intel_a = score_intel_feed(fetch_team_intel(away))
    intel_h = score_intel_feed(fetch_team_intel(home))
    psych_shift = round(intel_h["pulse"] - intel_a["pulse"], 1)

    r1 = pd.DataFrame([{
        "year": game_dt.year, "month": mon, "day_of_year": doy, "day_of_week": dow, "day_of_month": dom, "is_playoff": is_po,
        "h_pf10": h_st["pf10"], "h_pa10": h_st["pa10"], "a_pf10": a_st["pf10"], "a_pa10": a_st["pa10"],
        "h_pf5": h_st["pf5"], "h_pa5": h_st["pa5"], "a_pf5": a_st["pf5"], "a_pa5": a_st["pa5"],
        "h_net10": h_st["net10"], "a_net10": a_st["net10"], "h_pace": h_st["pace"], "a_pace": a_st["pace"],
        "h_rest": h_st["rest"], "a_rest": a_st["rest"], "h_b2b": h_st["b2b"], "a_b2b": a_st["b2b"],
        "h_gp": h_st["gp"], "a_gp": a_st["gp"], "h_g7": h_st["g7"], "a_g7": a_st["g7"], "h_g14": h_st["g14"], "a_g14": a_st["g14"],
    }])
    if neutral:
        r2 = pd.DataFrame([{
            "year": game_dt.year, "month": mon, "day_of_year": doy, "day_of_week": dow, "day_of_month": dom, "is_playoff": is_po,
            "h_pf10": a_st["pf10"], "h_pa10": a_st["pa10"], "a_pf10": h_st["pf10"], "a_pa10": h_st["pa10"],
            "h_pf5": a_st["pf5"], "h_pa5": a_st["pa5"], "a_pf5": h_st["pf5"], "a_pa5": h_st["pa5"],
            "h_net10": a_st["net10"], "a_net10": h_st["net10"], "h_pace": a_st["pace"], "a_pace": h_st["pace"],
            "h_rest": a_st["rest"], "a_rest": h_st["rest"], "h_b2b": a_st["b2b"], "a_b2b": h_st["b2b"],
            "h_gp": a_st["gp"], "a_gp": h_st["gp"], "h_g7": a_st["g7"], "a_g7": h_st["g7"], "h_g14": a_st["g14"], "a_g14": h_st["g14"],
        }])
        base_tot = (m_tot.predict(r1)[0] + m_tot.predict(r2)[0]) / 2
        base_mar = (m_mar.predict(r1)[0] - m_mar.predict(r2)[0]) / 2 + psych_shift
    else:
        base_tot = m_tot.predict(r1)[0]
        base_mar = m_mar.predict(r1)[0] + psych_shift

    # Scenario adjustments
    if scenario == "Conservative":
        p_tot = base_tot - 4.0
        p_mar = base_mar * 0.80
        alt_cushion = 7.5
        spr_cushion = 4.5
    elif scenario == "Aggressive":
        p_tot = base_tot + 6.0
        p_mar = base_mar * 1.35
        alt_cushion = 1.5
        spr_cushion = -2.5
    else:  # Most Likely
        p_tot = base_tot
        p_mar = base_mar
        alt_cushion = 4.5
        spr_cushion = 0.0

    h_score = int(round((p_tot + p_mar) / 2))
    a_score = int(round((p_tot - p_mar) / 2))
    if h_score == a_score:
        h_score += 1 if p_mar >= 0 else -1

    # Realistic Quarter Waves (whole numbers)
    proj_margin = abs(h_score - a_score)
    a_sh, h_sh = a_prof["q_shares"].copy(), h_prof["q_shares"].copy()
    if proj_margin <= 6:
        a_sh[3] += 0.020
        h_sh[3] += 0.020
    elif proj_margin >= 13:
        a_sh[3] -= 0.020
        h_sh[3] -= 0.020
    if playoff_mode:
        a_sh[0] -= 0.008
        h_sh[0] -= 0.008
        a_sh[2] += 0.010
        h_sh[2] += 0.010
    a_sh /= a_sh.sum()
    h_sh /= h_sh.sum()

    def to_qs(pts, sh):
        qs = [int(round(pts * w)) for w in sh]
        qs[3] += pts - sum(qs)
        return qs

    a_qs = to_qs(a_score, a_sh)
    h_qs = to_qs(h_score, h_sh)

    # 1,000-Sim Quarter Monte Carlo (anchored to base_tot/base_mar for true probabilities)
    rng = np.random.default_rng(42)
    b_h = (base_tot + base_mar) / 2
    b_a = (base_tot - base_mar) / 2
    pace_shock = rng.normal(0.0, 2.2, size=(1000, 4))
    a_sim_q = rng.normal(b_a * a_sh, a_prof["q_stds"] * 0.85, size=(1000, 4)) + pace_shock
    h_sim_q = rng.normal(b_h * h_sh, h_prof["q_stds"] * 0.85, size=(1000, 4)) + pace_shock
    comb_sim = a_sim_q.sum(axis=1) + h_sim_q.sum(axis=1)
    mar_sim = h_sim_q.sum(axis=1) - a_sim_q.sum(axis=1)

    tot_side = "UNDER" if p_tot < vegas_tot else "OVER"
    alt_tot = (vegas_tot + alt_cushion) if tot_side == "UNDER" else (vegas_tot - alt_cushion)
    alt_tot = round(alt_tot * 2) / 2  # keep clean .5 sportsbook line
    alt_tot_hit = int(round(((comb_sim < alt_tot).mean() if tot_side == "UNDER" else (comb_sim > alt_tot).mean()) * 100))

    fav_is_home = (mar_sim + vegas_spr).mean() >= 0
    pick_team = home if fav_is_home else away
    base_pick_spr = vegas_spr if fav_is_home else -vegas_spr
    adj_spr = round((base_pick_spr + spr_cushion) * 2) / 2
    if fav_is_home:
        cov_pct = int(round(((mar_sim + adj_spr) > 0).mean() * 100))
    else:
        cov_pct = int(round(((-mar_sim + adj_spr) > 0).mean() * 100))

    win_team = home if (mar_sim > 0).mean() >= 0.5 else away
    win_pct = int(round(max((mar_sim > 0).mean(), (mar_sim < 0).mean()) * 100))

    # Historical Twins (for Under-the-Hood expander)
    q1 = np.array([[doy, dow, is_po, h_st["gp"], a_st["gp"], h_st["g7"], a_st["g7"], h_st["pf10"], h_st["pa10"], a_st["pf10"], a_st["pa10"], h_st["net10"], a_st["net10"]]])
    _, idxs = nn.kneighbors(scaler.transform(q1))
    tw = twins_df.iloc[idxs[0]]

    return {
        "a_score": a_score, "h_score": h_score, "a_qs": a_qs, "h_qs": h_qs,
        "win_team": win_team, "win_pct": win_pct,
        "pick_team": pick_team, "adj_spr": adj_spr, "cov_pct": cov_pct,
        "tot_side": tot_side, "alt_tot": alt_tot, "alt_tot_hit": alt_tot_hit,
        "a_st": a_st, "h_st": h_st, "intel_a": intel_a, "intel_h": intel_h, "tw": tw
    }

# --- NAVIGATION STATE ---
if "view" not in st.session_state:
    st.session_state.view = "menu"
if "selected_game" not in st.session_state:
    st.session_state.selected_game = None

# ==============================================================================
# VIEW 1: HOME MENU (FLASHING MARQUEE + TODAY'S SLATE + CUSTOM PICKER)
# ==============================================================================
if st.session_state.view == "menu":
    st.title("Project FAMILY")
    st.caption("Tap any game to run Conservative, Most Likely, or Aggressive scenarios")

    slate = fetch_live_nba_slate(teams)

    # Guarantee tonight's NBA Cup Final / Marquee Game is always featured if ESPN slate is empty
    if not slate:
        slate = [{
            "away": "Spurs" if "Spurs" in teams else teams[0],
            "home": "Celtics" if "Celtics" in teams else teams[1],
            "label": "NBA CUP CHAMPIONSHIP • HINKLE FIELDHOUSE",
            "time": "Tonight • 6:00 PM MST",
            "neutral": True,
            "playoff": True,
            "vegas_tot": 214.5,
            "vegas_spr": 2.5,
            "featured": True,
        }]

    featured_games = [g for g in slate if g["featured"]]
    other_games = [g for g in slate if not g["featured"]]
    marquee = featured_games[0] if featured_games else slate[0]

    # FLASHING MARQUEE BANNER
    st.markdown(f"""
    <div class="marquee-banner">
        <div class="marquee-tag">⚡ KEY GAME • 50% PROFIT BOOST READY ⚡</div>
        <div class="marquee-title">{marquee['away']} vs {marquee['home']}</div>
        <div class="marquee-sub">{marquee['label']} • {marquee['time']}</div>
    </div>
    """, unsafe_allow_html=True)

    if st.button(f"🔥 OPEN {marquee['away'].upper()} vs {marquee['home'].upper()}", type="primary", use_container_width=True):
        st.session_state.selected_game = marquee
        st.session_state.view = "game"
        st.rerun()

    # REST OF TODAY'S SLATE
    if other_games:
        st.subheader("Today's NBA Slate")
        for idx, g in enumerate(other_games):
            if st.button(f"{g['away']} @ {g['home']}  •  {g['time']}", key=f"slate_{idx}", use_container_width=True):
                st.session_state.selected_game = g
                st.session_state.view = "game"
                st.rerun()

    # CUSTOM MATCHUP MENU
    st.divider()
    with st.expander("➕ Pick Any Other Matchup"):
        c_away = st.selectbox("Away Team", teams, index=teams.index("Spurs") if "Spurs" in teams else 0)
        c_home = st.selectbox("Home Team", teams, index=teams.index("Celtics") if "Celtics" in teams else 1)
        c_tot = st.number_input("Vegas Total", value=220.5, step=0.5)
        c_spr = st.number_input("Home Spread", value=-2.5, step=0.5)
        c_neu = st.checkbox("Neutral Site", value=False)
        c_po = st.checkbox("Cup / Playoff Intensity", value=False)
        if st.button("OPEN CUSTOM MATCHUP", use_container_width=True):
            st.session_state.selected_game = {
                "away": c_away, "home": c_home, "label": "Custom Matchup",
                "time": "Custom", "neutral": c_neu, "playoff": c_po,
                "vegas_tot": c_tot, "vegas_spr": c_spr, "featured": False
            }
            st.session_state.view = "game"
            st.rerun()

# ==============================================================================
# VIEW 2: GAME SCENARIO DASHBOARD (CLEAN, REALISTIC, WHOLE NUMBERS)
# ==============================================================================
else:
    g = st.session_state.selected_game
    away, home = g["away"], g["home"]

    if st.button("← Back to Menu"):
        st.session_state.view = "menu"
        st.rerun()

    st.title(f"{away} vs {home}")
    st.caption(f"{g['label']} • {g['time']}")

    # Quick Profit Boost & Lines bar
    boost_50 = st.toggle("⚡ 50% Profit Boost Mode (Adds 3rd High-Value Leg)", value=g.get("featured", False))

    # SCENARIO SELECTOR
    scenario = st.radio(
        "Choose Your Scenario",
        ["Conservative", "Most Likely", "Aggressive"],
        index=1,
        horizontal=True
    )

    with st.expander("⚙️ Adjust Lines or Mark Players OUT"):
        col1, col2 = st.columns(2)
        vegas_tot = col1.number_input("Vegas Total", value=float(g["vegas_tot"]), step=0.5)
        vegas_spr = col2.number_input("Home Spread", value=float(g["vegas_spr"]), step=0.5)
        game_date = st.date_input("Game Date", value=dt_mod.date.today())
        game_dt = pd.Timestamp(game_date)
        a_rot = get_rotation(away, game_dt)
        h_rot = get_rotation(home, game_dt)
        a_out = st.multiselect(f"{away} OUT", a_rot["player"].tolist() if not a_rot.empty else [])
        h_out = st.multiselect(f"{home} OUT", h_rot["player"].tolist() if not h_rot.empty else [])

    # Run Engine Automatically for the Chosen Scenario
    res = run_game_engine(
        away, home, game_dt, g["neutral"], g["playoff"],
        vegas_tot, vegas_spr, scenario, boost_50, a_out, h_out
    )

    # 1. REALISTIC SCOREBOARD BANNER (WHOLE NUMBERS)
    st.markdown(f"""
    <div class="score-banner">
        <div class="score-big">{away} {res['a_score']}  —  {home} {res['h_score']}</div>
        <div class="score-sub">{scenario} Script • Total: {res['a_score'] + res['h_score']} • Win Prob: {res['win_team']} {res['win_pct']}%</div>
    </div>
    """, unsafe_allow_html=True)

    # 2. CLEAN 4-QUARTER BOX SCORE (WHOLE NUMBERS ONLY)
    box = pd.DataFrame([
        {"Team": away, "Q1": res["a_qs"][0], "Q2": res["a_qs"][1], "Q3": res["a_qs"][2], "Q4": res["a_qs"][3], "Final": res["a_score"]},
        {"Team": home, "Q1": res["h_qs"][0], "Q2": res["h_qs"][1], "Q3": res["h_qs"][2], "Q4": res["h_qs"][3], "Final": res["h_score"]},
    ])
    st.dataframe(box, hide_index=True, use_container_width=True)

    # 3. READY-TO-BET POD (2-LEG STANDARD / 3-LEG PROFIT BOOST)
    a_players = realistic_player_box(a_rot, a_out, res["a_score"], scenario, g["playoff"])
    h_players = realistic_player_box(h_rot, h_out, res["h_score"], scenario, g["playoff"])

    pod_lines = [
        f"1. **Side:** {res['pick_team']} {res['adj_spr']:+.1f} ({res['cov_pct']}% sim)",
        f"2. **Total:** Alt {res['tot_side']} {res['alt_tot']:.1f} ({res['alt_tot_hit']}% sim)"
    ]
    if boost_50:
        # Pick top projected scorer for a clean 3rd leg
        all_p = pd.concat([a_players, h_players], ignore_index=True)
        if not all_p.empty:
            top_p = all_p.sort_values("PTS", ascending=False).iloc[0]
            prop_line = max(15, int((top_p["PTS"] // 5) * 5))
            pod_lines.append(f"3. **Boost Leg:** {top_p['Player']} {prop_line}+ PTS (Proj: {int(top_p['PTS'])})")

    pod_title = "⚡ 3-LEG PROFIT BOOST POD" if boost_50 else "🎯 2-LEG GAME POD"
    st.success(f"**{pod_title} ({scenario})**\n\n" + "\n\n".join(pod_lines))

    # 4. REALISTIC PLAYER BOX SCORES (WHOLE NUMBERS ONLY)
    st.subheader("Projected Player Box Scores")
    tab_a, tab_h = st.tabs([f"{away} ({res['a_score']})", f"{home} ({res['h_score']})"])
    with tab_a:
        st.dataframe(a_players, hide_index=True, use_container_width=True)
    with tab_h:
        st.dataframe(h_players, hide_index=True, use_container_width=True)

    # 5. UNDER THE HOOD (HIDDEN BY DEFAULT SO SCREEN STAYS CLEAN)
    with st.expander("🔬 Under the Hood (1947–2026 Patterns, Twins & News)"):
        st.caption(f"Engine: 100% Unweighted ML across {total_games:,} NBA games (1947–2026)")
        tw = res["tw"]
        st.write(f"**25 Closest Historical Twins ({int(tw['year'].min())}–{int(tw['year'].max())}):** Avg Total **{int(round(tw['total'].mean()))}** | Under {vegas_tot}: **{int(round((tw['total'] < vegas_tot).mean()*100))}%**")
        st.write(f"**Workload:** {away} ({res['a_st']['g7']} gms in 7d) vs {home} ({res['h_st']['g7']} gms in 7d)")
        st.write(f"**Live Locker-Room Pulse:** {away} ({res['intel_a']['pulse']:+.1f}) | {home} ({res['intel_h']['pulse']:+.1f})")
        for n in res["intel_a"]["items"][:3]:
            st.markdown(f"- `[{n['tag']}]` [{n['title']}]({n['link']})")
        for n in res["intel_h"]["items"][:3]:
            st.markdown(f"- `[{n['tag']}]` [{n['title']}]({n['link']})")
