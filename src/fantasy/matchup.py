# -*- coding: utf-8 -*-
"""Tek maç eşleşme simülatörü — "maçı 50.000 kez simüle ettik" (NBA Kupa finali vb.).

    python -m src.fantasy.matchup --home BOS --away SAS --sims 50000 --neutral --as-of 2026-12-08 \\
        --out "Oyuncu A,Oyuncu B" --questionable "X:0.5"

Dünya motoru (team_sim/world) sezon ölçeğinde ve RAKİPTEN BAĞIMSIZ; burada ona tek maçlık, rakibe bağlı bir katman eklenir.
Model (hepsi basit ve gerekçeli; sabitler `backtest()` ile geçmiş sezon maçlarından ölçülür, bkz. data/matchup_backtest.json):

 1. TAKIM SKORU. Beklenen puan  E_a = lig_ort + (hücum_a − lig) + (savunma_b_izin − lig), hız = iki takımın ortalaması
    (Basketball-Reference ORtg/DRtg/Pace, 100 top başına → maç başına puana çevrilir). Reytingler lige doğru küçültülür
    (w = G/(G+n0); n0 backtest'ten). Saha avantajı yalnız `--neutral` DEĞİLSE (final Las Vegas = nötr).
    Fark M ~ N(E_h−E_a, σ_m²), toplam S ~ N(E_h+E_a, σ_t²), korelasyon ρ — σ'lar geçmiş sezon artıklarından.
    Normal fark yalnızca ~%3 uzatma verir; gerçek NBA ≈ %6 → |M| < OT_BAND ise uzatma (bant bu oranı tutturacak şekilde ölçülü).
    Uzatmada her takım 5 dk'lık oranla (E/9.6) puan ekler; beraberlik bitene kadar tekrar.
 2. OYUNCULAR (src/fantasy projeksiyonu, per-dakika oranlar): kadro `--out` ile düşürülür, `--questionable "X:0.5"` her simülasyonda
    Bernoulli ile oynar/oynamaz. Eksik oyuncunun dakikası kadroya orantılı dağılır (240 dk sabit); eksik oyuncunun puan payı
    takımın beklenen puanını (1−REPL_EFF) × pay kadar düşürür (yedekler üretimin %75'ini geri alır) — savunma etkisi MODELLENMEZ.
    Dakika: log-normal gürültü + "çöp zaman": |fark| büyükse ilk beşin dakikası azalır. Puan: takım toplamı oyuncular arasında
    Gamma ağırlıklarıyla bölüşülür (takım arkadaşları arası negatif korelasyon, toplam tutarlı); REB/AST/STL/BLK/3PM negatif binom
    (varyans/ortalama oranları world.DISPERSION). AST ve 3PM maçın skor ortamıyla (T/E) ölçeklenir. Uzatma sayaçları 53/48 ile büyür.
 3. ÇIKTI: kazanma %, skor/fark/toplam dağılımı + baremler, uzatma, oyuncu başına medyan + P10–P90 + x.5 baremlerinde üst olasılığı,
    "dikkat edilecek oyuncular", 4 PNG, Türkçe özet. Oyuncu katmanı geçmiş maç logu olmadığından backtest EDİLEMEZ (yalnız takım katmanı edilir).
"""

from __future__ import annotations

import argparse
import io
import json
import re
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from src.fantasy.world import DISPERSION
from src.fantasy_assistant.matching import fold

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
DEFAULT_SEASON = "2026-27"
BREF_URL = "https://www.basketball-reference.com/leagues/NBA_{year}.html"

# Basketball-Reference takım adı → proje (NBA) kısaltması
TEAMS = {
    "ATL": "Atlanta Hawks", "BOS": "Boston Celtics", "BKN": "Brooklyn Nets", "CHA": "Charlotte Hornets", "CHI": "Chicago Bulls",
    "CLE": "Cleveland Cavaliers", "DAL": "Dallas Mavericks", "DEN": "Denver Nuggets", "DET": "Detroit Pistons", "GSW": "Golden State Warriors",
    "HOU": "Houston Rockets", "IND": "Indiana Pacers", "LAC": "Los Angeles Clippers", "LAL": "Los Angeles Lakers", "MEM": "Memphis Grizzlies",
    "MIA": "Miami Heat", "MIL": "Milwaukee Bucks", "MIN": "Minnesota Timberwolves", "NOP": "New Orleans Pelicans", "NYK": "New York Knicks",
    "OKC": "Oklahoma City Thunder", "ORL": "Orlando Magic", "PHI": "Philadelphia 76ers", "PHX": "Phoenix Suns", "POR": "Portland Trail Blazers",
    "SAC": "Sacramento Kings", "SAS": "San Antonio Spurs", "TOR": "Toronto Raptors", "UTA": "Utah Jazz", "WAS": "Washington Wizards"}
ABBR_BY_NAME = {v: k for k, v in TEAMS.items()}

# Modelin sabitleri (backtest ile ölçülen değerler varsayılan; matchup_backtest.json varsa onlardan okunur)
HFA_PTS = 2.4            # toplam saha avantajı (ev +1.2, deplasman −1.2)
N0 = 20                  # reytingleri lige küçültme (oyun sayısı eşdeğeri)
SIGMA_MARGIN, SIGMA_TOTAL, RHO = 12.6, 18.0, 0.0
OT_RATE = 0.06           # uzatma oranı (uzun dönem NBA ≈ %6)
REPL_EFF = 0.75          # eksik oyuncunun puanının yedeklerce geri alınan payı
SIGMA_MIN = 0.10         # dakika log gürültüsü
GARBAGE_AFTER, GARBAGE_SLOPE = 10.0, 0.010
MIN_CAP = 42.0
ROTATION, MIN_GAMMA = 10, 1.25
BENCH_BUCKET = 0.03      # modellenmeyen oyuncuların puan payı
DISP = {**DISPERSION, "FG3M": 1.25}
WATCH_STATS = ("PTS", "REB", "AST", "FG3M")
LINE_STEP = {"PTS": 2.0, "REB": 1.0, "AST": 1.0, "FG3M": 1.0, "PRA": 3.0}
TOTAL_LINES_OFFSETS = (-10, -5, 0, 5, 10)
MARGIN_LINES = (2.5, 3.5, 4.5, 5.5, 6.5, 7.5, 8.5, 9.5)


