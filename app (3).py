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

st.set_page_config(page_title="Project FAMILY | NBA Brain", layout="centered")
st.title("Project FAMILY | NBA Brain v5")
st.caption("1947–2026 Unweighted ML • Twins Receipts • Live Psych Scanner • 1,000-Sim Game Flow")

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
    """Converts NBA PBP clock ('PT11M42.00S' or '11:42') into seconds remaining in period."""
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
    """Exact strictly pre-game count of games played in the prior `window_days` days."""
    days = dates_ns.astype("int64") // 86_400_000_000_000
    n = len(days)
    if n == 0:
        return np.array([], dtype=np.int32)
    left = np.searchsorted(days, days - window_days, side="left")
    idx = np.arange(n)
    return (idx - left).astype(np.int32)

@st.cache_data(ttl=1800, show_spinner=False)
def fetch_team_intel(team_name):
    """Pulls live NBA news, quotes, and injury headlines via Google News RSS."""
    q = quote_plus(f'NBA "{team_name}" quote OR interview OR injury OR "NBA Cup" OR status')
    url = f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
    items = []
    try:
        r = requests.get(url, timeout=6, headers={"User-Agent": "Mozilla/5.0"})
        if r.status_code == 200:
            root = ET.fromstring(r.content)
            for item in root.findall(".//item")[:7]:
                title = item.findtext("title", "").strip()
                link = item.findtext("link", "").strip()
                pub = item.findtext("pubDate", "")[:16]
                if title:
                    items.append({"title": title, "link": link, "date": pub})
    except Exception:
        pass
    return items

def score_intel_feed(items):
    """
    Scans live headlines for Locker-Room Urgency, Injury/Availability noise, and Fatigue/Friction.
    Returns structured tags + auto-suggested spread/pace pulse.
    """
    urgency_kw = [
        "revenge", "matters", "trophy", "banner", "statement", "locked in",
        "ready", "test", "history", "championship", "dominant", "surge", "returns", "expected to play", "cleared"
    ]
    injury_kw = [
        "out ", "ruled out", "questionable", "doubtful", "hamstring", "knee",
        "ankle", "strain", "injury", "blow", "sidelined", "misses", "surgery"
    ]
    fatigue_kw = [
        "fatigue", "tired", "slump", "skid", "frustrated", "fined", "back-to-back",
        "exhausted", "struggling", "cold", "turnover"
    ]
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
    # Net mindset pulse in points (-2.0 to +2.0)
    net_pulse = float(np.clip(0.4 * u_hits - 0.5 * i_hits - 0.35 * f_hits, -2.0, 2.0))
    return {
        "items": tagged,
        "urgency": u_hits,
        "injury": i_hits,
        "fatigue": f_hits,
        "pulse": round(net_pulse, 1),
    }

