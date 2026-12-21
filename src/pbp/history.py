# -*- coding: utf-8 -*-
"""F1 — Takım tarihi (yalnız maç kaydı): Elo, Scorigami, Margins, One of One.

SAF fonksiyonlar: takım/oyuncu maç kaydı çerçevesi girer, JSON-uyumlu sözlük/çerçeve çıkar.
Maç kaydı şeması (leaguegamelog): takım için TEAM_ID, TEAM_ABBREVIATION, TEAM_NAME, GAME_ID, GAME_DATE,
MATCHUP ("GSW vs. LAL" ev · "GSW @ LAL" deplasman), PTS, SEASON, SEASON_TYPE (WL varsa kullanılır).
"""
from __future__ import annotations

import math

import numpy as np

import pandas as pd

# ── Franchise eşlemesi (kısaltma → franchise kimliği) ─────────────────────────
# Elo'nun 1946'dan sürekli akması için taşınan/yeniden adlanan takımlar tek zincirde. Anahtar: tarihsel
# kısaltma; değer: franchise etiketi (bugünkü kısaltma). Listede olmayan kısaltma kendisidir.
FRANCHISE = {
    "NOP": "NOP", "NOH": "NOP", "NOK": "NOP",
    "BKN": "BKN", "NJN": "BKN",
    "OKC": "OKC", "SEA": "OKC",
    "MEM": "MEM", "VAN": "MEM",
    "CHA": "CHA", "CHH": "NOP",          # eski Charlotte Hornets (CHH, 1988-2002) → New Orleans; CHA = 2004+ Bobcats/Hornets
    "WAS": "WAS", "WSB": "WAS", "BAL": "WAS",
    "SAC": "SAC", "KCK": "SAC", "KCO": "SAC", "CIN": "SAC", "ROC": "SAC",
    "LAC": "LAC", "SDC": "LAC", "BUF": "LAC",
    "UTA": "UTA", "NOJ": "UTA",
    "GSW": "GSW", "SFW": "GSW", "PHW": "GSW",
    "PHI": "PHI", "SYR": "PHI",
    "ATL": "ATL", "STL": "ATL", "MLH": "ATL", "TRI": "ATL",
    "LAL": "LAL", "MNL": "LAL",
    "DET": "DET", "FTW": "DET",
    "HOU": "HOU", "SDR": "HOU",
    "SAS": "SAS", "SAN": "SAS",           # SAN: eski San Antonio kodu (stats.nba.com tarihsel)
    "UTH": "UTA",                         # Utah Jazz eski kodu
    "PHO": "PHX", "PHX": "PHX",
    "NYN": "BKN", "BRK": "BKN",           # New York Nets, Brooklyn alternatif kodu
    "CHO": "CHA",                         # Charlotte Hornets 2014+ alternatif kodu
    "CHP": "WAS", "CHZ": "WAS",           # Chicago Packers / Zephyrs → Baltimore/Washington zinciri
    "GOS": "GSW", "NOR": "NOP",
}

START_ELO = 1500.0
K_FACTOR = 20.0
HOME_ADV = 100.0
SEASON_REVERT = 0.25            # sezon başında ortalamaya (1505) %25 çekilir
LEAGUE_MEAN = 1505.0


def franchise(abbr: str, season_start: int | None = None) -> str:
    """Kısaltma → franchise etiketi (season_start şimdilik kullanılmıyor; ileride aynı kısaltma farklı franchise
    olursa ayrım için imzada duruyor)."""
    return FRANCHISE.get(str(abbr), str(abbr))


def _season_start_of(row_season) -> int:
    return int(str(row_season)[:4])