def params_from_backtest() -> dict:
    p = DATA / "matchup_backtest.json"
    out = {"n0": N0, "hfa": HFA_PTS, "sigma_margin": SIGMA_MARGIN, "sigma_total": SIGMA_TOTAL, "rho": RHO}
    if p.exists():
        try:
            fit = json.loads(p.read_text(encoding="utf-8")).get("fit", {})
            out.update({k: float(fit[k]) for k in out if k in fit})
        except (ValueError, OSError):
            pass
    return out


# ── Takım reytingleri (B-Ref, önbellekli) ───────────────────────────────────

def _ratings_path(season: str) -> Path:
    return DATA / f"{season}__team_ratings.json"


def parse_bref_ratings(html: str) -> dict:
    """B-Ref sezon sayfası → {"teams": {abbr: {...}}, "league": {...}}. Misc tablosu (ORtg/DRtg/Pace/MOV) + konferanslar."""
    html = html.replace("<!--", "").replace("-->", "")
    tabs = pd.read_html(io.StringIO(html))
    misc = None
    for t in tabs:
        cols = [c[1] if isinstance(c, tuple) else c for c in t.columns]
        if {"ORtg", "DRtg", "Pace", "MOV"} <= set(cols):
            misc = t.copy()
            misc.columns = cols
            break
    if misc is None:
        raise ValueError("ratings table not found")
    conf: dict[str, str] = {}
    for t in tabs[:4]:
        first = str(t.columns[0])
        if first.startswith(("Eastern", "Western")):
            for nm in t.iloc[:, 0].astype(str):
                a = ABBR_BY_NAME.get(re.sub(r"\s*\(\d+\)\s*$", "", nm).replace("*", "").strip())
                if a:
                    conf[a] = "East" if first.startswith("Eastern") else "West"
    teams = {}
    for _, r in misc.iterrows():
        a = ABBR_BY_NAME.get(str(r["Team"]).replace("*", "").strip())
        if not a:
            continue
        g = float(r["W"]) + float(r["L"])
        teams[a] = {"games": g, "ortg": float(r["ORtg"]), "drtg": float(r["DRtg"]), "pace": float(r["Pace"]), "mov": float(r["MOV"]),
                    "w": float(r["W"]), "l": float(r["L"]), "conf": conf.get(a)}
    if len(teams) < 30:
        raise ValueError(f"only {len(teams)} teams parsed")
    lg = {k: float(np.mean([v[k] for v in teams.values()])) for k in ("ortg", "drtg", "pace")}
    return {"teams": teams, "league": lg}


def load_ratings(season: str = DEFAULT_SEASON, refresh: bool = False, as_of: str | None = None) -> dict:
    """Önbellek: data/{season}__team_ratings.json (as_of, kaynak). refresh=True ya da dosya yoksa B-Ref'ten tek istek çeker."""
    path = _ratings_path(season)
    if path.exists() and not refresh:
        return json.loads(path.read_text(encoding="utf-8"))
    import requests
    year = int(season[:4]) + 1
    r = requests.get(BREF_URL.format(year=year), headers={"User-Agent": "Mozilla/5.0"}, timeout=25)
    r.raise_for_status()
    out = parse_bref_ratings(r.text)
    out.update({"season": season, "as_of": as_of or date.today().isoformat(), "source": "basketball-reference.com", "fetched_at": time.strftime("%Y-%m-%d %H:%M:%S")})
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def expected_points(ratings: dict, home: str, away: str, neutral: bool, n0: float = N0, hfa: float = HFA_PTS) -> dict:
    """Takımların beklenen puanı (E_h, E_a), hız ve kullanılan reytingler."""
    lg, T = ratings["league"], ratings["teams"]
    lg_o = (lg["ortg"] + lg["drtg"]) / 2

    def shrink(t):
        w = T[t]["games"] / (T[t]["games"] + n0)
        return lg_o + w * (T[t]["ortg"] - lg_o), lg_o + w * (T[t]["drtg"] - lg_o)

    (oh, dh), (oa, da) = shrink(home), shrink(away)
    pace = (T[home]["pace"] + T[away]["pace"]) / 2
    e_h = (lg_o + (oh - lg_o) + (da - lg_o)) * pace / 100
    e_a = (lg_o + (oa - lg_o) + (dh - lg_o)) * pace / 100
    if not neutral:
        e_h, e_a = e_h + hfa / 2, e_a - hfa / 2
    return {"E_home": e_h, "E_away": e_a, "pace": pace, "league_ortg": lg_o,
            "home": {"ortg": oh, "drtg": dh, "games": T[home]["games"]}, "away": {"ortg": oa, "drtg": da, "games": T[away]["games"]}}


# ── Takım / oyuncu çözümleme ────────────────────────────────────────────────

def resolve_team(raw: str) -> str:
    s = str(raw).strip()
    if s.upper() in TEAMS:
        return s.upper()
    n = fold(s)
    hits = [a for a, nm in TEAMS.items() if n == fold(nm) or n in fold(nm).split() or n in fold(nm)]
    if len(hits) == 1:
        return hits[0]
    raise ValueError(f"Unknown team '{raw}'" + (f" (did you mean {', '.join(hits)}?)" if hits else ""))


@dataclass
class Roster:
    team: str
    names: list[str]
    mpg: np.ndarray                     # oynarken dakika
    rate: dict                          # stat → (P,) per-dakika oran
    pts_pg: np.ndarray                  # oynarken maç başına puan (puan payı için)
    out: np.ndarray                     # (P,) bool: kesin yok
    p_play: np.ndarray                  # (P,) oynama olasılığı