@st.cache_resource(show_spinner="Loading ALL NBA history (1947–2026), quarter flow & workload...")
def load_brain():
    path = kagglehub.dataset_download(
        "eoinamoore/historical-nba-data-and-player-box-scores"
    )
    all_files = glob.glob(os.path.join(path, "*"))
    files = {os.path.basename(f).lower(): f for f in all_files}

    # 1. Load ALL Games (1947–2026) — 100% UNWEIGHTED
    g = pd.read_csv(files["games.csv"], low_memory=False)
    g.columns = [c.lower() for c in g.columns]

    gid_col = next((c for c in g.columns if "gameid" in c or c == "game_id"), None)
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
    gtype_col = next((c for c in g.columns if "gametype" in c or "type" in c), None)

    g["dt"] = pd.to_datetime(g[d_col], errors="coerce", utc=True).dt.tz_localize(None)
    g = g.dropna(subset=["dt", hs, as_]).sort_values("dt").copy()
    g["gid"] = g[gid_col].astype(str) if gid_col else ""

    # Full Calendar Features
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

    if gtype_col:
        g["is_playoff"] = g[gtype_col].astype(str).str.contains("playoff|cup|final", case=False, na=False).astype(int)
    else:
        g["is_playoff"] = g["month"].isin([4, 5, 6]).astype(int)

    # Team-level strictly pre-game rolling form + workload (ALL 79 years)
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
        g = g.merge(
            tg_dedup,
            left_on=["dt", col], right_on=["dt", "team"], how="left"
        ).rename(columns={
            "pf10": f"{pre}pf10", "pa10": f"{pre}pa10",
            "pf5": f"{pre}pf5", "pa5": f"{pre}pa5",
            "net10": f"{pre}net10", "pace_proxy": f"{pre}pace",
            "rest": f"{pre}rest", "b2b": f"{pre}b2b",
            "gp_season": f"{pre}gp", "g7": f"{pre}g7", "g14": f"{pre}g14"
        }).drop(columns=["team"])

    feats = [
        "year", "month", "day_of_year", "day_of_week", "day_of_month", "is_playoff",
        "h_pf10", "h_pa10", "a_pf10", "a_pa10",
        "h_pf5", "h_pa5", "a_pf5", "a_pa5",
        "h_net10", "a_net10", "h_pace", "a_pace",
        "h_rest", "a_rest", "h_b2b", "a_b2b",
        "h_gp", "a_gp", "h_g7", "a_g7", "h_g14", "a_g14"
    ]
    g_model = g.dropna(subset=feats).copy()

    # PURE UNWEIGHTED FIT across ALL 1947–2026 history
    m_tot = HistGradientBoostingRegressor(max_depth=6, learning_rate=0.04, max_iter=250, random_state=42)
    m_mar = HistGradientBoostingRegressor(max_depth=6, learning_rate=0.04, max_iter=250, random_state=42)
    m_tot.fit(g_model[feats], g_model["total"])
    m_mar.fit(g_model[feats], g_model["margin"])

    # Full-history Historical Twins (ALL 79 years, unweighted) with receipts columns
    twin_feats = [
        "day_of_year", "day_of_week", "is_playoff",
        "h_gp", "a_gp", "h_g7", "a_g7",
        "h_pf10", "h_pa10", "a_pf10", "a_pa10", "h_net10", "a_net10"
    ]
    twins_df = g_model[["dt", "year", ht, at, "h_pts", "a_pts", "total", "margin"] + twin_feats].copy()
    twins_df = twins_df.rename(columns={ht: "home_team", at: "away_team"})
    scaler = StandardScaler()
    X_twins = scaler.fit_transform(twins_df[twin_feats])
    nn = NearestNeighbors(n_neighbors=25, metric="euclidean").fit(X_twins)

    cal_df = g_model[["year", "month", "day_of_year", "day_of_week", "day_of_month", "h_gp", "a_gp", "h_g7", "a_g7", "total", "margin"]].copy()

    max_dt = tg["dt"].max()
    recent_t = tg[tg["dt"] >= max_dt - pd.Timedelta(days=120)]
    teams = sorted([t for t in recent_t["team"].dropna().unique() if "76ers" not in t])

    # 2. Load recent TeamStatistics.csv for Four Factors + native Q1-Q4 columns
    ts_df = pd.DataFrame()
    ts_key = next((k for k in ["teamstatistics.csv", "teamstatisticsextended.csv"] if k in files), None)
    if ts_key:
        ts_path = files[ts_key]
        hdr = pd.read_csv(ts_path, nrows=0).columns.tolist()
        low = {c.lower(): c for c in hdr}

        def pick_ts(keys):
            for k in keys:
                for lc, orig in low.items():
                    if k == lc or k in lc:
                        return orig
            return None

        c_dt = pick_ts(["gamedate", "date"])
        c_tm = pick_ts(["teamname", "team"])
        c_fga = pick_ts(["fieldgoalsattempted", "fga"])
        c_fgm = pick_ts(["fieldgoalsmade", "fgm"])
        c_3pa = pick_ts(["threepointersattempted", "3pa", "fg3a"])
        c_3pm = pick_ts(["threepointersmade", "3pm", "fg3m"])
        c_fta = pick_ts(["freethrowsattempted", "fta"])
        c_orb = pick_ts(["reboundsoffensive", "orb"])
        c_reb = pick_ts(["reboundstotal", "reb"])
        c_tov = pick_ts(["turnovers", "tov"])
        c_pts = pick_ts(["teamscore", "points", "pts"])
        c_q1 = pick_ts(["q1points", "quarter1", "pts_qtr1", "q1"])
        c_q2 = pick_ts(["q2points", "quarter2", "pts_qtr2", "q2"])
        c_q3 = pick_ts(["q3points", "quarter3", "pts_qtr3", "q3"])
        c_q4 = pick_ts(["q4points", "quarter4", "pts_qtr4", "q4"])

        use = list({c for c in [c_dt, c_tm, c_fga, c_fgm, c_3pa, c_3pm, c_fta, c_orb, c_reb, c_tov, c_pts, c_q1, c_q2, c_q3, c_q4] if c})
        cutoff = max_dt - pd.Timedelta(days=60)
        chunks = []
        for ch in pd.read_csv(ts_path, usecols=use, chunksize=50000, low_memory=False):
            ch["dt"] = pd.to_datetime(ch[c_dt], errors="coerce", utc=True).dt.tz_localize(None)
            sub = ch[ch["dt"] >= cutoff].copy()
            if len(sub):
                chunks.append(sub)
        if chunks:
            ts_df = pd.concat(chunks, ignore_index=True)
            ts_df["team"] = ts_df[c_tm].astype(str)
            for tgt, src in [
                ("fga", c_fga), ("fgm", c_fgm), ("tpa", c_3pa), ("tpm", c_3pm),
                ("fta", c_fta), ("orb", c_orb), ("reb", c_reb), ("tov", c_tov), ("pts", c_pts),
                ("q1", c_q1), ("q2", c_q2), ("q3", c_q3), ("q4", c_q4)
            ]:
                ts_df[tgt] = pd.to_numeric(ts_df[src], errors="coerce").fillna(0) if src else np.nan
            ts_df["poss"] = (ts_df["fga"] - ts_df["orb"] + ts_df["tov"] + 0.44 * ts_df["fta"]).clip(lower=60)
            ts_df["efg"] = np.where(ts_df["fga"] > 0, (ts_df["fgm"] + 0.5 * ts_df["tpm"]) / ts_df["fga"] * 100, 0)
            ts_df["tpar"] = np.where(ts_df["fga"] > 0, ts_df["tpa"] / ts_df["fga"] * 100, 0)
            ts_df["tov_pct"] = ts_df["tov"] / ts_df["poss"] * 100
            ts_df["ftr"] = np.where(ts_df["fga"] > 0, ts_df["fta"] / ts_df["fga"] * 100, 0)
            ts_df["ortg"] = ts_df["pts"] / ts_df["poss"] * 100

    # 3. Load recent PlayerStatistics.csv (60 days)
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

        c_dt = pick_p(["gamedate", "date"])
        c_fn = pick_p(["firstname"])
        c_ln = pick_p(["lastname"])
        c_nm = pick_p(["playername", "name"])
        c_tm = pick_p(["playerteamname", "teamname", "team"])
        c_min = pick_p(["numminutes", "minutes", "min"])
        c_pts = pick_p(["points", "pts"])
        c_fga = pick_p(["fieldgoalsattempted", "fga"])
        c_3pa = pick_p(["threepointersattempted", "3pa", "fg3a"])
        c_reb = pick_p(["reboundstotal", "reb"])
        c_ast = pick_p(["assists", "ast"])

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

    pbp_path = files.get("playbyplay.parquet", None)
    return m_tot, m_mar, tg, ts_df, p_df, cal_df, twins_df, scaler, nn, teams, len(g_model), max_dt, pbp_path

