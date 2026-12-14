# -*- coding: utf-8 -*-
"""Content Studio tabloları: oyuncu/takım maç kaydından (leaguegamelog P ve T) "dün gece" ve "geçen hafta".

SAF fonksiyonlar: DataFrame girer, JSON-uyumlu sözlük çıkar. Dosya/ağ/API bilgisi yok (api/content_studio.py
okur, api/content_sync.py çeker). Her tablo aynı biçimde:
    {"key", "title", "columns": [{"key","label","align"?}], "rows": [{col_key: değer}], "note"?}
böylece arayüzdeki TEK genel tablo bileşeni (ve CSV) hepsini, Fantasy'nin tablolarını da çizer.

Gün = GAME_DATE (stats.nba.com'un ET oyun günü). "Hafta" = Pazar→Cumartesi (ET oyun günleri).
Arketip rozeti: {PLAYER_ID: "Engine"} sözlüğü dışarıdan gelir (güncel sezon player_scores.primary_arch).
"""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pandas as pd

# stats.nba.com'dan zorunlu sütunlar (yoksa sync yazmaz: yarım tablo yerine hata)
REQUIRED_PLAYER = ["PLAYER_ID", "PLAYER_NAME", "TEAM_ABBREVIATION", "GAME_ID", "GAME_DATE", "MATCHUP", "MIN",
                   "FGM", "FGA", "FG3M", "FTM", "FTA", "OREB", "DREB", "REB", "AST", "STL", "BLK", "TOV", "PF", "PTS"]
REQUIRED_TEAM = ["TEAM_ABBREVIATION", "GAME_ID", "GAME_DATE", "MATCHUP", "WL", "PTS", "MIN"]

STAT_LABEL = {"PTS": "PTS", "REB": "REB", "AST": "AST", "STL": "STL", "BLK": "BLK", "FG3M": "3PM"}
# Sezon-yüksek işareti: sıradan (ör. sezon-yüksek 2 çalma) sayılmasın diye alt taban + önceki maç şartı
SEASON_HIGH_FLOOR = {"PTS": 20, "REB": 10, "AST": 8, "STL": 4, "BLK": 4, "FG3M": 5}
SEASON_HIGH_MIN_PRIOR = 5
OT_MINUTES = 5
REGULATION_TEAM_MINUTES = 240


# ── Zaman: ET oyun günü ─────────────────────────────────────────────────────

def _nth_sunday(year: int, month: int, n: int) -> date:
    d = date(year, month, 1)
    first = d + timedelta(days=(6 - d.weekday()) % 7)
    return first + timedelta(weeks=n - 1)


def et_now(now_utc: datetime | None = None) -> datetime:
    """UTC anı → ET duvar saati (ABD yaz saati kuralı; zoneinfo/tzdata gerektirmez: slim imajda yok olabilir)."""
    now_utc = now_utc or datetime.now(timezone.utc)
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    y = now_utc.year
    dst_start = datetime(y, 3, _nth_sunday(y, 3, 2).day, 7, tzinfo=timezone.utc)      # 02:00 EST
    dst_end = datetime(y, 11, _nth_sunday(y, 11, 1).day, 6, tzinfo=timezone.utc)      # 02:00 EDT
    offset = -4 if dst_start <= now_utc < dst_end else -5
    return (now_utc + timedelta(hours=offset)).replace(tzinfo=None)


def last_completed_week(today_et: date) -> tuple[str, str]:
    """Son TAMAMLANMIŞ Pazar→Cumartesi (bugünden önceki en yakın Cumartesi biten hafta)."""
    sat = today_et - timedelta(days=((today_et.weekday() - 5) % 7 or 7))    # bugünden ÖNCEKİ son Cumartesi
    return (sat - timedelta(days=6)).isoformat(), sat.isoformat()


def week_of(day: str) -> tuple[str, str]:
    """Verilen günü içeren Pazar→Cumartesi."""
    d = date.fromisoformat(day)
    sun = d - timedelta(days=(d.weekday() + 1) % 7)
    return sun.isoformat(), (sun + timedelta(days=6)).isoformat()


# ── Hazırlık ─────────────────────────────────────────────────────────────────

def _col(df: pd.DataFrame, name: str) -> pd.Series:
    return pd.to_numeric(df[name], errors="coerce").fillna(0) if name in df.columns else pd.Series(0, index=df.index)