def build_roster(proj: pd.DataFrame, team: str, out: list[str], questionable: dict[str, float], top: int = 13) -> Roster:
    d = proj[(proj["TEAM"] == team) & (proj["PROJ_MPG"] >= 8)].sort_values("PROJ_MPG", ascending=False).head(top).reset_index(drop=True)
    if len(d) < 5:
        raise ValueError(f"No projection rows for {team}")
    folded = {fold(n): i for i, n in enumerate(d["PLAYER_NAME"])}

    def find(raw):
        k = fold(raw)
        if k in folded:
            return folded[k]
        # tam ad bulunamazsa: ad parçası (alt dize) ya da TEK kelimelik soyad — ve yalnız tekilse (başka takımın aynı soyadlısı karışmasın)
        hits = [i for f, i in folded.items() if k and (k in f or (" " not in k and f.split()[-1:] == [k]))]
        if len(hits) == 1:
            return hits[0]
        raise ValueError(f"Player '{raw}' not found on {team} (use the full name; top {top} by minutes: {', '.join(d['PLAYER_NAME'])})")

    p_play, is_out = np.ones(len(d)), np.zeros(len(d), bool)
    for n in out:
        if n.strip():
            is_out[find(n)] = True
            p_play[find(n)] = 0.0
    for n, p in questionable.items():
        i = find(n)
        if not is_out[i]:
            p_play[i] = float(min(1.0, max(0.0, p)))
    mpg = d["PROJ_MPG"].to_numpy(float)
    rate = {s: d[s].to_numpy(float) / mpg for s in ("PTS", "REB", "AST", "STL", "BLK", "FG3M")}
    return Roster(team, d["PLAYER_NAME"].tolist(), mpg, rate, d["PTS"].to_numpy(float), is_out, p_play)


def parse_questionable(s: str | None) -> dict[str, float]:
    out = {}
    for part in (s or "").split(","):
        if ":" in part:
            n, p = part.rsplit(":", 1)
            out[n.strip()] = float(p)
    return out


# ── Simülasyon ──────────────────────────────────────────────────────────────

def _nb(rng, mean: np.ndarray, disp: float) -> np.ndarray:
    """Negatif binom (gamma-Poisson), varyans/ortalama = disp."""
    mean = np.maximum(mean, 1e-9)
    k = mean / max(disp - 1.0, 1e-6)
    lam = rng.gamma(k, (disp - 1.0))
    return rng.poisson(lam).astype(np.float32)


def _team_players(rng, R: Roster, T: np.ndarray, E0: float, M_abs: np.ndarray, avail: np.ndarray, ot: np.ndarray) -> dict:
    """T: (N,) takımın final puanı; avail: (N,P) oynadı mı. Dönüş: stat → (N,P)."""
    N, P = avail.shape
    # Rotasyon: oynayan ilk ROTATION oyuncu (roster dakikaya göre sıralı); eksik varsa sıradaki girer. Ağırlık mpg^MIN_GAMMA
    # (projeksiyon dakikası "oynadığı maçlardaki ortalama" → tam kadroda toplam 240'ı aşar; sıkışma yıldızlara biraz daha fazla dakika bırakır).
    in_rot = (np.cumsum(avail, axis=1) <= ROTATION) & (avail > 0)
    mins = in_rot * (R.mpg[None, :] ** MIN_GAMMA) * np.exp(rng.normal(0, SIGMA_MIN, (N, P)))
    starters = np.argsort(-R.mpg)[:5]
    g = np.clip(1.0 - GARBAGE_SLOPE * np.maximum(0.0, M_abs - GARBAGE_AFTER), 0.7, 1.0)
    mins[:, starters] *= g[:, None]
    total = (240.0 + 25.0 * ot)[:, None]
    for _ in range(3):                                       # toplam sabit; üst sınırı aşanı kırp ve yeniden dağıt
        mins = mins * total / np.maximum(mins.sum(1, keepdims=True), 1e-9)
        mins = np.minimum(mins, MIN_CAP)
    mins = mins * total / np.maximum(mins.sum(1, keepdims=True), 1e-9)
    env = (T / max(E0, 1.0))[:, None]
    lam_pts = R.rate["PTS"][None, :] * mins
    k = np.maximum(2.5, 0.25 * R.mpg)[None, :]
    w = rng.gamma(k, 1.0, (N, P)) * (lam_pts / k)
    other = rng.gamma(6.0, 1.0, (N, 1)) / 6.0 * (BENCH_BUCKET * lam_pts.sum(1, keepdims=True))
    share = w / np.maximum(w.sum(1, keepdims=True) + other, 1e-9)
    pts = np.rint(share * T[:, None]).astype(np.float32)
    out = {"MIN": mins.astype(np.float32)}
    out["REB"] = _nb(rng, R.rate["REB"][None, :] * mins, DISP["REB"])
    out["AST"] = _nb(rng, R.rate["AST"][None, :] * mins * env, DISP["AST"])
    out["STL"] = _nb(rng, R.rate["STL"][None, :] * mins, DISP["STL"])
    out["BLK"] = _nb(rng, R.rate["BLK"][None, :] * mins, DISP["BLK"])
    out["FG3M"] = _nb(rng, R.rate["FG3M"][None, :] * mins * env, DISP["FG3M"])
    played = mins > 0
    out["PTS"] = np.maximum(pts, 3.0 * out["FG3M"]) * played
    for s in ("REB", "AST", "FG3M", "STL", "BLK"):
        out[s] = out[s] * played
    out["PRA"] = out["PTS"] + out["REB"] + out["AST"]
    return out