def games_from_team_log(team: pd.DataFrame) -> pd.DataFrame:
    """Takım-maç satırlarını (2 satır/maç) tek satırlık maçlara çevirir.
    Çıktı: GAME_ID, GAME_DATE, SEASON, SEASON_TYPE, HOME, AWAY (kısaltma), HOME_NAME, AWAY_NAME, HOME_PTS, AWAY_PTS."""
    if team is None or team.empty:
        return pd.DataFrame(columns=["GAME_ID", "GAME_DATE", "SEASON", "SEASON_TYPE", "HOME", "AWAY",
                                     "HOME_NAME", "AWAY_NAME", "HOME_PTS", "AWAY_PTS"])
    t = team.copy()
    t["GAME_ID"] = t["GAME_ID"].astype(str)
    t["_home"] = t["MATCHUP"].astype(str).str.contains(" vs. ", regex=False)
    if "SEASON" not in t.columns:
        t["SEASON"] = ""
    if "SEASON_TYPE" not in t.columns:
        t["SEASON_TYPE"] = ""
    if "TEAM_NAME" not in t.columns:
        t["TEAM_NAME"] = t["TEAM_ABBREVIATION"]
    h = t[t["_home"]].drop_duplicates("GAME_ID").set_index("GAME_ID")
    a = t[~t["_home"]].drop_duplicates("GAME_ID").set_index("GAME_ID")
    ids = h.index.intersection(a.index)
    out = pd.DataFrame({
        "GAME_DATE": h.loc[ids, "GAME_DATE"].astype(str).str[:10], "SEASON": h.loc[ids, "SEASON"],
        "SEASON_TYPE": h.loc[ids, "SEASON_TYPE"],
        "HOME": h.loc[ids, "TEAM_ABBREVIATION"], "AWAY": a.loc[ids, "TEAM_ABBREVIATION"],
        "HOME_NAME": h.loc[ids, "TEAM_NAME"], "AWAY_NAME": a.loc[ids, "TEAM_NAME"],
        "HOME_PTS": pd.to_numeric(h.loc[ids, "PTS"], errors="coerce"),
        "AWAY_PTS": pd.to_numeric(a.loc[ids, "PTS"], errors="coerce")})
    out = out.dropna(subset=["HOME_PTS", "AWAY_PTS"]).reset_index().rename(columns={"index": "GAME_ID"})
    out["HOME_PTS"] = out["HOME_PTS"].astype(int)
    out["AWAY_PTS"] = out["AWAY_PTS"].astype(int)
    return out.sort_values(["GAME_DATE", "GAME_ID"]).reset_index(drop=True)


def _records(df: pd.DataFrame) -> list[dict]:
    """numpy türlerinden arınmış kayıt listesi (JSON'a doğrudan gider)."""
    import json
    return json.loads(df.to_json(orient="records"))


# ── Elo ──────────────────────────────────────────────────────────────────────

def _mov_multiplier(margin: int, elo_diff_winner: float) -> float:
    """538 tarzı: büyük farkta daha çok güncelleme, ama favori büyük kazanınca şişmesin."""
    return ((abs(margin) + 3) ** 0.8) / (7.5 + 0.006 * elo_diff_winner)


def compute_elo(games: pd.DataFrame, k: float = K_FACTOR, home_adv: float = HOME_ADV) -> dict:
    """Tüm maçlardan franchise Elo'su. Döndürür:
    {"games": maç başına DataFrame (ön/son Elo, beklenen kazanma),
     "seasons": sezon sonu/zirve Elo satırları, "current": {franchise: Elo}}"""
    elo: dict[str, float] = {}
    rows, season_end, last_season = [], {}, None
    peak: dict[tuple, tuple] = {}
    for g in games.itertuples(index=False):
        s = _season_start_of(g.SEASON) if str(g.SEASON) else int(str(g.GAME_DATE)[:4])
        if last_season is not None and s != last_season:
            for f in elo:
                elo[f] = elo[f] * (1 - SEASON_REVERT) + LEAGUE_MEAN * SEASON_REVERT
        last_season = s
        fh, fa = franchise(g.HOME, s), franchise(g.AWAY, s)
        eh, ea = elo.setdefault(fh, START_ELO), elo.setdefault(fa, START_ELO)
        diff = eh + home_adv - ea
        p_home = 1.0 / (1.0 + 10 ** (-diff / 400.0))
        margin = g.HOME_PTS - g.AWAY_PTS
        if margin == 0:
            continue
        home_won = margin > 0
        winner_diff = diff if home_won else -diff
        shift = k * _mov_multiplier(margin, winner_diff) * ((1.0 if home_won else 0.0) - p_home)
        elo[fh], elo[fa] = eh + shift, ea - shift
        rows.append((g.GAME_ID, g.GAME_DATE, s, fh, fa, round(eh, 1), round(ea, 1), round(p_home, 4),
                     round(elo[fh], 1), round(elo[fa], 1), int(home_won)))
        for f in (fh, fa):
            season_end[(s, f)] = (elo[f], g.GAME_DATE)
            if (s, f) not in peak or elo[f] > peak[(s, f)][0]:
                peak[(s, f)] = (elo[f], g.GAME_DATE)
    gm = pd.DataFrame(rows, columns=["GAME_ID", "GAME_DATE", "SEASON_START", "HOME_FR", "AWAY_FR", "HOME_ELO_PRE",
                                     "AWAY_ELO_PRE", "P_HOME", "HOME_ELO_POST", "AWAY_ELO_POST", "HOME_WON"])
    seasons = pd.DataFrame(
        [(s, f, round(v[0], 1), round(peak[(s, f)][0], 1), peak[(s, f)][1]) for (s, f), v in season_end.items()],
        columns=["SEASON_START", "FRANCHISE", "END_ELO", "PEAK_ELO", "PEAK_DATE"])
    return {"games": gm, "seasons": seasons, "current": {f: round(v, 1) for f, v in elo.items()}}