@st.cache_data(ttl=3600, show_spinner=False)
def extract_team_pbp_waves(pbp_path, team_name, game_id_home_map):
    if not pbp_path or not game_id_home_map:
        return None
    try:
        import pyarrow.parquet as pq
        schema_cols = pq.read_schema(pbp_path).names
        low = {c.lower(): c for c in schema_cols}

        def pick(keys):
            for k in keys:
                for lc, orig in low.items():
                    if k == lc or k in lc:
                        return orig
            return None

        c_gid = pick(["gameid", "game_id"])
        c_per = pick(["period", "quarter"])
        c_clk = pick(["clock", "pctimestring"])
        c_sh = pick(["scorehome", "homescore"])
        c_sa = pick(["scoreaway", "awayscore"])
        if not all([c_gid, c_per, c_sh, c_sa]):
            return None

        use = [c for c in [c_gid, c_per, c_clk, c_sh, c_sa] if c]
        gids_str = list(game_id_home_map.keys())
        gids_int = []
        for x in gids_str:
            try:
                gids_int.append(int(float(x)))
            except ValueError:
                pass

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

        q_rows = []
        first5_list, last5_list = [], []
        for gid_s, grp in df.groupby("gid_s"):
            is_h = game_id_home_map.get(gid_s, game_id_home_map.get(gid_s.zfill(10), None))
            if is_h is None:
                continue
            sc_col = "sh" if is_h == 1 else "sa"
            grp = grp.dropna(subset=[sc_col]).copy()
            if grp.empty:
                continue

            end_sc = {}
            for q in [1, 2, 3, 4]:
                qg = grp[grp["per"] == q]
                if not qg.empty:
                    end_sc[q] = float(qg[sc_col].max())
            if len(end_sc) == 4:
                q1 = end_sc[1]
                q2 = max(0.0, end_sc[2] - end_sc[1])
                q3 = max(0.0, end_sc[3] - end_sc[2])
                q4 = max(0.0, end_sc[4] - end_sc[3])
                if q1 + q2 + q3 + q4 >= 60:
                    q_rows.append([q1, q2, q3, q4])

                q1g = grp[(grp["per"] == 1) & (grp["sec_rem"].notna())]
                if not q1g.empty:
                    early = q1g[q1g["sec_rem"] >= 420.0]
                    first5_list.append(float(early[sc_col].max()) if not early.empty else q1 * 0.42)

                q4g = grp[(grp["per"] == 4) & (grp["sec_rem"].notna())]
                if not q4g.empty:
                    before_5 = q4g[q4g["sec_rem"] > 300.0]
                    sc_at_5 = float(before_5[sc_col].max()) if not before_5.empty else end_sc[3]
                    last5_list.append(max(0.0, end_sc[4] - sc_at_5))

        if len(q_rows) < 3:
            return None

        arr = np.array(q_rows)
        q_means = arr.mean(axis=0)
        q_stds = np.clip(arr.std(axis=0), 3.5, 9.0)
        q_shares = q_means / max(q_means.sum(), 1.0)
        return {
            "source": f"Live Play-by-Play ({len(q_rows)} recent games)",
            "q_means": q_means,
            "q_stds": q_stds,
            "q_shares": q_shares,
            "first5_avg": float(np.mean(first5_list)) if first5_list else float(q_means[0] * 0.43),
            "last5_avg": float(np.mean(last5_list)) if last5_list else float(q_means[3] * 0.46),
            "max_q": float(arr.max()),
            "min_q": float(arr.min()),
        }
    except Exception:
        return None

m_tot, m_mar, tg, ts_df, p_df, cal_df, twins_df, scaler, nn, teams, total_games, max_dt, pbp_path = load_brain()

st.success(f"Full Unweighted History: {total_games:,} NBA games (1947–2026)")

def team_state_for_date(team, game_dt):
    sub = tg[(tg["team"] == team) & (tg["dt"] < game_dt)].sort_values("dt")
    l10 = sub.tail(10)
    l5 = sub.tail(5)
    pf10, pa10 = l10["pf"].mean(), l10["pa"].mean()
    pf5, pa5 = l5["pf"].mean(), l5["pa"].mean()
    net10 = pf10 - pa10
    pace = pf10 + pa10

    season_yr = game_dt.year if game_dt.month >= 9 else game_dt.year - 1
    gp_season = int((sub["season"] == season_yr).sum())
    g7 = int((sub["dt"] >= game_dt - pd.Timedelta(days=7)).sum())
    g14 = int((sub["dt"] >= game_dt - pd.Timedelta(days=14)).sum())
    rest = int(min((game_dt - sub["dt"].max()).days, 7)) if len(sub) else 3
    b2b = 1 if rest == 1 else 0

    recent15 = sub.tail(15)
    gid_map = {}
    for r in recent15.itertuples():
        if r.gid and str(r.gid) != "nan":
            k = str(r.gid).replace(".0", "")
            gid_map[k] = int(r.is_home)
    return {
        "pf10": pf10, "pa10": pa10, "pf5": pf5, "pa5": pa5,
        "net10": net10, "pace": pace, "gp": gp_season,
        "g7": g7, "g14": g14, "rest": rest, "b2b": b2b,
        "gid_map": gid_map, "pf_std": float(l10["pf"].std()) if len(l10) >= 3 else 10.0
    }