def simulate(ratings: dict, home: Roster, away: Roster, sims: int, neutral: bool, seed: int = 0, par: dict | None = None) -> dict:
    par = par or params_from_backtest()
    rng = np.random.default_rng(seed)
    ex = expected_points(ratings, home.team, away.team, neutral, par["n0"], par["hfa"])
    N = int(sims)
    av_h = (rng.random((N, len(home.names))) < home.p_play[None, :]).astype(np.float32)
    av_a = (rng.random((N, len(away.names))) < away.p_play[None, :]).astype(np.float32)

    def adj(R, av):          # eksik oyuncuların net puan kaybı (yedekler REPL_EFF kadarını geri alır)
        frac = ((1 - av) * R.pts_pg[None, :]).sum(1) / max(R.pts_pg.sum(), 1.0)
        return 1.0 - (1.0 - REPL_EFF) * frac

    Eh, Ea = ex["E_home"] * adj(home, av_h), ex["E_away"] * adj(away, av_a)
    sm, st, rho = par["sigma_margin"], par["sigma_total"], par["rho"]
    z1, z2 = rng.standard_normal(N), rng.standard_normal(N)
    M = (Eh - Ea) + sm * z1
    S = (Eh + Ea) + st * (rho * z1 + np.sqrt(1 - rho ** 2) * z2)
    ot_band = _ot_band(sm)
    ot = np.abs(M) < ot_band
    mi = np.where(M >= 0, np.maximum(np.rint(M), 1), np.minimum(np.rint(M), -1))        # regülasyon farkı ≠ 0
    si = np.rint(S)
    si = si + ((si + mi) % 2)
    Th, Ta = (si + mi) / 2, (si - mi) / 2
    Th = np.where(ot, np.floor(S / 2), Th)
    Ta = np.where(ot, np.floor(S / 2), Ta)
    tie = ot.copy()
    for _ in range(6):                                       # uzatma: beraberlik bitene kadar
        if not tie.any():
            break
        n = int(tie.sum())
        Th[tie] += np.rint(np.maximum(rng.normal(Eh[tie] / 9.6, 4.5), 0))
        Ta[tie] += np.rint(np.maximum(rng.normal(Ea[tie] / 9.6, 4.5), 0))
        tie = tie & (Th == Ta)
        del n
    still = Th == Ta
    Th = np.where(still, Th + 1, Th)                         # (pratikte ~0) beraberlik kalırsa ev kazanır
    home_win = Th > Ta
    otf = ot.astype(np.float32)
    ph = _team_players(rng, home, Th.astype(np.float32), ex["E_home"], np.abs(Th - Ta), av_h, otf)
    pa = _team_players(rng, away, Ta.astype(np.float32), ex["E_away"], np.abs(Th - Ta), av_a, otf)
    return {"expected": ex, "params": par, "home_win": home_win, "home_pts": Th, "away_pts": Ta, "ot": ot,
            "players": {home.team: (home, ph), away.team: (away, pa)}}


def _ot_band(sigma_margin: float) -> float:
    """|M| < b → uzatma; P = 2b·φ(0)/σ ≈ OT_RATE  ⇒  b = OT_RATE·σ·√(2π)/2 (OT_RATE=%6, σ=12.6 → 0.95)."""
    return OT_RATE * sigma_margin * np.sqrt(2 * np.pi) / 2


# ── Özet ────────────────────────────────────────────────────────────────────

def _q(x, qs=(10, 50, 90)):
    return [float(v) for v in np.percentile(x, qs)]


def summarize(sim: dict, home: str, away: str, neutral: bool) -> dict:
    hw, hp, ap, ot = sim["home_win"], sim["home_pts"], sim["away_pts"], sim["ot"]
    margin, total = hp - ap, hp + ap
    N = len(hw)
    med_t = float(np.median(total))
    base = np.floor(med_t) + 0.5
    total_lines = {f"{base + o:.1f}": round(float((total > base + o).mean()), 4) for o in TOTAL_LINES_OFFSETS}
    spreads = {}
    for ln in MARGIN_LINES:
        spreads[f"{home} -{ln}"] = round(float((margin > ln).mean()), 4)     # ev tarafı −ln'i kapatır
        spreads[f"{away} -{ln}"] = round(float((-margin > ln).mean()), 4)
    out = {"home": home, "away": away, "neutral": neutral, "sims": N,
           "win_prob": {home: round(float(hw.mean()), 4), away: round(1 - float(hw.mean()), 4)},
           "ot_prob": round(float(ot.mean()), 4),
           "score": {home: dict(zip(("p10", "median", "p90"), _q(hp))), away: dict(zip(("p10", "median", "p90"), _q(ap)))},
           "margin_home": dict(zip(("p10", "median", "p90"), _q(margin))), "total": dict(zip(("p10", "median", "p90"), _q(total))),
           "total_over": total_lines, "cover_prob": spreads, "expected_points": {home: round(sim["expected"]["E_home"], 2), away: round(sim["expected"]["E_away"], 2)},
           "players": {}, "watch": []}
    win_ind = {home: hw.astype(float), away: (~hw).astype(float)}
    rows = []
    for team, (R, st) in sim["players"].items():
        for i, name in enumerate(R.names):
            played = st["MIN"][:, i] > 0
            rec = {"team": team, "p_play": round(float(R.p_play[i]), 2), "out": bool(R.out[i]), "minutes_median": round(float(np.median(st["MIN"][:, i])), 1)}
            if R.out[i]:
                out["players"][name] = rec
                continue
            if not (st["MIN"][:, i] > 0).mean() > 0.05:          # rotasyonda yok (yalnız birileri yokken girer)
                rec["reserve"] = True
                out["players"][name] = rec
                continue
            for s in ("PTS", "REB", "AST", "FG3M", "PRA"):
                x = st[s][:, i]
                xs = x[played] if played.any() else x
                p10, p50, p90 = _q(xs)
                step = LINE_STEP[s]
                b = np.floor(p50) + 0.5
                lines = sorted({round(b + k * step, 1) for k in (-2, -1, 0, 1, 2) if b + k * step > 0})
                rec[s] = {"median": p50, "p10": p10, "p90": p90, "mean": round(float(xs.mean()), 2),
                          "over": {f"{ln:.1f}": round(float((x > ln).mean()), 4) for ln in lines}}
            x = st["PRA"][:, i]
            w = win_ind[team]
            c = float(np.corrcoef(x, w)[0, 1]) if x.std() > 0 and w.std() > 0 else 0.0
            rec["impact"] = {"pra_sd": round(float(x.std()), 2), "corr_win": round(c, 3),
                             "pra_in_wins": round(float(x[w == 1].mean()), 1) if (w == 1).any() else None,
                             "pra_in_losses": round(float(x[w == 0].mean()), 1) if (w == 0).any() else None}
            out["players"][name] = rec
            rows.append((name, team, rec))
    # dikkat edilecek oyuncular: maçı kazandıran (kazanma ile korelasyon × sd) ve en oynak
    top_imp = sorted(rows, key=lambda r: -abs(r[2]["impact"]["corr_win"]) * r[2]["impact"]["pra_sd"])[:4]
    top_var = sorted(rows, key=lambda r: -r[2]["impact"]["pra_sd"])[:3]
    seen = set()
    for label, group in (("wins-the-game (PRA vs. win)", top_imp), ("most volatile PRA", top_var)):
        for n, t, r in group:
            if n in seen:
                continue
            seen.add(n)
            out["watch"].append({"player": n, "team": t, "why": label, "pra_median": r["PRA"]["median"], **r["impact"]})
    return out