def elo_leaderboard(elo: dict, kind: str = "peak", limit: int = 25) -> list[dict]:
    """Sezon-bazlı zirve ya da sezon sonu Elo'su en yüksek takım-sezonları (tüm zamanlar)."""
    col = "PEAK_ELO" if kind == "peak" else "END_ELO"
    s = elo["seasons"].sort_values(col, ascending=False).head(limit)
    return [{"season": f"{int(r.SEASON_START)}-{(int(r.SEASON_START) + 1) % 100:02d}", "franchise": r.FRANCHISE,
             "end_elo": float(r.END_ELO), "peak_elo": float(r.PEAK_ELO), "peak_date": r.PEAK_DATE}
            for r in s.itertuples(index=False)]


def champions_from_games(games: pd.DataFrame) -> dict[int, str]:
    """{sezon_başlangıç_yılı: şampiyon franchise}: o sezonun playoff'larının SON maçını kazanan (Finals son maçı)."""
    if games is None or games.empty or "SEASON_TYPE" not in games.columns:
        return {}
    po = games[(games["SEASON_TYPE"] == "Playoffs") & (games["HOME_PTS"] != games["AWAY_PTS"])]
    out = {}
    for season, g in po.groupby("SEASON"):
        last = g.sort_values(["GAME_DATE", "GAME_ID"]).iloc[-1]
        s = _season_start_of(season)
        out[s] = franchise(last.HOME if last.HOME_PTS > last.AWAY_PTS else last.AWAY, s)
    return out


def champion_elo(elo: dict, champions: dict[int, str]) -> list[dict]:
    """champions: {sezon_başlangıç_yılı: franchise}. Şampiyonun sezon-sonu Elo'su ve lig sırası."""
    out = []
    se = elo["seasons"]
    for s, f in sorted(champions.items()):
        sub = se[se["SEASON_START"] == s].sort_values("END_ELO", ascending=False).reset_index(drop=True)
        row = sub[sub["FRANCHISE"] == f]
        if row.empty:
            continue
        out.append({"season": f"{s}-{(s + 1) % 100:02d}", "franchise": f, "end_elo": float(row.iloc[0]["END_ELO"]),
                    "rank": int(row.index[0]) + 1, "of": int(len(sub))})
    return out


# ── Scorigami ────────────────────────────────────────────────────────────────

def scorigami(games: pd.DataFrame) -> dict:
    """Her (kazanan, kaybeden) skor çifti kaç kez görüldü. İlk görülme tarihi/maçı ve bir kez görülenler.
    {"table": [{winner, loser, count, first_date, first_game_id}], "unique": bir kez görülen çift sayısı, "games": N}"""
    if games.empty:
        return {"table": [], "unique": 0, "games": 0, "distinct": 0}
    g = games[games["HOME_PTS"] != games["AWAY_PTS"]].copy()
    g["W"] = g[["HOME_PTS", "AWAY_PTS"]].max(axis=1)
    g["L"] = g[["HOME_PTS", "AWAY_PTS"]].min(axis=1)
    g = g.sort_values(["GAME_DATE", "GAME_ID"])
    grp = g.groupby(["W", "L"])
    t = grp.agg(count=("GAME_ID", "size"), first_date=("GAME_DATE", "first"), first_game_id=("GAME_ID", "first"))
    t = t.reset_index().rename(columns={"W": "winner", "L": "loser"})
    return {"table": _records(t), "unique": int((t["count"] == 1).sum()), "games": int(len(g)),
            "distinct": int(len(t))}