def get_four_factors(team):
    if ts_df.empty:
        return None
    sub = ts_df[ts_df["team"].str.contains(team, case=False, na=False)].sort_values("dt").tail(10)
    if sub.empty:
        return None
    return {
        "Pace": round(sub["poss"].mean(), 1),
        "ORtg": round(sub["ortg"].mean(), 1),
        "eFG%": round(sub["efg"].mean(), 1),
        "3PAr%": round(sub["tpar"].mean(), 1),
        "TOV%": round(sub["tov_pct"].mean(), 1),
        "FTr%": round(sub["ftr"].mean(), 1),
        "ORB": round(sub["orb"].mean(), 1),
    }

def get_team_quarter_profile(team, st_dict, ff_dict):
    pbp = extract_team_pbp_waves(pbp_path, team, st_dict["gid_map"])
    if pbp is not None:
        return pbp

    if not ts_df.empty and ts_df["q1"].notna().any():
        sub = ts_df[ts_df["team"].str.contains(team, case=False, na=False)].dropna(subset=["q1", "q2", "q3", "q4"]).tail(15)
        if len(sub) >= 3 and sub["q1"].mean() > 10:
            arr = sub[["q1", "q2", "q3", "q4"]].values
            q_means = arr.mean(axis=0)
            return {
                "source": f"Team Box Scores ({len(sub)} recent games)",
                "q_means": q_means,
                "q_stds": np.clip(arr.std(axis=0), 3.5, 9.0),
                "q_shares": q_means / max(q_means.sum(), 1.0),
                "first5_avg": float(q_means[0] * 0.43),
                "last5_avg": float(q_means[3] * 0.46),
                "max_q": float(arr.max()),
                "min_q": float(arr.min()),
            }

    tpar = ff_dict["3PAr%"] if ff_dict else 40.0
    ftr = ff_dict["FTr%"] if ff_dict else 24.0
    pace = ff_dict["Pace"] if ff_dict else 98.0
    q1_w = 0.264 + 0.0015 * (pace - 98.0) + 0.0008 * (tpar - 40.0)
    q2_w = 0.236 - 0.0006 * (pace - 98.0)
    q3_w = 0.260 + 0.0010 * (tpar - 40.0)
    q4_w = 0.240 + 0.0018 * (ftr - 24.0)
    shares = np.clip(np.array([q1_w, q2_w, q3_w, q4_w]), 0.20, 0.31)
    shares = shares / shares.sum()
    q_means = shares * st_dict["pf10"]
    return {
        "source": "Style-Driven Pace/3PT/FTr Wave Model",
        "q_means": q_means,
        "q_stds": np.array([5.8, 5.4, 6.1, 6.4]),
        "q_shares": shares,
        "first5_avg": float(q_means[0] * 0.44),
        "last5_avg": float(q_means[3] * 0.47),
        "max_q": float(q_means.max() + 9.0),
        "min_q": float(q_means.min() - 7.0),
    }