# ── Rapor ───────────────────────────────────────────────────────────────────

def turkish_summary(res: dict, ratings: dict | None = None) -> str:
    h, a = res["home"], res["away"]
    wp = res["win_prob"]
    fav, dog = (h, a) if wp[h] >= wp[a] else (a, h)
    sc = res["score"]
    nt = "nötr sahada" if res["neutral"] else f"{h} evinde"
    lines = [f"{res['sims']:,} simülasyon, {nt}:".replace(",", "."),
             f"• Kazanma ihtimali: {h} %{wp[h] * 100:.1f} – {a} %{wp[a] * 100:.1f} ({fav} favori).",
             f"• Medyan skor: {h} {sc[h]['median']:.0f} – {sc[a]['median']:.0f} {a}; fark medyanı ({h} bakışıyla) {res['margin_home']['median']:+.0f}, "
             f"toplam medyanı {res['total']['median']:.0f} (P10–P90: {res['total']['p10']:.0f}–{res['total']['p90']:.0f}).",
             f"• Uzatma ihtimali: %{res['ot_prob'] * 100:.1f}."]
    to = res["total_over"]
    lines.append("• Toplam sayı barajları (ÜST ihtimali): " + ", ".join(f"{k}: %{v * 100:.0f}" for k, v in to.items()) + ".")
    close = [(k, v) for k, v in res["cover_prob"].items() if k.startswith(fav)]
    lines.append(f"• {fav} farkı: " + ", ".join(f"{k.split(' ', 1)[1]}: %{v * 100:.0f}" for k, v in close[:5]) + " ihtimalle aşıyor.")
    if res["watch"]:
        lines.append("• Dikkat edilecek oyuncular: " + "; ".join(
            f"{w['player']} ({w['team']}, medyan PRA {w['pra_median']:.0f}, {'kazanırken ' + str(w['pra_in_wins']) + ' vs kaybederken ' + str(w['pra_in_losses'])})" for w in res["watch"][:5]) + ".")
    outs = [n for n, r in res["players"].items() if r["out"]]
    if outs:
        lines.append("• Kadro dışı varsayılanlar: " + ", ".join(outs) + ".")
    q = [f"{n} (%{r['p_play'] * 100:.0f})" for n, r in res["players"].items() if not r["out"] and r["p_play"] < 1]
    if q:
        lines.append("• Şüpheliler (oynama ihtimali): " + ", ".join(q) + ".")
    lines.append("• Not: model takım reytingleri + oyuncu projeksiyonu; sakatlık/rotasyon haberi gelirse --out / --questionable ile güncellenir.")
    return "\n".join(lines)