def scorigami_lookup(games: pd.DataFrame, winner: int, loser: int) -> dict:
    """Bu skor daha önce kaç kez görüldü? (count=0 → yeni scorigami)"""
    if games.empty:
        return {"winner": int(winner), "loser": int(loser), "count": 0, "scorigami": True}
    w = games[["HOME_PTS", "AWAY_PTS"]].max(axis=1)
    lo = games[["HOME_PTS", "AWAY_PTS"]].min(axis=1)
    hit = games[(w == winner) & (lo == loser)].sort_values(["GAME_DATE", "GAME_ID"])
    out = {"winner": int(winner), "loser": int(loser), "count": int(len(hit)), "scorigami": hit.empty}
    if not hit.empty:
        out["first_date"] = str(hit.iloc[0]["GAME_DATE"])
        out["last_date"] = str(hit.iloc[-1]["GAME_DATE"])
    return out


def new_scorigamis(games: pd.DataFrame, date: str) -> list[dict]:
    """Verilen günde (ET GAME_DATE) ilk kez görülen skorlar: o günden ÖNCE hiç görülmemiş çiftler."""
    if games.empty:
        return []
    w = games[["HOME_PTS", "AWAY_PTS"]].max(axis=1)
    lo = games[["HOME_PTS", "AWAY_PTS"]].min(axis=1)
    before = set(zip(w[games["GAME_DATE"] < date], lo[games["GAME_DATE"] < date]))
    seen_today, out = set(), []
    for r in games[games["GAME_DATE"] == date].sort_values("GAME_ID").itertuples():
        pair = (max(r.HOME_PTS, r.AWAY_PTS), min(r.HOME_PTS, r.AWAY_PTS))
        if pair[0] == pair[1] or pair in before or pair in seen_today:
            continue
        seen_today.add(pair)
        out.append({"game_id": r.GAME_ID, "date": date, "home": r.HOME, "away": r.AWAY,
                    "home_pts": int(r.HOME_PTS), "away_pts": int(r.AWAY_PTS)})
    return out


# ── Margins ──────────────────────────────────────────────────────────────────

def margins(games: pd.DataFrame, limit: int = 25) -> dict:
    """Fark dağılımı + en büyük farklı maçlar. (Geri dönüşler F2'de kazanma olasılığıyla.)"""
    if games.empty:
        return {"histogram": [], "biggest": [], "closest": [], "games": 0, "mean_margin": None}
    g = games[games["HOME_PTS"] != games["AWAY_PTS"]].copy()
    g["MARGIN"] = (g["HOME_PTS"] - g["AWAY_PTS"]).abs()
    hist = g["MARGIN"].value_counts().sort_index()
    cols = ["GAME_ID", "GAME_DATE", "HOME", "AWAY", "HOME_PTS", "AWAY_PTS", "MARGIN"]
    rec = lambda f: [{k.lower(): v for k, v in r.items()} for r in _records(f[cols])]  # noqa: E731
    return {"games": int(len(g)), "mean_margin": round(float(g["MARGIN"].mean()), 2),
            "histogram": [{"margin": int(m), "games": int(n)} for m, n in hist.items()],
            "biggest": rec(g.sort_values(["MARGIN", "GAME_DATE"], ascending=[False, True]).head(limit)),
            "closest": rec(g[g["MARGIN"] == 1].sort_values("GAME_DATE", ascending=False).head(limit))}


# ── One of One ───────────────────────────────────────────────────────────────

