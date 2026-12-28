# -*- coding: utf-8 -*-
"""Fantasy "geçen hafta" tablosu — admin Content Studio'nun Pazartesi sosyal medya paylaşımı için (LLM YOK, hepsi deterministik).

Girdi: maç bazlı oyuncu logları (fetch_player_gamelogs şeması), projeksiyon dosyası, fantezi hafta takvimi ve takım-hafta oyun sayıları
(data/{season}__fantasy_*.parquet). Fantezi haftası Pazartesi→Pazar (ET); sezon açılış haftası Salı başlar; All-Star haftası birleşik.

Bölümler (hepsi genel tablo sözleşmesiyle: {id, title, columns:[{key,label,type}], rows:[...]}):
  fp_leaders  — haftanın en çok fantezi puanı toplayanları (Yahoo H2H puanlama = config/fantasy_formats `yahoo_h2h_points` ağırlıkları;
                ESPN'in varsayılan puanlaması farklıdır, varsayılan Yahoo çünkü uygulamanın varsayılan formatı bu)
  cat_leaders — 9-cat haftalık değer: rotasyon havuzunda (hafta ≥ POOL_MIN dk) kategori başına z; FG%/FT% için hacim etkisi
                (isabet − havuz ort. yüzde × deneme); TO ters. Değer = z toplamı.
  over / under — beklentiyi aşanlar / hayal kırıklıkları: gerçek hafta puanı − taban × oynanan maç. Taban = haftadan ÖNCEKİ sezon
                ortalaması (≥ BASE_MIN_GAMES maç varsa), yoksa projeksiyon puan/maç (sezon içi harmanlanmış dosya; hafta oyunlarını da içerir —
                bu yüzden öncelik haftadan önceki gerçek ortalamada).
  risers      — waiver yükselenleri: SAHİPLİK VERİSİ YOK → proxy: sezon ortalaması düşük/orta (haftadan önceki puan/maç sırası > RISER_RANK_AFTER)
                oyuncuların hafta puanı/maç artışı + dakika artışı (hafta ≥ RISER_MIN_MPG dk/maç).
  schedule    — takım başına bu haftanın oynanan maçı ve sonraki haftanın maç sayısı / B2B'si (takvim avantajı = sonraki hafta − lig ortalaması).
"""

from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ET = ZoneInfo("America/New_York")
# Yahoo H2H puanlama (config/fantasy_formats.py yahoo_h2h_points ile AYNI)
FP_WEIGHTS = {"PTS": 1.0, "REB": 1.2, "AST": 1.5, "STL": 3.0, "BLK": 3.0, "TOV": -1.0}
CATS = ("PTS", "REB", "AST", "STL", "BLK", "FG3M")
POOL_MIN = 50.0            # 9-cat z havuzu: hafta toplamı en az bu kadar dakika (≈ 2 rotasyon maçı)
BASE_MIN_GAMES = 6         # haftadan önceki sezon ortalaması için asgari maç
OVER_MIN_BASE = 25.0       # beklenti sıralaması: taban puan/maç en az (≈ ilk ~150 oyuncu)
OVER_MIN_GAMES = 2
RISER_RANK_AFTER = 100     # haftadan önceki sezon puan/maç sırası bunun ötesindeyse "yükselen" adayı
RISER_MIN_BEFORE_GAMES = 4
RISER_MIN_GAMES = 2
RISER_MIN_MPG = 18.0
TOP_N = 10
GAMELOG_NEEDED = ["PLAYER_ID", "PLAYER_NAME", "TEAM_ABBREVIATION", "GAME_ID", "GAME_DATE", "MIN",
                  "FGM", "FGA", "FG3M", "FTM", "FTA", "REB", "AST", "STL", "BLK", "TOV", "PTS"]


def iso_label(d: dt.date) -> str:
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


def parse_week_label(label: str) -> dt.date:
    """'YYYY-Www' → o ISO haftasının Pazartesisi. Geçersizse ValueError."""
    try:
        y, w = label.upper().split("-W")
        return dt.date.fromisocalendar(int(y), int(w), 1)
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"Invalid week '{label}' (expected YYYY-Www, e.g. 2026-W50)") from e


def _d(x) -> dt.date:
    return pd.Timestamp(x).date()