def markdown_report(res: dict, ex: dict, meta: dict) -> str:
    h, a = res["home"], res["away"]
    L = [f"# {a} @ {h} — {res['sims']:,} maç simülasyonu".replace(",", "."), "",
         f"As-of: **{meta['as_of']}** · reytingler: {meta['source']} (as-of {meta['ratings_as_of']}) · {'nötr saha' if res['neutral'] else 'ev sahibi: ' + h} · tohum {meta['seed']}", "",
         "## Sonuç", "", f"| | {h} | {a} |", "|---|---|---|",
         f"| Kazanma % | **{res['win_prob'][h] * 100:.1f}** | **{res['win_prob'][a] * 100:.1f}** |",
         f"| Beklenen puan (model) | {res['expected_points'][h]} | {res['expected_points'][a]} |",
         f"| Skor medyan (P10–P90) | {res['score'][h]['median']:.0f} ({res['score'][h]['p10']:.0f}–{res['score'][h]['p90']:.0f}) | {res['score'][a]['median']:.0f} ({res['score'][a]['p10']:.0f}–{res['score'][a]['p90']:.0f}) |", "",
         f"Fark ({h} bakışıyla): medyan {res['margin_home']['median']:+.0f}, P10–P90 {res['margin_home']['p10']:+.0f} … {res['margin_home']['p90']:+.0f} · "
         f"Toplam: medyan {res['total']['median']:.0f}, P10–P90 {res['total']['p10']:.0f}–{res['total']['p90']:.0f} · Uzatma: **%{res['ot_prob'] * 100:.1f}**", "",
         "### Toplam sayı baremi (ÜST ihtimali)", "", "| Barem | Üst % |", "|---|---|"]
    L += [f"| {k} | {v * 100:.1f} |" for k, v in res["total_over"].items()]
    L += ["", "### Fark baremi (takım bu farkı AŞMA ihtimali)", "", "| Barem | % |", "|---|---|"]
    L += [f"| {k} | {v * 100:.1f} |" for k, v in res["cover_prob"].items()]
    L += ["", "## Dikkat edilecek oyuncular", "", "| Oyuncu | Takım | Neden | Medyan PRA | PRA sd | Kazanma korelasyonu | PRA kazanırken / kaybederken |", "|---|---|---|---|---|---|---|"]
    L += [f"| {w['player']} | {w['team']} | {w['why']} | {w['pra_median']:.0f} | {w['pra_sd']} | {w['corr_win']} | {w['pra_in_wins']} / {w['pra_in_losses']} |" for w in res["watch"]]
    for team in (h, a):
        L += ["", f"## Oyuncular — {team}", "", "| Oyuncu | Dk | PTS med (P10–P90) | REB | AST | 3PM | PRA | PTS üst % (barem) | PRA üst % (barem) |", "|---|---|---|---|---|---|---|---|---|"]
        for n, r in res["players"].items():
            if r["team"] != team:
                continue
            if r["out"]:
                L.append(f"| {n} | — | OUT | | | | | | |")
                continue
            if r.get("reserve"):
                continue
            f = lambda s: f"{r[s]['median']:.0f} ({r[s]['p10']:.0f}–{r[s]['p90']:.0f})"  # noqa: E731
            mid = lambda s: sorted(r[s]["over"].items())[2]  # noqa: E731
            L.append(f"| {n}{' (?)' if r['p_play'] < 1 else ''} | {r['minutes_median']:.0f} | {f('PTS')} | {f('REB')} | {f('AST')} | {f('FG3M')} | {f('PRA')} | "
                     f"{mid('PTS')[0]}: {mid('PTS')[1] * 100:.0f} | {mid('PRA')[0]}: {mid('PRA')[1] * 100:.0f} |")
    L += ["", "Tam barem merdivenleri (her istatistik için ±2 adım) `result.json` içinde.", "", "## Yöntem ve sınırlar", "",
          f"- Takım katmanı: ORtg/DRtg/Pace (küçültme n0={res['params']['n0']:.0f} oyun), σ_fark={res['params']['sigma_margin']:.1f}, σ_toplam={res['params']['sigma_total']:.1f}; backtest: `data/matchup_backtest.json`.",
          "- Oyuncu katmanı geçmiş maç loguna karşı test EDİLEMEDİ (veri yok); dakika/kullanım payları projeksiyondan, kısa sezon verisinin gürültüsü yüksek.",
          "- Sakatlık etkisi yalnız hücum payı üzerinden (yedekler üretimin %75'ini geri alır); savunma kaybı modellenmedi. Takas/yeni rotasyon haberleri elle girilmeli.",
          f"- Süre: {meta['seconds']:.1f} sn ({res['sims']:,} simülasyon).".replace(",", ".")]
    return "\n".join(L) + "\n"


def make_charts(sim: dict, res: dict, outdir: Path) -> list[str]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    h, a = res["home"], res["away"]
    BG, FG, C1, C2, MUT = "#0b0b0b", "#e5e5e5", "#FFB11B", "#4aa3ff", "#8a8a8a"
    plt.rcParams.update({"figure.facecolor": BG, "axes.facecolor": BG, "axes.edgecolor": MUT, "axes.labelcolor": FG, "text.color": FG,
                         "xtick.color": FG, "ytick.color": FG, "font.size": 13, "axes.spines.top": False, "axes.spines.right": False})
    paths = []
    margin = (sim["home_pts"] - sim["away_pts"])
    # 1) fark histogramı
    fig, ax = plt.subplots(figsize=(10, 5.6))
    bins = np.arange(-46, 48, 2)
    ax.hist(margin[margin > 0], bins=bins, color=C1, label=f"{h} kazanır %{res['win_prob'][h] * 100:.1f}")
    ax.hist(margin[margin < 0], bins=bins, color=C2, label=f"{a} kazanır %{res['win_prob'][a] * 100:.1f}")
    ax.axvline(0, color=FG, lw=1)
    ax.set_title(f"{a} @ {h} — final fark dağılımı ({res['sims']:,} sim.)".replace(",", "."), loc="left", fontsize=15)
    ax.set_xlabel(f"Fark ({h} − {a})"); ax.set_yticks([]); ax.legend(frameon=False)
    paths.append(_save(fig, outdir / "1_fark_dagilimi.png"))
    # 2) toplam
    total = sim["home_pts"] + sim["away_pts"]
    fig, ax = plt.subplots(figsize=(10, 5.6))
    ax.hist(total, bins=np.arange(150, 300, 2), color=C1)
    for k in res["total_over"]:
        ax.axvline(float(k), color=FG, lw=1, ls="--")
    ax.text(0.02, 0.96, "Üst ihtimali\n" + "\n".join(f"{k}  →  %{v * 100:.0f}" for k, v in res["total_over"].items()), transform=ax.transAxes,
            va="top", fontsize=12, bbox={"facecolor": BG, "edgecolor": MUT, "boxstyle": "round,pad=0.5"})
    ax.set_title("Toplam sayı dağılımı ve baremler", loc="left", fontsize=15); ax.set_yticks([]); ax.set_xlabel("Toplam sayı")
    paths.append(_save(fig, outdir / "2_toplam_sayi.png"))
    # 3) kazanma yüzdesi
    fig, ax = plt.subplots(figsize=(8, 4.2))
    vals = [res["win_prob"][h] * 100, res["win_prob"][a] * 100]
    ax.barh([h, a], vals, color=[C1, C2]); ax.invert_yaxis(); ax.set_xlim(0, 100)
    for i, v in enumerate(vals):
        ax.text(v + 1, i, f"%{v:.1f}", va="center", fontsize=16, weight="bold")
    ax.set_title(f"Kazanma ihtimali  ·  uzatma %{res['ot_prob'] * 100:.1f}", loc="left", fontsize=15)
    paths.append(_save(fig, outdir / "3_kazanma_yuzdesi.png"))
    # 4) oyuncu PRA
    rows = [(n, r) for n, r in res["players"].items() if not r["out"] and not r.get("reserve")]
    rows = sorted(rows, key=lambda t: -t[1]["PRA"]["median"])[:10][::-1]
    fig, ax = plt.subplots(figsize=(10, 6.2))
    for i, (n, r) in enumerate(rows):
        c = C1 if r["team"] == h else C2
        m = r["PRA"]
        ax.barh(i, m["median"], color=c, alpha=0.9)
        ax.errorbar(m["median"], i, xerr=[[m["median"] - m["p10"]], [m["p90"] - m["median"]]], color=FG, capsize=3, lw=1.2)
        ln, p = sorted(m["over"].items())[2]
        ax.text(m["p90"] + 0.8, i, f"{ln}+ %{p * 100:.0f}", va="center", fontsize=10)
    ax.set_yticks(range(len(rows))); ax.set_yticklabels([f"{n} ({r['team']})" for n, r in rows])
    ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=C1), plt.Rectangle((0, 0), 1, 1, color=C2)], labels=[h, a], frameon=False, loc="lower right")
    ax.set_title("Oyuncu PRA: medyan, P10–P90 ve üst ihtimali", loc="left", fontsize=15); ax.set_xlabel("PTS+REB+AST")
    paths.append(_save(fig, outdir / "4_oyuncu_pra.png"))
    return [p.name for p in map(Path, paths)]