def simulate_game_flow(a_score, h_score, a_prof, h_prof, vegas_tot, vegas_spr, playoff_mode, n_sims=1000):
    """
    Upgraded Section 7 Engine:
    - Computes quarter waves (no flat /4) + 1H/2H splits + Opening/Final 5-min bursts.
    - Runs 1,000 vectorized quarter-by-quarter simulations with Q4 Crunch-Time foul surge
      and Blowout cooling physics to generate real Win%, Cover%, O/U%, Alt Total%, and OT/Blowout risks.
    """
    proj_margin = abs(h_score - a_score)
    a_sh = a_prof["q_shares"].copy()
    h_sh = h_prof["q_shares"].copy()

    if proj_margin <= 6.0:
        q4_boost = 0.022 if not playoff_mode else 0.016
        a_sh[3] += q4_boost
        h_sh[3] += q4_boost
        script_tag = "CRUNCH-TIME WAVE: Tight margin triggers late-Q4 bonus/foul surge (+5 to +8 combined pts in final 5 min)."
    elif proj_margin >= 13.0:
        a_sh[3] -= 0.020
        h_sh[3] -= 0.020
        script_tag = "BLOWOUT RISK: Wide margin cools Q4 pace as starters sit early."
    else:
        script_tag = "STANDARD FLOW: Normal starter-bench wave rhythm with moderate Q4 closing surge."

    if playoff_mode:
        a_sh[0] -= 0.008
        h_sh[0] -= 0.008
        a_sh[2] += 0.010
        h_sh[2] += 0.010

    a_sh = a_sh / a_sh.sum()
    h_sh = h_sh / h_sh.sum()

    def to_int_qs(total_pts, shares):
        raw = [int(round(total_pts * w)) for w in shares]
        raw[3] += int(round(total_pts)) - sum(raw)
        return raw

    a_qs = to_int_qs(a_score, a_sh)
    h_qs = to_int_qs(h_score, h_sh)

    a_f5_ratio = a_prof["first5_avg"] / max(a_prof["q_means"][0], 1.0)
    h_f5_ratio = h_prof["first5_avg"] / max(h_prof["q_means"][0], 1.0)
    a_l5_ratio = a_prof["last5_avg"] / max(a_prof["q_means"][3], 1.0)
    h_l5_ratio = h_prof["last5_avg"] / max(h_prof["q_means"][3], 1.0)
    crunch_mult = 1.12 if proj_margin <= 6.0 else (0.88 if proj_margin >= 13.0 else 1.0)

    waves = {
        "a_first5": round(a_qs[0] * np.clip(a_f5_ratio, 0.35, 0.52), 1),
        "h_first5": round(h_qs[0] * np.clip(h_f5_ratio, 0.35, 0.52), 1),
        "a_last5": round(a_qs[3] * np.clip(a_l5_ratio * crunch_mult, 0.36, 0.58), 1),
        "h_last5": round(h_qs[3] * np.clip(h_l5_ratio * crunch_mult, 0.36, 0.58), 1),
        "script_tag": script_tag,
    }

    # 1,000-Sim Quarter-by-Quarter Game-Flow Monte Carlo
    rng = np.random.default_rng(42)
    a_mu = a_score * a_sh
    h_mu = h_score * h_sh
    a_sd = a_prof["q_stds"]
    h_sd = h_prof["q_stds"]

    # Shared pace shock per quarter (correlation ~0.35 between teams in same quarter)
    pace_shock = rng.normal(0.0, 2.2, size=(n_sims, 4))
    a_sim_q = rng.normal(a_mu, a_sd * 0.85, size=(n_sims, 4)) + pace_shock
    h_sim_q = rng.normal(h_mu, h_sd * 0.85, size=(n_sims, 4)) + pace_shock

    # Dynamic Q4 physics inside each simulation based on score entering Q4
    diff_after_q3 = np.abs(h_sim_q[:, :3].sum(axis=1) - a_sim_q[:, :3].sum(axis=1))
    tight_mask = diff_after_q3 <= 7.0
    blowout_mask = diff_after_q3 >= 16.0
    a_sim_q[tight_mask, 3] += 2.2
    h_sim_q[tight_mask, 3] += 2.2
    a_sim_q[blowout_mask, 3] -= 2.5
    h_sim_q[blowout_mask, 3] -= 2.5

    a_tot_sim = np.clip(a_sim_q.sum(axis=1), 65, 165)
    h_tot_sim = np.clip(h_sim_q.sum(axis=1), 65, 165)
    comb_sim = a_tot_sim + h_tot_sim
    mar_sim = h_tot_sim - a_tot_sim  # positive = home wins

    # OT check (within 1.5 pts at buzzer) -> ~6% OT bump in tight games
    ot_mask = np.abs(mar_sim) < 1.2
    comb_sim[ot_mask] += 18.0

    tot_side = "UNDER" if (a_score + h_score) < vegas_tot else "OVER"
    alt_tot = vegas_tot + 4.5 if tot_side == "UNDER" else vegas_tot - 4.5
    alt_tot_hit = (comb_sim < alt_tot).mean() * 100 if tot_side == "UNDER" else (comb_sim > alt_tot).mean() * 100

    home_cover_pct = ((mar_sim + vegas_spr) > 0).mean() * 100
    away_cover_pct = 100.0 - home_cover_pct

    sim_stats = {
        "home_win_pct": (mar_sim > 0).mean() * 100,
        "away_win_pct": (mar_sim < 0).mean() * 100,
        "home_cover_pct": home_cover_pct,
        "away_cover_pct": away_cover_pct,
        "under_pct": (comb_sim < vegas_tot).mean() * 100,
        "over_pct": (comb_sim > vegas_tot).mean() * 100,
        "alt_tot": alt_tot,
        "tot_side": tot_side,
        "alt_tot_hit": alt_tot_hit,
        "ot_pct": ot_mask.mean() * 100,
        "blowout_pct": (np.abs(mar_sim) >= 15.0).mean() * 100,
    }
    return a_qs, h_qs, waves, sim_stats

def get_rotation_and_load(team, game_dt):
    if p_df.empty:
        return pd.DataFrame()
    sub = p_df[p_df["team"].str.contains(team, case=False, na=False)].copy()
    if sub.empty:
        return pd.DataFrame()
    sub14 = sub[sub["dt"] >= game_dt - pd.Timedelta(days=14)]
    load14 = sub14.groupby("player", as_index=False).agg(min14=("min", "sum"), gp14=("min", "count"))
    agg = sub.groupby("player", as_index=False).agg(
        gp=("min", "count"),
        min=("min", "mean"),
        pts=("pts", "mean"),
        fga=("fga", "mean"),
        tpa=("tpa", "mean"),
        reb=("reb", "mean"),
        ast=("ast", "mean"),
    )
    agg = agg.merge(load14, on="player", how="left").fillna({"min14": 0.0, "gp14": 0})
    return agg[agg["gp"] >= 2].sort_values("min", ascending=False).head(11)

def injury_risk_label(min14, mpg, team_g7, team_b2b):
    score = 0
    if min14 >= 210:
        score += 2
    elif min14 >= 170:
        score += 1
    if mpg >= 35.0:
        score += 1
    if team_g7 >= 4:
        score += 2
    elif team_g7 == 3:
        score += 1
    if team_b2b == 1:
        score += 1
    if score >= 4:
        return "HIGH"
    if score >= 2:
        return "MED"
    return "LOW"

def project_players(rot_df, out_list, target_pts, team_g7, team_b2b, playoff_mode=False):
    if rot_df.empty:
        return pd.DataFrame()
    n_rot = 8 if playoff_mode else 9
    act = rot_df[~rot_df["player"].isin(out_list)].head(n_rot).copy()
    if act.empty:
        return pd.DataFrame()
    if playoff_mode and len(act) >= 5:
        act = act.reset_index(drop=True)
        act.loc[:4, "min"] = act.loc[:4, "min"] * 1.08
    min_scale = 240.0 / max(act["min"].sum(), 1.0)
    act["MIN"] = (act["min"] * min_scale).clip(upper=42.0).round(1)
    pts_scale = target_pts / max((act["pts"] * min_scale).sum(), 1.0)
    act["PTS"] = (act["pts"] * min_scale * pts_scale).round(1)
    act["FGA"] = (act["fga"] * min_scale * pts_scale).round(1)
    act["3PA"] = (act["tpa"] * min_scale * pts_scale).round(1)
    act["REB"] = (act["reb"] * min_scale).round(1)
    act["AST"] = (act["ast"] * min_scale).round(1)
    act["Risk"] = [
        injury_risk_label(r.min14, r.min, team_g7, team_b2b)
        for r in act.itertuples()
    ]
    return act[["player", "MIN", "PTS", "FGA", "3PA", "REB", "AST", "Risk"]].rename(columns={"player": "Player"})

