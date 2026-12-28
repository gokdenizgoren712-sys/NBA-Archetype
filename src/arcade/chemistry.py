# -*- coding: utf-8 -*-
"""Chemistry Puzzle — 10 oyuncu, en uyumlu beşliyi seç.

Puzzle (oyun, anahtar) çiftinden deterministik: tek sezonluk skor tablosundan 10 oyuncu. İçinde garanti "iyi bir beşli"
vardır (tohumlu örneklemeyle motor skorunun üst dilimindeki bir beşli), kalan 5 oyuncu çoğunlukla çekirdekle aynı
arketipte (yedekli/çakışan) seçilir — karışık uyumlu/uyumsuz havuz. Puan: src/score_compat.py `_lineup_role_score`
(= /api/lineup-compat formülü; `lineup_score`). Sunucu C(10,5)=252 kombinasyonun hepsini hesaplar; kullanıcının beşlisi
günün 252 beşlisi içinde min-max normalize edilir (en kötü = 0, en iyi = 100). En iyi beşli ve skorlar yalnızca cevap verilince açılır.

affinity: güncel NBA sezonunda api/main.py `_affinity_or_none()` matrisi geçirilir; tarihsel sezonlarda None (varsayılan
config/roles.py öncülü) — sezona özel ampirik veri global varsayılana bulaşmasın (CLAUDE.md).
"""

from __future__ import annotations

from itertools import combinations

import numpy as np
import pandas as pd

from src.arcade.common import rng

GAME = "chemistry"
MODES = ("daily", "practice")
POOL_SIZE = 10
TEAM = 5
MIN_GP, MIN_MPG = 35, 20
MULTI_TEAM = {"2TM", "3TM", "4TM", "5TM", "TOT"}
CANDIDATES = 60            # overall'a göre en iyi N aday içinden seçilir (tanınabilir oyuncular)
CORE_TRIALS = 300          # "iyi beşli" için denenen rastgele beşli sayısı
CORE_TOP_FRAC = 0.10       # örneklenen beşlilerin en iyi %10'u arasından biri çekirdek olur
CLASH_FRAC = 0.7           # distractor'ların çekirdekle aynı arketipten seçilme eğilimi

_SPLIT = None


def min_gp(gp: pd.Series) -> int:
    """Sezon içi GP eşiği: tam sezonda MIN_GP, sezon başında takımların oynadığı maçla ölçekli.
    Sabit 35 maç Aralık'ta güncel sezonun havuzunu boşaltıyordu (en çok ~22 maç; canlıda 500, 2026-12-08)."""
    top = float(gp.max()) if len(gp) else 0.0
    return int(max(1, min(MIN_GP, round(top * MIN_GP / 82))))


def eligible(table: pd.DataFrame) -> pd.DataFrame:
    """Tek sezon tablosundan aday havuzu: yeterli GP/MIN, çok takımlı toplam satırı yok, adı tekil, arketipi dolu."""
    d = table.copy()
    if "GP" in d:
        d = d[d["GP"] >= min_gp(d["GP"])]
    if "MIN" in d:
        d = d[d["MIN"] >= MIN_MPG]
    if "TEAM_ABBREVIATION" in d:
        d = d[~d["TEAM_ABBREVIATION"].isin(MULTI_TEAM)]
    d = d[d["primary_arch"].notna() & d["overall_score"].notna()]
    d = d.drop_duplicates("PLAYER_NAME", keep="first")
    return d.nlargest(CANDIDATES, "overall_score").sort_values(["overall_score", "PLAYER_NAME"], ascending=[False, True]).reset_index(drop=True)


def _rows(df: pd.DataFrame) -> list[dict]:
    return df.to_dict("records")


def combo_score(rows: list[dict], idx: tuple, affinity=None) -> float:
    from score_compat import _lineup_role_score
    return float(_lineup_role_score([rows[i] for i in idx], affinity)["lineup_score"])


MIN_ARCHS, MIN_POS = 4, 3          # bulmaca çeşitliliği: en az 4 arketip, en az 3 farklı pozisyon
TRIES = 40


def build_puzzle(table: pd.DataFrame, key: str, affinity=None) -> dict:
    """Deterministik puzzle: {'players': 10 satır (dict, tam skorlu — sunucuda kalır), 'core': beşli indeksleri (havuz içi)}.
    Çeşitlilik şartı: 10 oyuncuda ≥MIN_ARCHS arketip ve ≥MIN_POS pozisyon (canlı sezonda 8/10 Engine-SG gibi bulmacalar
    anlamsızdı). Tohumlu yeniden denemeler (ilk deneme eskisiyle aynı); hiçbiri sağlamazsa en çeşitli olan seçilir."""
    cand = eligible(table)
    if len(cand) < POOL_SIZE:
        raise ValueError("Not enough eligible players for a puzzle")
    rows = _rows(cand)
    best, best_div = None, (-1, -1)
    for attempt in range(TRIES):
        pz = _attempt(rows, key, affinity, attempt)
        div = (len({p["primary_arch"] for p in pz["players"]}), len({p.get("POSITION") or "?" for p in pz["players"]}))
        if div[0] >= MIN_ARCHS and div[1] >= MIN_POS:
            return pz
        if div > best_div:
            best, best_div = pz, div
    return best