def week_rows(weeks: pd.DataFrame) -> list[dict]:
    out = []
    for r in weeks.sort_values("WEEK").itertuples():
        out.append({"week_no": int(r.WEEK), "start": _d(r.START), "end": _d(r.END), "merged": bool(getattr(r, "ALL_STAR_MERGED", False)),
                    "playoff": bool(getattr(r, "IS_PLAYOFF", False))})
    for w in out:
        w["label"] = iso_label(w["start"])
    return out


def resolve_week(weeks: pd.DataFrame, label: str | None, today: dt.date | None = None) -> dict:
    """label yoksa: son TAMAMLANMIŞ fantezi haftası (bitiş < bugün, ET). Verilen ISO haftası: Pazartesisi fantezi haftasıyla örtüşen satır."""
    today = today or dt.datetime.now(ET).date()
    rows = week_rows(weeks)
    if label:
        mon = parse_week_label(label)
        hit = [w for w in rows if w["start"] <= mon + dt.timedelta(days=6) and w["end"] >= mon]
        if not hit:
            raise LookupError(f"No fantasy week for {label} in the {rows[0]['start'].year}-{rows[-1]['end'].year % 100:02d} calendar")
        w = hit[0]
    else:
        done = [x for x in rows if x["end"] < today]
        if not done:
            raise LookupError("No completed fantasy week yet")
        w = done[-1]
    w = dict(w)
    w["completed"] = w["end"] < today
    w["started"] = w["start"] <= today
    return w


def _fp(df: pd.DataFrame) -> pd.Series:
    return sum(df[k].astype(float) * v for k, v in FP_WEIGHTS.items())


def _num(x, nd=1):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), nd)


def _agg(g: pd.DataFrame) -> pd.DataFrame:
    s = g.groupby("PLAYER_ID").agg(
        PLAYER_NAME=("PLAYER_NAME", "last"), TEAM=("TEAM_ABBREVIATION", "last"), GP=("GAME_ID", "nunique"), MIN=("MIN", "sum"),
        PTS=("PTS", "sum"), REB=("REB", "sum"), AST=("AST", "sum"), STL=("STL", "sum"), BLK=("BLK", "sum"), TOV=("TOV", "sum"),
        FG3M=("FG3M", "sum"), FGM=("FGM", "sum"), FGA=("FGA", "sum"), FTM=("FTM", "sum"), FTA=("FTA", "sum"))
    s["FP"] = _fp(s)
    s["FPG"] = s["FP"] / s["GP"]
    s["MPG"] = s["MIN"] / s["GP"]
    return s


def _col(key, label, typ):
    return {"key": key, "label": label, "type": typ}


def _section(sid, title, cols, rows, note=None):
    d = {"id": sid, "title": title, "columns": cols, "rows": rows}
    if note:
        d["note"] = note
    return d


def build_week_table(gl: pd.DataFrame, proj: pd.DataFrame | None, weeks: pd.DataFrame, team_weeks: pd.DataFrame | None,
                     label: str | None = None, today: dt.date | None = None, now: dt.datetime | None = None,
                     owned_change: dict | None = None) -> dict:
    """Ana giriş. gl: maç logları (tüm sezon, haftadan sonrası da olabilir — süzülür)."""
    w = resolve_week(weeks, label, today)
    miss = [c for c in GAMELOG_NEEDED if c not in gl.columns]
    if miss:
        raise ValueError(f"gamelogs missing columns {miss}")
    gl = gl.copy()
    gl["_d"] = pd.to_datetime(gl["GAME_DATE"]).dt.date
    cur = gl[(gl["_d"] >= w["start"]) & (gl["_d"] <= w["end"])]
    if cur.empty:
        raise LookupError(f"No games in the logs for {w['label']} ({w['start']} → {w['end']})")
    before = gl[gl["_d"] < w["start"]]
    wk = _agg(cur)
    pre = _agg(before) if len(before) else pd.DataFrame(columns=wk.columns)
    sections = [
        _fp_leaders(wk),
        _cat_leaders(wk),
        *_over_under(wk, pre, proj),
        _risers(wk, pre, owned_change),
        _schedule(cur, w, weeks, team_weeks),
    ]
    now = now or dt.datetime.now(dt.timezone.utc)
    rng = f"{w['start']:%b} {w['start'].day} – {w['end']:%b} {w['end'].day}, {w['end'].year}"
    return {"title": f"Fantasy week in review — {rng}", "week": w["label"], "range": rng, "week_no": w["week_no"],
            "start": str(w["start"]), "end": str(w["end"]), "completed": w["completed"],
            "scoring": "Yahoo H2H points (PTS 1, REB 1.2, AST 1.5, STL 3, BLK 3, TO −1) and 9-cat",
            "players_with_games": int(len(wk)), "generated_at": now.isoformat(timespec="seconds"), "sections": sections}