# --- INPUTS ---
away = st.selectbox("Away Team", teams, index=teams.index("Spurs") if "Spurs" in teams else 0)
home = st.selectbox("Home Team", teams, index=teams.index("Celtics") if "Celtics" in teams else 1)

game_date = st.date_input("Game Date (Calendar Patterns)", value=dt_mod.date.today())
game_dt = pd.Timestamp(game_date)

col1, col2 = st.columns(2)
with col1:
    neutral = st.checkbox("Neutral Site", value=True)
with col2:
    playoff_mode = st.checkbox("Cup / Playoff Mode", value=True)

col3, col4 = st.columns(2)
with col3:
    vegas_tot = st.number_input("Vegas Total", value=214.5, step=0.5)
with col4:
    vegas_spr = st.number_input("Home Spread", value=2.5, step=0.5)

a_rot = get_rotation_and_load(away, game_dt)
h_rot = get_rotation_and_load(home, game_dt)

with st.expander("Injury / OUT List (Redistributes Minutes & Shots)"):
    a_out = st.multiselect(f"{away} Players OUT", a_rot["player"].tolist() if not a_rot.empty else [])
    h_out = st.multiselect(f"{home} Players OUT", h_rot["player"].tolist() if not h_rot.empty else [])

with st.expander("Mindset & Motivation Edge (Psych Layer)"):
    auto_psych = st.checkbox("Auto-Apply Live Mindset Pulse (from Sec 6)", value=True)
    psych_spread = st.slider(
        f"Manual Spread Shift (- favors {away} | + favors {home})",
        min_value=-4.0, max_value=4.0, value=0.0, step=0.5
    )
    psych_pace = st.slider(
        "Manual Pace/Whistle Shift (- slower | + faster)",
        min_value=-6.0, max_value=6.0, value=0.0, step=0.5
    )