def one_of_one(player_log: pd.DataFrame, stats=("PTS", "REB", "AST"), limit: int = 50,
               min_pts: int | None = None) -> dict:
    """Oyuncu maç kaydında (PTS-REB-AST) çizgisi TARİHTE yalnız bir kez görülmüş maçlar.
    Satırda üç istatistikten biri NaN ise atlanır (eski sezonlarda AST/REB eksik olabilir)."""
    cols = list(stats)
    if player_log is None or player_log.empty or any(c not in player_log.columns for c in cols):
        return {"lines": [], "total_lines": 0, "unique": 0, "games": 0}
    d = player_log.dropna(subset=cols).copy()
    for c in cols:
        d[c] = d[c].astype(int)
    d["LINE_KEY"] = d[cols].astype(str).agg("-".join, axis=1)
    sizes = d.groupby("LINE_KEY")["LINE_KEY"].transform("size")
    uniq = d[sizes == 1]
    if min_pts is not None:
        uniq = uniq[uniq["PTS"] >= min_pts]
    uniq = uniq.sort_values(["PTS", "GAME_DATE"], ascending=[False, False])
    out = [{"player_id": int(r.PLAYER_ID), "player": r.PLAYER_NAME, "game_id": str(r.GAME_ID),
            "date": str(r.GAME_DATE)[:10], "team": r.TEAM_ABBREVIATION, "line": r.LINE_KEY,
            **{c.lower(): int(getattr(r, c)) for c in cols}}
           for r in uniq.head(limit).itertuples(index=False)] if not uniq.empty else []
    return {"lines": out, "total_lines": int(d["LINE_KEY"].nunique()), "unique": int((sizes == 1).sum()),
            "games": int(len(d))}


# ── Rivalries (franchise çiftleri) ───────────────────────────────────────────

def _fr_games(games: pd.DataFrame) -> pd.DataFrame:
    """Maçlar + franchise etiketleri + kazanan franchise."""
    g = games[games["HOME_PTS"] != games["AWAY_PTS"]].copy()
    g["HF"] = g["HOME"].map(franchise)
    g["AF"] = g["AWAY"].map(franchise)
    g["WF"] = np.where(g["HOME_PTS"] > g["AWAY_PTS"], g["HF"], g["AF"])
    g["MARGIN"] = (g["HOME_PTS"] - g["AWAY_PTS"]).abs()
    return g


def head_to_head(games: pd.DataFrame, a: str, b: str, recent: int = 10) -> dict:
    """İki franchise arası: maç, galibiyetler, ort. fark, en uzun seri, playoff maçları ve serileri, son maçlar."""
    a, b = franchise(a), franchise(b)
    g = _fr_games(games)
    m = g[((g["HF"] == a) & (g["AF"] == b)) | ((g["HF"] == b) & (g["AF"] == a))].sort_values(["GAME_DATE", "GAME_ID"])
    if m.empty:
        return {"a": a, "b": b, "games": 0}
    wins = {a: int((m["WF"] == a).sum()), b: int((m["WF"] == b).sum())}
    streak, best, cur_w, cur_n = {a: 0, b: 0}, {a: 0, b: 0}, None, 0
    for w in m["WF"]:
        cur_n = cur_n + 1 if w == cur_w else 1
        cur_w = w
        best[w] = max(best[w], cur_n)
    po = m[m["SEASON_TYPE"] == "Playoffs"]
    series = []
    for season, p in po.groupby("SEASON"):
        wa, wb = int((p["WF"] == a).sum()), int((p["WF"] == b).sum())
        series.append({"season": season, a: wa, b: wb, "winner": a if wa > wb else b if wb > wa else None})
    last = m.tail(recent)
    return {"a": a, "b": b, "games": int(len(m)), "wins": wins, "avg_margin": round(float(m["MARGIN"].mean()), 2),
            "longest_streak": best, "playoff_games": int(len(po)), "playoff_series": series,
            "first_meeting": str(m["GAME_DATE"].iloc[0]), "last_meeting": str(m["GAME_DATE"].iloc[-1]),
            "recent": [{"game_id": r.GAME_ID, "date": r.GAME_DATE, "home": r.HF, "away": r.AF, "home_pts": int(r.HOME_PTS),
                        "away_pts": int(r.AWAY_PTS)} for r in last.itertuples()]}