def _fp_leaders(wk: pd.DataFrame) -> dict:
    t = wk.sort_values("FP", ascending=False).head(TOP_N)
    rows = [{"rank": i + 1, "player": r.PLAYER_NAME, "team": r.TEAM, "games": int(r.GP), "fp": _num(r.FP), "fpg": _num(r.FPG),
             "pts": int(r.PTS), "reb": int(r.REB), "ast": int(r.AST), "stl": int(r.STL), "blk": int(r.BLK), "tov": int(r.TOV)}
            for i, r in enumerate(t.itertuples())]
    cols = [_col("rank", "#", "rank"), _col("player", "Player", "text"), _col("team", "Team", "text"), _col("games", "GP", "int"),
            _col("fp", "Fantasy pts", "num"), _col("fpg", "FP/G", "num"), _col("pts", "PTS", "int"), _col("reb", "REB", "int"),
            _col("ast", "AST", "int"), _col("stl", "STL", "int"), _col("blk", "BLK", "int"), _col("tov", "TO", "int")]
    return _section("fp_leaders", "Top fantasy scorers (points league)", cols, rows)


def cat_values(wk: pd.DataFrame) -> pd.DataFrame:
    """Rotasyon havuzunda kategori z'leri + toplam değer."""
    pool = wk[wk["MIN"] >= POOL_MIN].copy()
    if len(pool) < 10:
        pool = wk.copy()
    z = pd.DataFrame(index=pool.index)
    for c in CATS:
        sd = pool[c].std(ddof=0)
        z[c] = (pool[c] - pool[c].mean()) / sd if sd > 0 else 0.0
    sd = pool["TOV"].std(ddof=0)
    z["TOV"] = -(pool["TOV"] - pool["TOV"].mean()) / sd if sd > 0 else 0.0
    for made, att, name in (("FGM", "FGA", "FG%"), ("FTM", "FTA", "FT%")):
        pct = pool[made].sum() / max(pool[att].sum(), 1.0)
        impact = pool[made] - pct * pool[att]
        sd = impact.std(ddof=0)
        z[name] = impact / sd if sd > 0 else 0.0
    out = pool.join(z.add_prefix("z_"))
    out["VALUE"] = z.sum(axis=1)
    return out


def _cat_leaders(wk: pd.DataFrame) -> dict:
    v = cat_values(wk).sort_values("VALUE", ascending=False).head(TOP_N)
    label = {"PTS": "PTS", "REB": "REB", "AST": "AST", "STL": "STL", "BLK": "BLK", "FG3M": "3PM", "TOV": "TO", "FG%": "FG%", "FT%": "FT%"}
    rows = []
    for i, r in enumerate(v.itertuples()):
        zs = {k: float(v.loc[r.Index, "z_" + k]) for k in label}
        best = [label[k] for k, _ in sorted(zs.items(), key=lambda kv: -kv[1])[:2] if zs[k] > 0.5]
        rows.append({"rank": i + 1, "player": r.PLAYER_NAME, "team": r.TEAM, "games": int(r.GP), "value": _num(r.VALUE, 2),
                     "strengths": ", ".join(best), "pts": int(r.PTS), "reb": int(r.REB), "ast": int(r.AST), "stl": int(r.STL),
                     "blk": int(r.BLK), "fg3m": int(r.FG3M), "fgpct": _num(100 * r.FGM / r.FGA, 1) if r.FGA else None,
                     "ftpct": _num(100 * r.FTM / r.FTA, 1) if r.FTA else None, "tov": int(r.TOV)})
    cols = [_col("rank", "#", "rank"), _col("player", "Player", "text"), _col("team", "Team", "text"), _col("games", "GP", "int"),
            _col("value", "9-cat value", "num"), _col("strengths", "Carried by", "text"), _col("pts", "PTS", "int"), _col("reb", "REB", "int"),
            _col("ast", "AST", "int"), _col("stl", "STL", "int"), _col("blk", "BLK", "int"), _col("fg3m", "3PM", "int"),
            _col("fgpct", "FG%", "pct"), _col("ftpct", "FT%", "pct"), _col("tov", "TO", "int")]
    return _section("cat_leaders", "Top 9-cat performers", cols, rows,
                    note="Value = sum of category z-scores of the week's totals vs. rotation players (≥50 min); FG%/FT% by volume impact; TO counts against.")