def _save(fig, path: Path) -> str:
    import matplotlib.pyplot as plt
    fig.tight_layout()
    fig.savefig(path, dpi=140)
    plt.close(fig)
    return str(path)


# ── Backtest (takım katmanı) ────────────────────────────────────────────────

def _norm_cdf(x):
    from math import erf, sqrt
    return 0.5 * (1.0 + np.vectorize(erf)(np.asarray(x) / sqrt(2.0)))


def backtest(seasons: tuple[str, ...] | None = None, min_games: int = 15, write: bool = True) -> dict:
    """data/nba_hist_games.parquet (takım-maç): yalnız maçtan ÖNCEKİ sezon-içi sonuçlarla reyting (puan atılan/yenen, n0 ile küçültülmüş),
    ev sahibi için fark/toplam tahmini → Brier, log-loss, kalibrasyon, toplam sayı MAE. n0, σ ve HFA buradan ölçülür."""
    g = pd.read_parquet(DATA / "nba_hist_games.parquet")
    seasons = seasons or tuple(sorted(g["SEASON"].unique())[-10:])
    g = g[g["SEASON"].isin(seasons)].sort_values(["GAME_DATE", "GAME_ID"])
    home = g[g["IS_HOME"].astype(bool)].drop_duplicates("GAME_ID")
    rows = []
    for season in seasons:
        for_, against, n = {}, {}, {}
        tot_pts = tot_games = 0
        for _, r in home[home["SEASON"] == season].iterrows():
            h, a = r["TEAM_ABBREVIATION"], r["OPP_ABBREVIATION"]
            if n.get(h, 0) >= min_games and n.get(a, 0) >= min_games:
                lg = tot_pts / max(tot_games, 1)
                rows.append((season, for_[h] / n[h], against[h] / n[h], n[h], for_[a] / n[a], against[a] / n[a], n[a], lg, r["PTS"], r["OPP_PTS"]))
            for t, pf, pa in ((h, r["PTS"], r["OPP_PTS"]), (a, r["OPP_PTS"], r["PTS"])):
                for_[t] = for_.get(t, 0) + pf
                against[t] = against.get(t, 0) + pa
                n[t] = n.get(t, 0) + 1
            tot_pts += r["PTS"] + r["OPP_PTS"]
            tot_games += 2
    df = pd.DataFrame(rows, columns=["season", "of_h", "df_h", "n_h", "of_a", "df_a", "n_a", "lg", "pts_h", "pts_a"])
    df["margin"] = df["pts_h"] - df["pts_a"]
    df["total"] = df["pts_h"] + df["pts_a"]
    df["win"] = (df["margin"] > 0).astype(float)

    def pred(n0, hfa):
        wh, wa = df["n_h"] / (df["n_h"] + n0), df["n_a"] / (df["n_a"] + n0)
        lg = df["lg"]
        eh = lg + wh * (df["of_h"] - lg) + wa * (df["df_a"] - lg) + hfa / 2
        ea = lg + wa * (df["of_a"] - lg) + wh * (df["df_h"] - lg) - hfa / 2
        return eh, ea

    hfa = float(df["margin"].mean())
    best = None
    for n0 in (0, 5, 10, 15, 20, 30, 40, 60):
        eh, ea = pred(n0, hfa)
        mh = eh - ea
        sig = float((df["margin"] - mh).std())
        p = _norm_cdf(mh / sig)
        brier = float(((p - df["win"]) ** 2).mean())
        if best is None or brier < best[0]:
            best = (brier, n0, sig)
    brier, n0, sig = best
    eh, ea = pred(n0, hfa)
    mh, tot = eh - ea, eh + ea
    sig_t = float((df["total"] - tot).std())
    res_m, res_t = df["margin"] - mh, df["total"] - tot
    rho = float(np.corrcoef(res_m, res_t)[0, 1])
    p = _norm_cdf(mh / sig)
    ll = float(-(df["win"] * np.log(np.clip(p, 1e-6, 1)) + (1 - df["win"]) * np.log(np.clip(1 - p, 1e-6, 1))).mean())
    base_rate = float(df["win"].mean())
    bins = pd.cut(pd.Series(p), [0, .2, .35, .5, .65, .8, 1.0])
    cal = [{"bin": str(k), "n": int(len(v)), "pred": round(float(p[v.index].mean()), 3), "actual": round(float(df["win"].iloc[v.index].mean()), 3)}
           for k, v in bins.groupby(bins, observed=True)]
    out = {"seasons": list(seasons), "games": int(len(df)), "min_games_before": min_games,
           "fit": {"n0": n0, "hfa": round(hfa, 2), "sigma_margin": round(sig, 2), "sigma_total": round(sig_t, 2), "rho": round(rho, 3)},
           "win_prob": {"brier": round(brier, 4), "brier_coin_flip": 0.25, "brier_home_rate": round(float(((base_rate - df["win"]) ** 2).mean()), 4),
                        "logloss": round(ll, 4), "logloss_coin_flip": 0.6931, "calibration": cal, "home_win_rate": round(base_rate, 3)},
           "total": {"mae": round(float(res_t.abs().mean()), 2), "mae_league_avg_baseline": round(float((df["total"] - df["total"].mean()).abs().mean()), 2),
                     "mae_team_only_baseline_note": "baseline = sezon-içi tüm maçların ortalama toplamı"},
           "margin": {"mae": round(float(res_m.abs().mean()), 2), "mae_zero_baseline": round(float(df["margin"].abs().mean()), 2)},
           "note": "Yalnız takım katmanı (rating→fark/toplam→kazanma). Oyuncu katmanı için geçmiş maç logu yok → test edilmedi."}
    if write:
        (DATA / "matchup_backtest.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


# ── CLI ─────────────────────────────────────────────────────────────────────

def run(home: str, away: str, sims: int = 50000, neutral: bool = False, as_of: str | None = None, out: str = "", questionable: str = "",
        seed: int = 0, refresh: bool = False, outdir: Path | None = None, season: str = DEFAULT_SEASON, charts: bool = True,
        ratings: dict | None = None, proj: pd.DataFrame | None = None) -> dict:
    t0 = time.time()
    h, a = resolve_team(home), resolve_team(away)
    if h == a:
        raise ValueError("Home and away must be different teams")
    as_of = as_of or date.today().isoformat()
    ratings = ratings or load_ratings(season, refresh=refresh, as_of=as_of)
    proj = proj if proj is not None else pd.read_parquet(DATA / f"{season}__fantasy_projections.parquet")
    qa = parse_questionable(questionable)
    outs = [x.strip() for x in out.split(",") if x.strip()]

    def on_team(team, name):
        try:
            build_roster(proj, team, [name], {})
            return True
        except ValueError:
            return False

    def split(names, first, second):          # oyuncuyu hangi takımın kadrosunda bulursak ona uygula (bulunamazsa net hata)
        f, sec = [], []
        for n in names:
            if on_team(first, n):
                f.append(n)
            elif on_team(second, n):
                sec.append(n)
            else:
                raise ValueError(f"Player '{n}' not found on {first} or {second}")
        return f, sec

    out_h, out_a = split(outs, h, a)
    q_hn, q_an = split(list(qa), h, a)
    rh = build_roster(proj, h, out_h, {n: qa[n] for n in q_hn})
    ra = build_roster(proj, a, out_a, {n: qa[n] for n in q_an})
    sim = simulate(ratings, rh, ra, sims, neutral, seed)
    res = summarize(sim, h, a, neutral)
    secs = time.time() - t0
    meta = {"as_of": as_of, "ratings_as_of": ratings.get("as_of"), "source": ratings.get("source", "?"), "seed": seed, "seconds": secs}
    res["meta"] = meta
    res["params"] = sim["params"]
    res["ratings_used"] = {k: {kk: round(vv, 2) for kk, vv in v.items()} for k, v in {h: sim["expected"]["home"], a: sim["expected"]["away"]}.items()}
    res["summary_tr"] = turkish_summary(res)
    if outdir:
        outdir.mkdir(parents=True, exist_ok=True)
        (outdir / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        (outdir / "report.md").write_text(markdown_report(res, sim["expected"], meta), encoding="utf-8")
        (outdir / "ozet_tr.txt").write_text(res["summary_tr"] + "\n", encoding="utf-8")
        if charts:
            res["charts"] = make_charts(sim, res, outdir)
            (outdir / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Tek maç Monte Carlo simülatörü (takım reytingleri + oyuncu projeksiyonu).")
    ap.add_argument("--home"); ap.add_argument("--away")
    ap.add_argument("--sims", type=int, default=50000)
    ap.add_argument("--neutral", action="store_true", help="nötr saha (final) — saha avantajı yok")
    ap.add_argument("--as-of", default=None, help="tarih (YYYY-MM-DD); rapor etiketi ve reyting önbelleği için")
    ap.add_argument("--out", default="", help='kadro dışı oyuncular: "Oyuncu A,Oyuncu B"')
    ap.add_argument("--questionable", default="", help='şüpheliler ve oynama olasılığı: "X:0.5,Y:0.7"')
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--refresh-ratings", action="store_true", help="B-Ref'ten takım reytinglerini yeniden çek")
    ap.add_argument("--outdir", default=None, help="varsayılan: docs/matchup/<AWAY>@<HOME>_<as-of>")
    ap.add_argument("--no-charts", action="store_true")
    ap.add_argument("--backtest", action="store_true", help="takım katmanı backtest'ini koş ve data/matchup_backtest.json'a yaz")
    a = ap.parse_args(argv)
    if a.backtest:
        print(json.dumps(backtest(), ensure_ascii=False, indent=1))
        return 0
    if not (a.home and a.away):
        ap.error("--home and --away are required")
    as_of = a.as_of or date.today().isoformat()
    h, aw = resolve_team(a.home), resolve_team(a.away)
    outdir = Path(a.outdir) if a.outdir else ROOT / "docs" / "matchup" / f"{aw}@{h}_{as_of}"
    res = run(h, aw, a.sims, a.neutral, as_of, a.out, a.questionable, a.seed, a.refresh_ratings, outdir, charts=not a.no_charts)
    print(res["summary_tr"])
    print(f"\n[{res['sims']:,} sims in {res['meta']['seconds']:.1f}s] → {outdir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