if st.button("ANALYZE PATTERNS & RUN v5 SIM", type="primary", use_container_width=True):
    a_st = team_state_for_date(away, game_dt)
    h_st = team_state_for_date(home, game_dt)
    a_ff = get_four_factors(away)
    h_ff = get_four_factors(home)
    a_prof = get_team_quarter_profile(away, a_st, a_ff)
    h_prof = get_team_quarter_profile(home, h_st, h_ff)
    is_po = 1 if playoff_mode else 0

    doy, dow, dom, mon = game_dt.dayofyear, game_dt.dayofweek, game_dt.day, game_dt.month
    dow_name = game_dt.strftime("%A")

    # --- STEP 1: 79-YEAR CALENDAR & WORKLOAD PATTERNS ---
    st.divider()
    st.subheader("1. Calendar & Workload Patterns (1947–2026)")
    all_avg = cal_df["total"].mean()
    sub_dow = cal_df[cal_df["day_of_week"] == dow]
    sub_dom = cal_df[cal_df["day_of_month"] == dom]
    sub_doy = cal_df[(cal_df["day_of_year"] >= doy - 3) & (cal_df["day_of_year"] <= doy + 3)]
    avg_gp = (a_st["gp"] + h_st["gp"]) / 2
    sub_gp = cal_df[((cal_df["h_gp"] + cal_df["a_gp"]) / 2).between(avg_gp - 4, avg_gp + 4)]

    cal_table = pd.DataFrame([
        {"Pattern": f"Day of Week ({dow_name})", "Games": len(sub_dow), "Avg": round(sub_dow["total"].mean(), 1), "vs All": f"{sub_dow['total'].mean() - all_avg:+.1f}"},
        {"Pattern": f"Day of Month (#{dom})", "Games": len(sub_dom), "Avg": round(sub_dom["total"].mean(), 1), "vs All": f"{sub_dom['total'].mean() - all_avg:+.1f}"},
        {"Pattern": f"Time of Year (DOY {doy}±3)", "Games": len(sub_doy), "Avg": round(sub_doy["total"].mean(), 1), "vs All": f"{sub_doy['total'].mean() - all_avg:+.1f}"},
        {"Pattern": f"Season Game #{int(round(avg_gp))}±4", "Games": len(sub_gp), "Avg": round(sub_gp["total"].mean(), 1), "vs All": f"{sub_gp['total'].mean() - all_avg:+.1f}"},
    ])
    st.dataframe(cal_table, hide_index=True, use_container_width=True)

    # --- STEP 2: SCHEDULE DENSITY & FATIGUE ---
    st.subheader("2. Schedule Density & Injury Risk Audit")
    load_table = pd.DataFrame([
        {"Team": away, "GP": a_st["gp"], "7d": a_st["g7"], "14d": a_st["g14"], "Rest": a_st["rest"], "B2B": "YES" if a_st["b2b"] else "NO"},
        {"Team": home, "GP": h_st["gp"], "7d": h_st["g7"], "14d": h_st["g14"], "Rest": h_st["rest"], "B2B": "YES" if h_st["b2b"] else "NO"},
    ])
    st.dataframe(load_table, hide_index=True, use_container_width=True)

    # --- STEP 3: REAL QUARTER WAVE DNA ---
    st.subheader("3. Real Quarter & Scoring-Wave DNA")
    st.caption(f"Data Source: {a_prof['source']}")
    dna_table = pd.DataFrame([
        {
            "Team": away,
            "Q1": round(a_prof["q_means"][0], 1), "Q2": round(a_prof["q_means"][1], 1),
            "Q3": round(a_prof["q_means"][2], 1), "Q4": round(a_prof["q_means"][3], 1),
            "Swing": f"{int(round(a_prof['min_q']))}–{int(round(a_prof['max_q']))}"
        },
        {
            "Team": home,
            "Q1": round(h_prof["q_means"][0], 1), "Q2": round(h_prof["q_means"][1], 1),
            "Q3": round(h_prof["q_means"][2], 1), "Q4": round(h_prof["q_means"][3], 1),
            "Swing": f"{int(round(h_prof['min_q']))}–{int(round(h_prof['max_q']))}"
        },
    ])
    st.dataframe(dna_table, hide_index=True, use_container_width=True)

    # --- STEP 4: FOUR FACTORS ---
    if a_ff and h_ff:
        st.subheader("4. Four Factors Style Clash")
        ff_table = pd.DataFrame([
            {"Metric": k, away: a_ff[k], home: h_ff[k]}
            for k in ["Pace", "ORtg", "eFG%", "3PAr%", "TOV%", "FTr%", "ORB"]
        ])
        st.dataframe(ff_table, hide_index=True, use_container_width=True)

    # --- STEP 5 (UPGRADED): SYMMETRIC HISTORICAL TWINS + RECEIPTS ---
    st.subheader("5. Historical Twins & Receipts (1947–2026)")
    q1 = np.array([[
        doy, dow, is_po, h_st["gp"], a_st["gp"], h_st["g7"], a_st["g7"],
        h_st["pf10"], h_st["pa10"], a_st["pf10"], a_st["pa10"], h_st["net10"], a_st["net10"]
    ]])
    _, idxs1 = nn.kneighbors(scaler.transform(q1))
    tw1 = twins_df.iloc[idxs1[0]].copy()
    tw1["home_side_margin"] = tw1["margin"]

    if neutral:
        q2 = np.array([[
            doy, dow, is_po, a_st["gp"], h_st["gp"], a_st["g7"], h_st["g7"],
            a_st["pf10"], a_st["pa10"], h_st["pf10"], h_st["pa10"], a_st["net10"], h_st["net10"]
        ]])
        _, idxs2 = nn.kneighbors(scaler.transform(q2))
        tw2 = twins_df.iloc[idxs2[0]].copy()
        tw2["home_side_margin"] = -tw2["margin"]
        tw = pd.concat([tw1.head(13), tw2.head(12)], ignore_index=True)
    else:
        tw = tw1

    p25, p75 = np.percentile(tw["total"], [25, 75])
    tw_under = (tw["total"] < vegas_tot).mean() * 100
    tw_h_cov = ((tw["home_side_margin"] + vegas_spr) > 0).mean() * 100
    st.info(
        f"**25 Closest Twins ({int(tw['year'].min())}–{int(tw['year'].max())})**\n\n"
        f"Avg Total: **{tw['total'].mean():.1f}** (Mid-50% Band: **{p25:.0f}–{p75:.0f}**)\n\n"
        f"Under {vegas_tot}: **{tw_under:.0f}%**  |  {home} {vegas_spr:+.1f} Cover: **{tw_h_cov:.0f}%**"
    )
    receipts = pd.DataFrame([
        {
            "Yr": int(r.year),
            "Matchup": f"{str(r.away_team)[:8]} @ {str(r.home_team)[:8]}",
            "Score": f"{int(r.a_pts)}-{int(r.h_pts)}",
            "Tot": int(r.total),
            "Mar": f"{int(r.home_side_margin):+d}"
        }
        for r in tw.head(5).itertuples()
    ])
    with st.expander("View Top 5 Historical Twin Receipts"):
        st.dataframe(receipts, hide_index=True, use_container_width=True)

    # --- STEP 6 (UPGRADED): LIVE LOCKER-ROOM & PSYCH SCANNER ---
    st.subheader("6. Live Mindset & Quote Scanner")
    intel_a = score_intel_feed(fetch_team_intel(away))
    intel_h = score_intel_feed(fetch_team_intel(home))

    pulse_tbl = pd.DataFrame([
        {"Team": away, "Lock-In": intel_a["urgency"], "Inj Flags": intel_a["injury"], "Wear": intel_a["fatigue"], "Pulse": f"{intel_a['pulse']:+.1f}"},
        {"Team": home, "Lock-In": intel_h["urgency"], "Inj Flags": intel_h["injury"], "Wear": intel_h["fatigue"], "Pulse": f"{intel_h['pulse']:+.1f}"},
    ])
    st.dataframe(pulse_tbl, hide_index=True, use_container_width=True)

    auto_spr_shift = round(intel_h["pulse"] - intel_a["pulse"], 1) if auto_psych else 0.0
    if auto_psych and auto_spr_shift != 0:
        fav_side = home if auto_spr_shift > 0 else away
        st.caption(f"Auto-Pulse Active: Shifting spread {abs(auto_spr_shift):.1f} pts toward {fav_side} based on live locker-room & injury signals.")

    t1, t2 = st.tabs([f"{away} Feed", f"{home} Feed"])
    with t1:
        for n in intel_a["items"]:
            st.markdown(f"- `[{n['tag']}]` [{n['title']}]({n['link']}) *({n['date']})*")
    with t2:
        for n in intel_h["items"]:
            st.markdown(f"- `[{n['tag']}]` [{n['title']}]({n['link']}) *({n['date']})*")

    # --- STEP 7 (UPGRADED): 1,000-SIM GAME-FLOW BOX SCORE & 2-LEG POD ---
    r1 = pd.DataFrame([{
        "year": game_dt.year, "month": mon, "day_of_year": doy,
        "day_of_week": dow, "day_of_month": dom, "is_playoff": is_po,
        "h_pf10": h_st["pf10"], "h_pa10": h_st["pa10"],
        "a_pf10": a_st["pf10"], "a_pa10": a_st["pa10"],
        "h_pf5": h_st["pf5"], "h_pa5": h_st["pa5"],
        "a_pf5": a_st["pf5"], "a_pa5": a_st["pa5"],
        "h_net10": h_st["net10"], "a_net10": a_st["net10"],
        "h_pace": h_st["pace"], "a_pace": a_st["pace"],
        "h_rest": h_st["rest"], "a_rest": a_st["rest"],
        "h_b2b": h_st["b2b"], "a_b2b": a_st["b2b"],
        "h_gp": h_st["gp"], "a_gp": a_st["gp"],
        "h_g7": h_st["g7"], "a_g7": a_st["g7"],
        "h_g14": h_st["g14"], "a_g14": a_st["g14"],
    }])
    total_spr_adj = psych_spread + auto_spr_shift
    if neutral:
        r2 = pd.DataFrame([{
            "year": game_dt.year, "month": mon, "day_of_year": doy,
            "day_of_week": dow, "day_of_month": dom, "is_playoff": is_po,
            "h_pf10": a_st["pf10"], "h_pa10": a_st["pa10"],
            "a_pf10": h_st["pf10"], "a_pa10": h_st["pa10"],
            "h_pf5": a_st["pf5"], "h_pa5": a_st["pa5"],
            "a_pf5": h_st["pf5"], "a_pa5": h_st["pa5"],
            "h_net10": a_st["net10"], "a_net10": h_st["net10"],
            "h_pace": a_st["pace"], "a_pace": h_st["pace"],
            "h_rest": a_st["rest"], "a_rest": h_st["rest"],
            "h_b2b": a_st["b2b"], "a_b2b": h_st["b2b"],
            "h_gp": a_st["gp"], "a_gp": h_st["gp"],
            "h_g7": a_st["g7"], "a_g7": h_st["g7"],
            "h_g14": a_st["g14"], "a_g14": h_st["g14"],
        }])
        p_tot = (m_tot.predict(r1)[0] + m_tot.predict(r2)[0]) / 2 + psych_pace
        p_mar = (m_mar.predict(r1)[0] - m_mar.predict(r2)[0]) / 2 + total_spr_adj
    else:
        p_tot = m_tot.predict(r1)[0] + psych_pace
        p_mar = m_mar.predict(r1)[0] + total_spr_adj

    h_score = (p_tot + p_mar) / 2
    a_score = (p_tot - p_mar) / 2
    a_qs, h_qs, waves, sim = simulate_game_flow(
        a_score, h_score, a_prof, h_prof, vegas_tot, vegas_spr, playoff_mode
    )

    st.divider()
    st.subheader("7. Game-Flow Box Score & 1,000-Sim Edge")
    box = pd.DataFrame([
        {"Team": away, "Q1": a_qs[0], "Q2": a_qs[1], "1H": a_qs[0]+a_qs[1], "Q3": a_qs[2], "Q4": a_qs[3], "2H": a_qs[2]+a_qs[3], "Fin": sum(a_qs)},
        {"Team": home, "Q1": h_qs[0], "Q2": h_qs[1], "1H": h_qs[0]+h_qs[1], "Q3": h_qs[2], "Q4": h_qs[3], "2H": h_qs[2]+h_qs[3], "Fin": sum(h_qs)},
    ])
    st.dataframe(box, hide_index=True, use_container_width=True)

    st.caption(waves["script_tag"])
    wave_tbl = pd.DataFrame([
        {"Window": "Open 5m (Q1)", away: waves["a_first5"], home: waves["h_first5"], "Comb": round(waves["a_first5"] + waves["h_first5"], 1)},
        {"Window": "Final 5m (Q4)", away: waves["a_last5"], home: waves["h_last5"], "Comb": round(waves["a_last5"] + waves["h_last5"], 1)},
    ])
    st.dataframe(wave_tbl, hide_index=True, use_container_width=True)

    # 1,000-Sim Probability Metrics
    c1, c2, c3 = st.columns(3)
    best_side = home if sim["home_cover_pct"] >= sim["away_cover_pct"] else away
    best_spr = vegas_spr if best_side == home else -vegas_spr
    best_cov = max(sim["home_cover_pct"], sim["away_cover_pct"])
    c1.metric("Win Prob", f"{home if sim['home_win_pct']>=50 else away}", f"{max(sim['home_win_pct'], sim['away_win_pct']):.0f}%")
    c2.metric("Spread Cover", f"{best_side} {best_spr:+.1f}", f"{best_cov:.0f}% sim")
    c3.metric("Alt Total Hit", f"{sim['tot_side'][0]} {sim['alt_tot']:.1f}", f"{sim['alt_tot_hit']:.0f}% sim")

    st.caption(f"Sim Risk Profile: Blowout (15+ pts): {sim['blowout_pct']:.0f}%  |  OT Risk: {sim['ot_pct']:.0f}%")

    # Actionable 2-Leg Game Pod (Side/Alt + Alt Total)
    st.success(
        f"**2-LEG GAME POD:**\n\n"
        f"1. **Side:** {best_side} {best_spr:+.1f} ({best_cov:.0f}% sim cover)\n\n"
        f"2. **Total:** Alt {sim['tot_side']} {sim['alt_tot']:.1f} ({sim['alt_tot_hit']:.0f}% sim hit)"
    )

    st.subheader(f"8. {away} Projected Props & Injury Risk")
    st.dataframe(project_players(a_rot, a_out, sum(a_qs), a_st["g7"], a_st["b2b"], playoff_mode), hide_index=True, use_container_width=True)

    st.subheader(f"9. {home} Projected Props & Injury Risk")
    st.dataframe(project_players(h_rot, h_out, sum(h_qs), h_st["g7"], h_st["b2b"], playoff_mode), hide_index=True, use_container_width=True)