def _baseline(wk: pd.DataFrame, pre: pd.DataFrame, proj: pd.DataFrame | None) -> pd.DataFrame:
    base = pd.DataFrame(index=wk.index)
    base["pre_gp"] = pre["GP"].reindex(wk.index).fillna(0)
    base["pre_fpg"] = pre["FPG"].reindex(wk.index)
    base["proj_fpg"] = np.nan
    if proj is not None and len(proj) and "PLAYER_ID" in proj.columns:
        p = proj.drop_duplicates("PLAYER_ID").set_index("PLAYER_ID")
        if all(c in p.columns for c in FP_WEIGHTS):
            base["proj_fpg"] = _fp(p).reindex(wk.index)
    use_pre = base["pre_gp"] >= BASE_MIN_GAMES
    base["baseline"] = np.where(use_pre, base["pre_fpg"], base["proj_fpg"])
    base["source"] = np.where(use_pre, "season avg before week", "projection")
    return base


def _over_under(wk: pd.DataFrame, pre: pd.DataFrame, proj: pd.DataFrame | None) -> list[dict]:
    b = _baseline(wk, pre, proj)
    d = wk.join(b)
    d = d[(d["GP"] >= OVER_MIN_GAMES) & (d["baseline"] >= OVER_MIN_BASE)].copy()
    d["expected"] = d["baseline"] * d["GP"]
    d["diff"] = d["FP"] - d["expected"]
    cols = [_col("rank", "#", "rank"), _col("player", "Player", "text"), _col("team", "Team", "text"), _col("games", "GP", "int"),
            _col("fp", "Fantasy pts", "num"), _col("expected", "Expected", "num"), _col("diff", "vs expected", "num"),
            _col("fpg", "FP/G", "num"), _col("baseline", "Baseline FP/G", "num"), _col("source", "Baseline", "text")]

    def rows(t):
        return [{"rank": i + 1, "player": r.PLAYER_NAME, "team": r.TEAM, "games": int(r.GP), "fp": _num(r.FP), "expected": _num(r.expected),
                 "diff": _num(r.diff), "fpg": _num(r.FPG), "baseline": _num(r.baseline), "source": r.source} for i, r in enumerate(t.itertuples())]
    note = (f"Expected = baseline FP/G × games played. Baseline = season average before the week (≥{BASE_MIN_GAMES} games), else the projection. "
            f"Players with ≥{OVER_MIN_GAMES} games and baseline ≥ {OVER_MIN_BASE:g} FP/G.")
    return [_section("over", "Biggest overperformers vs. expectation", cols, rows(d.sort_values("diff", ascending=False).head(TOP_N)), note),
            _section("under", "Biggest disappointments vs. expectation", cols, rows(d.sort_values("diff").head(TOP_N)), note)]