def _attempt(rows: list[dict], key: str, affinity, attempt: int) -> dict:
    r = rng(GAME, "puzzle", key) if attempt == 0 else rng(GAME, "puzzle", key, attempt)
    n = len(rows)
    trials = {tuple(sorted(r.sample(range(n), TEAM))) for _ in range(CORE_TRIALS)}
    scored = sorted(((combo_score(rows, t, affinity), t) for t in trials), reverse=True)
    top = scored[:max(1, int(len(scored) * CORE_TOP_FRAC))]
    core = list(r.choice(top)[1])
    core_archs = {rows[i]["primary_arch"] for i in core}
    rest = [i for i in range(n) if i not in core]
    same = [i for i in rest if rows[i]["primary_arch"] in core_archs]
    other = [i for i in rest if i not in same]
    r.shuffle(same)
    r.shuffle(other)
    pick: list[int] = []
    while len(pick) < POOL_SIZE - TEAM and (same or other):
        src = same if (same and (r.random() < CLASH_FRAC or not other)) else other
        pick.append(src.pop())
    members = core + pick
    r.shuffle(members)
    return {"players": [rows[i] for i in members], "core": sorted(members.index(i) for i in core)}


def public_puzzle(puzzle: dict, season: str | None = None) -> list[dict]:
    """İstemciye giden oyuncular: kimlik + arketip rozeti, SKOR YOK. `season` verilirse karta SEASON konur (oyun kartında sezon etiketi)."""
    return [{"name": p["PLAYER_NAME"], "team": p.get("TEAM_ABBREVIATION", ""), "pos": p.get("POSITION") or "",
             "arch": p["primary_arch"],
             # PlayerCard şekli — skor/uyum bilgisi YOK (overall_score bile gönderilmez, ipucu olmasın).
             "card": {"PLAYER_NAME": p["PLAYER_NAME"], "TEAM_ABBREVIATION": p.get("TEAM_ABBREVIATION", ""),
                      "POSITION": p.get("POSITION") or "", "primary_arch": p["primary_arch"],
                      "GP": int(p["GP"]) if p.get("GP") is not None and not pd.isna(p.get("GP")) else None,
                      **({"SEASON": season} if season else {})}}
            for p in puzzle["players"]]


def all_combos(puzzle: dict, affinity=None) -> list[tuple[float, tuple]]:
    rows = puzzle["players"]
    out = [(combo_score(rows, c, affinity), c) for c in combinations(range(len(rows)), TEAM)]
    out.sort(key=lambda x: (-x[0], x[1]))
    return out


def pair_notes(rows: list[dict], idx: tuple, affinity=None, k: int = 2) -> dict:
    """Beşlinin arketip çiftleri: en uyumlu k ve en çakışan k çift (get_affinity, 0-1)."""
    from config.roles import get_affinity
    pairs = []
    for a, b in combinations(idx, 2):
        pa, pb = rows[a], rows[b]
        v = get_affinity(pa["primary_arch"], pb["primary_arch"], affinity)
        pairs.append({"a": pa["PLAYER_NAME"], "b": pb["PLAYER_NAME"], "archs": [pa["primary_arch"], pb["primary_arch"]], "fit": round(v, 2)})
    pairs.sort(key=lambda p: (-p["fit"], p["a"], p["b"]))
    return {"fits": pairs[:k], "clashes": list(reversed(pairs[-k:]))}


def judge(puzzle: dict, names: list[str], affinity=None, combos=None, season: str | None = None) -> dict:
    """Kullanıcının beşlisini değerlendir. Ad hataları ValueError."""
    rows = puzzle["players"]
    by = {p["PLAYER_NAME"]: i for i, p in enumerate(rows)}
    if len(names) != TEAM or len(set(names)) != TEAM:
        raise ValueError(f"Pick exactly {TEAM} different players")
    if any(n not in by for n in names):
        raise ValueError("Pick players from the puzzle's pool")
    mine = tuple(sorted(by[n] for n in names))
    combos = combos or all_combos(puzzle, affinity)
    best_score, best = combos[0]
    worst_score = combos[-1][0]
    my_score = next(s for s, c in combos if c == mine)
    # Min-max: günün 252 beşlisi içinde en kötü = 0, en iyi = 100 (ham skorlar dar aralıkta, "en iyinin %'si" ayırt etmiyordu).
    span = best_score - worst_score
    pct = 100.0 * (my_score - worst_score) / span if span > 1e-12 else 100.0
    raw_pct = 100.0 * my_score / best_score if best_score > 0 else 0.0
    rank = 1 + sum(1 for s, _ in combos if s > my_score + 1e-12)
    pack = lambda idx, s: {"players": [public_puzzle({"players": rows}, season)[i] for i in idx], "score": round(s, 3),
                           "archetypes": len({rows[i]["primary_arch"] for i in idx}), "notes": pair_notes(rows, idx, affinity)}
    return {"pct": round(pct, 1), "raw_pct": round(raw_pct, 1), "rank": rank, "of": len(combos), "mine": pack(mine, my_score), "best": pack(best, best_score),
            "is_best": mine == best, "archetypes": len({rows[i]["primary_arch"] for i in mine})}


def share_text(pct: float, archetypes: int, site_path: str) -> str:
    return f"Chemistry {pct:.0f}% 🧪 · {archetypes}/5 archetypes\n{site_path}"