def prepare(player_log: pd.DataFrame, team_log: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Sütunları normalleştirir; oyuncuya OPP, GMSC, DD/TD, sezon-yüksek işaretlerini ekler.
    Sezon-yüksek tüm sezon üzerinden hesaplanır (haftalık pencere önceki maçları görsün)."""
    p = player_log.copy()
    t = team_log.copy()
    for df in (p, t):
        df["GAME_DATE"] = df["GAME_DATE"].astype(str).str[:10]
        df["GAME_ID"] = df["GAME_ID"].astype(str)
    for c in ("MIN", "FGM", "FGA", "FG3M", "FG3A", "FTM", "FTA", "OREB", "DREB", "REB", "AST", "STL", "BLK",
              "TOV", "PF", "PTS", "PLUS_MINUS"):
        if c in p.columns or c in REQUIRED_PLAYER:
            p[c] = _col(p, c)
    p["OPP"] = p["MATCHUP"].astype(str).str.split().str[-1]
    p["IS_HOME"] = ~p["MATCHUP"].astype(str).str.contains("@", regex=False)
    # Hollinger oyun skoru: tek sayıda "ne kadar iyi oynadı" (üst sıralamak için)
    p["GMSC"] = (p["PTS"] + 0.4 * p["FGM"] - 0.7 * p["FGA"] - 0.4 * (p["FTA"] - p["FTM"]) + 0.7 * p["OREB"]
                 + 0.3 * p["DREB"] + p["STL"] + 0.7 * p["AST"] + 0.7 * p["BLK"] - 0.4 * p["PF"] - p["TOV"]).round(1)
    tens = (p[["PTS", "REB", "AST", "STL", "BLK"]] >= 10).sum(axis=1)
    p["DD"] = tens >= 2
    p["TD"] = tens >= 3
    p = p.sort_values(["PLAYER_ID", "GAME_DATE", "GAME_ID"]).reset_index(drop=True)
    g = p.groupby("PLAYER_ID")
    prior_games = g.cumcount()
    labels = {}
    for stat, floor in SEASON_HIGH_FLOOR.items():
        prior_max = g[stat].transform(lambda s: s.cummax().shift(1))
        hit = (p[stat] > prior_max.fillna(np.inf)) & (p[stat] >= floor) & (prior_games >= SEASON_HIGH_MIN_PRIOR)
        labels[stat] = np.where(hit, STAT_LABEL[stat], "")
    lab = pd.DataFrame(labels, index=p.index)
    flags = lab.apply(lambda r: ", ".join(x for x in r if x), axis=1)
    p["SEASON_HIGHS"] = flags
    return p, t


# ── Küçük yardımcılar ───────────────────────────────────────────────────────

def _col_spec(*items) -> list[dict]:
    out = []
    for it in items:
        key, label, *rest = it
        d = {"key": key, "label": label}
        if rest:
            d["align"] = rest[0]
        out.append(d)
    return out


def _tag(r) -> str:
    bits = []
    if r["TD"]:
        bits.append("TD")
    elif r["DD"]:
        bits.append("DD")
    if r["SEASON_HIGHS"]:
        bits.append(f"SH: {r['SEASON_HIGHS']}")
    return " · ".join(bits)


def _num(x, nd: int = 1):
    v = float(x)
    return int(v) if v == int(v) and nd == 0 else round(v, nd)


def _perf_rows(df: pd.DataFrame, arch: dict, with_date: bool) -> list[dict]:
    rows = []
    for _, r in df.iterrows():
        row = {"player": r["PLAYER_NAME"], "arch": arch.get(int(r["PLAYER_ID"]), ""), "team": r["TEAM_ABBREVIATION"],
               "opp": ("vs " if r["IS_HOME"] else "@ ") + str(r["OPP"]), "min": _num(r["MIN"], 0),
               "pts": int(r["PTS"]), "reb": int(r["REB"]), "ast": int(r["AST"]), "stl": int(r["STL"]),
               "blk": int(r["BLK"]), "fg3m": int(r["FG3M"]), "fg": f"{int(r['FGM'])}-{int(r['FGA'])}",
               "gmsc": float(r["GMSC"]), "tags": _tag(r)}
        if with_date:
            row["date"] = r["GAME_DATE"]
        rows.append(row)
    return rows


PERF_COLUMNS = [("player", "Player"), ("arch", "Archetype"), ("team", "Team"), ("opp", "Opp"), ("min", "MIN", "r"),
                ("pts", "PTS", "r"), ("reb", "REB", "r"), ("ast", "AST", "r"), ("stl", "STL", "r"),
                ("blk", "BLK", "r"), ("fg3m", "3PM", "r"), ("fg", "FG", "r"), ("gmsc", "GmSc", "r"), ("tags", "Notes")]


def _team_games(t: pd.DataFrame) -> pd.DataFrame:
    """Maç başına tek satır: away/home takım ve skor (takım maç kaydından)."""
    t = t.copy()
    t["IS_AWAY"] = t["MATCHUP"].astype(str).str.contains("@", regex=False)
    away = t[t["IS_AWAY"]].set_index("GAME_ID")
    home = t[~t["IS_AWAY"]].set_index("GAME_ID")
    both = away.join(home, lsuffix="_A", rsuffix="_H", how="inner")
    out = pd.DataFrame({"date": both["GAME_DATE_A"], "away": both["TEAM_ABBREVIATION_A"], "away_pts": both["PTS_A"].astype(int),
                        "home": both["TEAM_ABBREVIATION_H"], "home_pts": both["PTS_H"].astype(int),
                        "minutes": both["MIN_A"]})
    out["margin"] = (out["home_pts"] - out["away_pts"]).abs()
    out["winner"] = np.where(out["home_pts"] > out["away_pts"], out["home"], out["away"])
    out["ot"] = ((pd.to_numeric(out["minutes"], errors="coerce").fillna(REGULATION_TEAM_MINUTES)
                  - REGULATION_TEAM_MINUTES) / OT_MINUTES).clip(lower=0).round().astype(int)
    return out.reset_index()


def available_dates(p: pd.DataFrame) -> list[str]:
    return sorted(p["GAME_DATE"].unique().tolist(), reverse=True)


# ── Dün gece ────────────────────────────────────────────────────────────────

def last_night(p: pd.DataFrame, t: pd.DataFrame, arch: dict | None = None, day: str | None = None,
               top_n: int = 15) -> dict:
    """`day` verilmezse veri setindeki SON oyun günü. Dönüş: {kind, date, dates, tables, summary}."""
    arch = arch or {}
    dates = available_dates(p)
    if not dates:
        return {"kind": "last-night", "date": None, "dates": [], "tables": [], "summary": {"games": 0, "players": 0}}
    day = day if day in dates else dates[0]
    pd_day = p[p["GAME_DATE"] == day]
    games = _team_games(t[t["GAME_DATE"] == day]).sort_values(["margin"]).reset_index(drop=True) if not t.empty else pd.DataFrame()

    tables = []
    if not games.empty:
        tables.append({"key": "scores", "title": "Scores", "columns": _col_spec(
            ("away", "Away"), ("away_pts", "PTS", "r"), ("home", "Home"), ("home_pts", "PTS", "r"),
            ("winner", "Winner"), ("margin", "Margin", "r"), ("ot", "OT", "r")),
            "rows": [{k: (int(v) if isinstance(v, (np.integer,)) else v) for k, v in r.items()
                      if k in ("away", "away_pts", "home", "home_pts", "winner", "margin", "ot")}
                     for r in games.to_dict("records")]})

    top = pd_day.sort_values(["GMSC", "PTS"], ascending=False).head(top_n)
    tables.append({"key": "top", "title": f"Top performances (by Game Score, top {top_n})",
                   "columns": _col_spec(*PERF_COLUMNS), "rows": _perf_rows(top, arch, False),
                   "note": "GmSc = Hollinger game score. SH = season high (needs 5+ prior games and a floor: "
                           "PTS 20, REB 10, AST 8, STL 4, BLK 4, 3PM 5)."})

    leaders = []
    for stat in ("PTS", "REB", "AST", "STL", "BLK", "FG3M"):
        best = pd_day[pd_day[stat] > 0].sort_values([stat, "GMSC"], ascending=False).head(5)     # 0 liderlik değil
        for rank, (_, r) in enumerate(best.iterrows(), 1):
            leaders.append({"category": STAT_LABEL[stat], "rank": rank, "player": r["PLAYER_NAME"],
                            "arch": arch.get(int(r["PLAYER_ID"]), ""), "team": r["TEAM_ABBREVIATION"],
                            "opp": ("vs " if r["IS_HOME"] else "@ ") + str(r["OPP"]), "value": int(r[stat])})
    tables.append({"key": "leaders", "title": "Category leaders", "columns": _col_spec(
        ("category", "Stat"), ("rank", "#", "r"), ("player", "Player"), ("arch", "Archetype"), ("team", "Team"),
        ("opp", "Opp"), ("value", "Value", "r")), "rows": leaders})

    milestones = pd_day[pd_day["DD"] | (pd_day["SEASON_HIGHS"] != "")].sort_values("GMSC", ascending=False)
    tables.append({"key": "milestones", "title": "Double-doubles, triple-doubles and season highs",
                   "columns": _col_spec(*PERF_COLUMNS), "rows": _perf_rows(milestones, arch, False)})
    return {"kind": "last-night", "date": day, "dates": dates[:60], "tables": tables,
            "summary": {"games": int(len(games)), "players": int(len(pd_day)), "triple_doubles": int(pd_day["TD"].sum()),
                        "double_doubles": int(pd_day["DD"].sum())}}


# ── Geçen hafta ─────────────────────────────────────────────────────────────

def last_week(p: pd.DataFrame, t: pd.DataFrame, arch: dict | None = None, start: str | None = None,
              end: str | None = None, today_et: date | None = None, top_n: int = 15) -> dict:
    """Pazar→Cumartesi penceresi. start verilmezse son tamamlanmış hafta (today_et'e göre)."""
    arch = arch or {}
    if start is None:
        start, end = last_completed_week(today_et or et_now().date())
    elif end is None:
        start, end = week_of(start)
    win = p[(p["GAME_DATE"] >= start) & (p["GAME_DATE"] <= end)]
    twin = t[(t["GAME_DATE"] >= start) & (t["GAME_DATE"] <= end)]
    out = {"kind": "last-week", "start": start, "end": end, "tables": [],
           "summary": {"games": 0, "players": int(win["PLAYER_ID"].nunique()) if not win.empty else 0}}
    if win.empty:
        return out
    games = _team_games(twin) if not twin.empty else pd.DataFrame()
    out["summary"]["games"] = int(len(games))

    # 1) Haftanın en iyi performansları
    top = win.sort_values(["GMSC", "PTS"], ascending=False).head(top_n)
    out["tables"].append({"key": "top", "title": f"Best performances of the week (top {top_n})",
                          "columns": _col_spec(("date", "Date"), *PERF_COLUMNS), "rows": _perf_rows(top, arch, True),
                          "note": "Ranked by Hollinger game score."})

    # 2) Haftalık ortalama liderleri — min maç şartı SEZON-GÖRELİ: haftada en çok maç oynayan takımın %60'ı
    team_gp = twin.groupby("TEAM_ABBREVIATION")["GAME_ID"].nunique() if not twin.empty else pd.Series(dtype=int)
    max_gp = int(team_gp.max()) if len(team_gp) else int(win.groupby("PLAYER_ID").size().max())
    min_gp = max(2, math.ceil(0.6 * max_gp))
    agg = win.groupby(["PLAYER_ID", "PLAYER_NAME"], as_index=False).agg(
        TEAM=("TEAM_ABBREVIATION", "last"), GP=("GAME_ID", "nunique"), MIN=("MIN", "mean"), PTS=("PTS", "mean"),
        REB=("REB", "mean"), AST=("AST", "mean"), STL=("STL", "mean"), BLK=("BLK", "mean"), FG3M=("FG3M", "mean"),
        GMSC=("GMSC", "mean"))
    elig = agg[agg["GP"] >= min_gp]
    rows = []
    for stat in ("PTS", "REB", "AST", "STL", "BLK", "FG3M"):
        best = elig[elig[stat] > 0].sort_values([stat, "GMSC"], ascending=False).head(5)
        for rank, (_, r) in enumerate(best.iterrows(), 1):
            rows.append({"category": STAT_LABEL[stat], "rank": rank, "player": r["PLAYER_NAME"],
                         "arch": arch.get(int(r["PLAYER_ID"]), ""), "team": r["TEAM"], "gp": int(r["GP"]),
                         "min": _num(r["MIN"]), "avg": round(float(r[stat]), 1)})
    out["tables"].append({"key": "leaders", "title": "Weekly average leaders", "columns": _col_spec(
        ("category", "Stat"), ("rank", "#", "r"), ("player", "Player"), ("arch", "Archetype"), ("team", "Team"),
        ("gp", "GP", "r"), ("min", "MIN", "r"), ("avg", "Avg", "r")), "rows": rows,
        "note": f"Minimum {min_gp} games (60% of the {max_gp} games the busiest team played this week)."})

    # 3) Takım haftalık rekoru
    if not twin.empty:
        tw = twin.merge(twin[["GAME_ID", "TEAM_ABBREVIATION", "PTS"]], on="GAME_ID", suffixes=("", "_OPP"))
        tw = tw[tw["TEAM_ABBREVIATION"] != tw["TEAM_ABBREVIATION_OPP"]]
        tw["MARGIN"] = pd.to_numeric(tw["PTS"], errors="coerce") - pd.to_numeric(tw["PTS_OPP"], errors="coerce")
        rec = tw.groupby("TEAM_ABBREVIATION").agg(
            W=("WL", lambda s: int((s == "W").sum())), L=("WL", lambda s: int((s == "L").sum())),
            PF=("PTS", "mean"), PA=("PTS_OPP", "mean"), NET=("MARGIN", "mean")).reset_index()
        rec = rec.sort_values(["W", "NET"], ascending=False)
        out["tables"].append({"key": "teams", "title": "Team records of the week", "columns": _col_spec(
            ("team", "Team"), ("record", "W-L", "r"), ("pf", "PTS/G", "r"), ("pa", "Opp/G", "r"), ("net", "Net", "r")),
            "rows": [{"team": r.TEAM_ABBREVIATION, "record": f"{r.W}-{r.L}", "pf": round(float(r.PF), 1),
                      "pa": round(float(r.PA), 1), "net": round(float(r.NET), 1)} for r in rec.itertuples()]})

    # 4) Sürprizler: haftalık GmSc'nin, oyuncunun haftadan ÖNCEKİ sezon GmSc ortalamasına farkı
    before = p[p["GAME_DATE"] < start]
    prior = before.groupby("PLAYER_ID").agg(PRIOR_GP=("GAME_ID", "nunique"), PRIOR_GMSC=("GMSC", "mean"),
                                           PRIOR_PTS=("PTS", "mean"), PRIOR_MIN=("MIN", "mean"))
    # Güvenilir ortalama: sezon-göreli — önceki maç şartı, oynanmış maç sayısının %40'ı (3 ile 10 arası)
    need_prior = int(min(10, max(3, round(0.4 * (prior["PRIOR_GP"].max() if len(prior) else 0)))))
    sup = agg.merge(prior, left_on="PLAYER_ID", right_index=True)
    sup = sup[(sup["PRIOR_GP"] >= need_prior) & (sup["GP"] >= min(2, min_gp))]
    sup["DELTA"] = sup["GMSC"] - sup["PRIOR_GMSC"]
    sup = sup.sort_values("DELTA", ascending=False).head(top_n)
    out["tables"].append({"key": "surprises", "title": "Surprises: furthest above their own season average",
        "columns": _col_spec(("player", "Player"), ("arch", "Archetype"), ("team", "Team"), ("gp", "GP", "r"),
                             ("gmsc", "Week GmSc", "r"), ("prior_gmsc", "Season GmSc", "r"), ("delta", "Diff", "r"),
                             ("pts", "Week PTS", "r"), ("prior_pts", "Season PTS", "r")),
        "rows": [{"player": r.PLAYER_NAME, "arch": arch.get(int(r.PLAYER_ID), ""), "team": r.TEAM, "gp": int(r.GP),
                  "gmsc": round(float(r.GMSC), 1), "prior_gmsc": round(float(r.PRIOR_GMSC), 1),
                  "delta": round(float(r.DELTA), 1), "pts": round(float(r.PTS), 1),
                  "prior_pts": round(float(r.PRIOR_PTS), 1)} for r in sup.itertuples()],
        "note": f"Season average is measured before the week and needs {need_prior}+ earlier games."})
    return out