def _risers(wk: pd.DataFrame, pre: pd.DataFrame, owned_change: dict | None = None) -> dict:
    """owned_change {player_id: yüzde puan değişimi} (Yahoo percent_owned anlık görüntüleri) varsa GERÇEK sahiplik değişimiyle sırala."""
    if owned_change:
        d = wk[(wk["GP"] >= RISER_MIN_GAMES)].copy()
        d["own"] = pd.Series(owned_change).reindex(d.index)
        d = d[d["own"].notna() & (d["own"] > 0)]
        t = d.sort_values("own", ascending=False).head(TOP_N)
        rows = [{"rank": i + 1, "player": r.PLAYER_NAME, "team": r.TEAM, "games": int(r.GP), "fpg": _num(r.FPG), "owned_change": _num(r.own), "mpg": _num(r.MPG)}
                for i, r in enumerate(t.itertuples())]
        cols = [_col("rank", "#", "rank"), _col("player", "Player", "text"), _col("team", "Team", "text"), _col("games", "GP", "int"),
                _col("fpg", "Week FP/G", "num"), _col("owned_change", "Yahoo owned change (pts)", "num"), _col("mpg", "Week MPG", "num")]
        if rows:
            return _section("risers", "Waiver risers (Yahoo ownership)", cols, rows,
                            note="Real Yahoo percent-owned change over the last ~7 days (snapshots from connected leagues), players with ≥2 games this week.")
    d = wk.copy()
    d["pre_gp"] = pre["GP"].reindex(d.index).fillna(0)
    d["pre_fpg"] = pre["FPG"].reindex(d.index)
    d["pre_mpg"] = pre["MPG"].reindex(d.index)
    rank = pre["FPG"].where(pre["GP"] >= RISER_MIN_BEFORE_GAMES).rank(ascending=False, method="first").reindex(d.index)
    d = d[(d["GP"] >= RISER_MIN_GAMES) & (d["pre_gp"] >= RISER_MIN_BEFORE_GAMES) & (d["MPG"] >= RISER_MIN_MPG) & (rank > RISER_RANK_AFTER)].copy()
    d["delta"] = d["FPG"] - d["pre_fpg"]
    t = d.sort_values("delta", ascending=False).head(TOP_N)
    rows = [{"rank": i + 1, "player": r.PLAYER_NAME, "team": r.TEAM, "games": int(r.GP), "fpg": _num(r.FPG), "season_fpg": _num(r.pre_fpg),
             "delta": _num(r.delta), "mpg": _num(r.MPG), "season_mpg": _num(r.pre_mpg)} for i, r in enumerate(t.itertuples())]
    cols = [_col("rank", "#", "rank"), _col("player", "Player", "text"), _col("team", "Team", "text"), _col("games", "GP", "int"),
            _col("fpg", "Week FP/G", "num"), _col("season_fpg", "Season FP/G", "num"), _col("delta", "Change", "num"),
            _col("mpg", "Week MPG", "num"), _col("season_mpg", "Season MPG", "num")]
    return _section("risers", "Waiver risers (production jump)", cols, rows,
                    note=f"No ownership data: proxy = players outside the top {RISER_RANK_AFTER} in pre-week FP/G whose FP/G rose most (≥{RISER_MIN_MPG:g} MPG, ≥{RISER_MIN_GAMES} games).")


def _schedule(cur: pd.DataFrame, w: dict, weeks: pd.DataFrame, team_weeks: pd.DataFrame | None) -> dict:
    played = cur.groupby("TEAM_ABBREVIATION")["GAME_ID"].nunique()
    nxt = pd.DataFrame()
    if team_weeks is not None and len(team_weeks):
        no = w["week_no"] + 1
        nxt = team_weeks[team_weeks["WEEK"] == no].set_index("TEAM")
    teams = sorted(set(played.index) | set(nxt.index))
    ng = {t: (float(nxt.at[t, "GAMES_EXPECTED"]) if "GAMES_EXPECTED" in nxt.columns and t in nxt.index else
              (float(nxt.at[t, "GAMES"]) if t in nxt.index else None)) for t in teams}
    vals = [v for v in ng.values() if v is not None]
    avg = float(np.mean(vals)) if vals else None
    rows = []
    for t in teams:
        n = ng[t]
        rows.append({"team": t, "games_this_week": int(played.get(t, 0)), "games_next_week": None if n is None else int(round(n)),
                     "b2b_next_week": int(nxt.at[t, "B2B"]) if t in nxt.index and "B2B" in nxt.columns else None,
                     "edge": None if n is None or avg is None else round(n - avg, 2)})
    rows.sort(key=lambda r: (-(r["games_next_week"] if r["games_next_week"] is not None else -1), r["b2b_next_week"] or 0, r["team"]))
    for i, r in enumerate(rows):
        r["rank"] = i + 1
    cols = [_col("rank", "#", "rank"), _col("team", "Team", "text"), _col("games_this_week", "Games this week", "int"),
            _col("games_next_week", "Games next week", "int"), _col("b2b_next_week", "Back-to-backs next week", "int"), _col("edge", "Schedule edge", "num")]
    return _section("schedule", "Schedule: games this week and next week's edge", cols, rows,
                    note="Edge = next week's games minus the league average. Teams with the most games next week help weekly-format managers.")