def top_rivalries(games: pd.DataFrame, min_games: int = 100, limit: int = 20) -> list[dict]:
    """Çok oynayan VE dengeli çiftler: skor = ln(maç) × denge (1 = tam eşit) + 0.5 × playoff serisi sayısı."""
    g = _fr_games(games)
    g["P"] = ["|".join(sorted(x)) for x in zip(g["HF"], g["AF"])]
    out = []
    for pair, m in g.groupby("P"):
        if len(m) < min_games:
            continue
        a, b = pair.split("|")
        wa = int((m["WF"] == a).sum())
        balance = 1 - abs(wa / len(m) - 0.5) * 2
        series = m[m["SEASON_TYPE"] == "Playoffs"]["SEASON"].nunique()
        out.append({"a": a, "b": b, "games": int(len(m)), "wins": {a: wa, b: int(len(m)) - wa}, "playoff_series": int(series),
                    "score": round(math.log(len(m)) * balance + 0.5 * series, 3)})
    return sorted(out, key=lambda r: -r["score"])[:limit]


# ── Holiday games ────────────────────────────────────────────────────────────

HOLIDAYS = ("christmas", "thanksgiving", "mlk", "new_year", "opening_night")


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> str:
    """Ayın n'inci haftanın günü (0=Pzt) → 'YYYY-MM-DD'."""
    import datetime as dt
    d = dt.date(year, month, 1)
    d += dt.timedelta(days=(weekday - d.weekday()) % 7 + 7 * (n - 1))
    return d.isoformat()


def holiday_dates(year: int) -> dict[str, str]:
    """Takvim bayramları (opening_night maça bağlı, burada yok). Thanksgiving: Kasım 4. Perşembe; MLK: Ocak 3. Pazartesi."""
    return {"christmas": f"{year}-12-25", "thanksgiving": _nth_weekday(year, 11, 3, 4),
            "mlk": _nth_weekday(year, 1, 0, 3), "new_year": f"{year}-01-01"}


def holiday_games(games: pd.DataFrame, holiday: str) -> pd.DataFrame:
    """Normal sezonda o bayram günü oynanan maçlar (franchise etiketli). opening_night: her sezonun ilk maç günü."""
    g = _fr_games(games)
    g = g[g["SEASON_TYPE"].fillna("Regular Season") == "Regular Season"]
    if g.empty:
        return g
    if holiday == "opening_night":
        first = g.groupby("SEASON")["GAME_DATE"].transform("min")
        return g[g["GAME_DATE"] == first]
    years = sorted({int(str(d)[:4]) for d in g["GAME_DATE"]})
    days = {holiday_dates(y)[holiday] for y in years}
    return g[g["GAME_DATE"].isin(days)]


def holiday_records(games: pd.DataFrame, holiday: str, min_games: int = 5) -> list[dict]:
    """Franchise başına bayram günü galibiyet-mağlubiyet (tüm zamanlar)."""
    h = holiday_games(games, holiday)
    if h.empty:
        return []
    rows = {}
    for r in h.itertuples():
        for f in (r.HF, r.AF):
            w = rows.setdefault(f, [0, 0])
            w[0 if r.WF == f else 1] += 1
    out = [{"franchise": f, "wins": w, "losses": l, "games": w + l, "win_pct": round(w / (w + l), 3)}
           for f, (w, l) in rows.items() if w + l >= min_games]
    return sorted(out, key=lambda x: (-x["win_pct"], -x["games"]))


# ── Time Machine: dönem-arası takım karşılaştırması (Elo tabanlı, dürüst belirsizlikle) ─────────

def win_prob(elo_a: float, elo_b: float) -> float:
    """A'nın tarafsız sahada B'yi yenme olasılığı (Elo)."""
    return 1.0 / (1.0 + 10 ** (-(elo_a - elo_b) / 400.0))


def series_win_prob(p: float, best_of: int = 7) -> float:
    """Tek maç olasılığı p ise best_of'luk seride kazanma olasılığı (bağımsız maç varsayımı)."""
    need = best_of // 2 + 1
    total = 0.0
    for losses in range(need):
        total += math.comb(need - 1 + losses, losses) * (p ** need) * ((1 - p) ** losses)
    return total
