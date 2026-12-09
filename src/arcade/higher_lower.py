# -*- coding: utf-8 -*-
"""Higher / Lower — iki oyuncu-sezon kartı, soruya göre hangisi yüksek?

Zincir: tur r'de sol kart = r-1'in sağ kartı (doğru bilince sağ kart sola kayar), sağ kart yeni. Tüm zincir
(oyun, anahtar, tur) üçlüsünden deterministik üretilir — sunucu durum tutmaz, her istekte zinciri baştan yürütür
(en çok ~30 tur × ~8 bin satırlık maske: milisaniyeler).

Soru rotasyonu (4 tür, tohumlu karıştırılmış bloklar): overall skor / "More of a <arketip>?" (score_<arketip>,
sol kartın arketipi) / maç başı sayı / BPM.

Zorluk: iki değer arasındaki PERSANTİL farkı turla daralır (hi: büyük → küçük); alt sınır (lo) eşitliği önler.
Ham değer farkı da ekranda görünen yuvarlamayı aşar (aynı sayı iki kartta görünmez).

Havuz: GP ≥ 40, MIN ≥ 20 (maç başı dakika), çok takımlı toplam satırları (2TM / 3TM / TOT) hariç, 1983-84+.
Havuzda yinelenen oyuncu kartı bir oyunda ikinci kez çıkmaz.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from src.arcade.common import rng

GAME = "higher-lower"
MIN_GP, MIN_MPG = 40, 20
MULTI_TEAM = {"2TM", "3TM", "4TM", "5TM", "TOT"}
CORE_ARCHETYPES = ["Engine", "Ecosystem", "Hub", "Connector", "Creator", "Anchor", "Spacer", "Finisher", "Force",
                   "Initiator", "Stopper", "Rim Runner"]
QTYPES = ("overall", "arch", "pts", "bpm")

DAILY_ROUNDS = 10
# Persantil farkı penceresi: (hi başı, hi sonu, kaç turda), lo sabit.
WINDOW = {"daily": (0.42, 0.07, 9), "endless": (0.45, 0.04, 30)}
LO_GAP = 0.02
# Ham fark tabanı (ekran birimiyle): overall / arch 0-100 tam sayı, pts / bpm 1 ondalık.
MIN_RAW_GAP = {"overall": 0.012, "arch": 0.012, "pts": 0.3, "bpm": 0.3}
UNIT = {"overall": "", "arch": "", "pts": "PPG", "bpm": "BPM"}


@dataclass
class Pool:
    df: pd.DataFrame
    pct: dict = field(default_factory=dict)       # metrik → persantil dizisi (NaN = değer yok)
    raw: dict = field(default_factory=dict)       # metrik → ham değer dizisi


def _metric_col(q: str, arch: str | None) -> str:
    return {"overall": "overall_score", "pts": "PTS", "bpm": "BPM"}.get(q) or f"score_{arch}"


def build_pool(frames: list[pd.DataFrame]) -> Pool:
    """frames: sütunları PLAYER_NAME, SEASON, TEAM_ABBREVIATION, GP, MIN, PTS, BPM, overall_score, primary_arch,
    score_<arketip> olan tablolar (tarihsel + güncel sezon). Aynı (oyuncu, sezon) tekrarı atılır."""
    need = ["PLAYER_NAME", "SEASON", "TEAM_ABBREVIATION", "GP", "MIN", "PTS", "BPM", "overall_score", "primary_arch"]
    keep = need + ["POSITION", "REB", "AST"] + [f"score_{a}" for a in CORE_ARCHETYPES]
    parts = [f[[c for c in keep if c in f.columns]] for f in frames if f is not None and len(f)]
    df = pd.concat(parts, ignore_index=True)
    df = df[(df["GP"] >= MIN_GP) & (df["MIN"] >= MIN_MPG) & ~df["TEAM_ABBREVIATION"].isin(MULTI_TEAM)]
    df = df[df["overall_score"].notna() & df["primary_arch"].isin(CORE_ARCHETYPES)]
    df = df.drop_duplicates(["PLAYER_NAME", "SEASON"]).sort_values(["SEASON", "PLAYER_NAME"]).reset_index(drop=True)
    pool = Pool(df=df)
    cols = {"overall": "overall_score", "pts": "PTS", "bpm": "BPM"} | {f"arch:{a}": f"score_{a}" for a in CORE_ARCHETYPES}
    for k, c in cols.items():
        if c in df.columns:
            s = df[c].astype(float)
            pool.raw[k] = s.to_numpy()
            pool.pct[k] = s.rank(pct=True, na_option="keep").to_numpy()
    return pool


def _key(q: str, arch: str | None) -> str:
    return f"arch:{arch}" if q == "arch" else q


def question_order(key: str, n: int) -> list[str]:
    """Her 4 turluk blokta dört tür birer kez (tohumlu sıra): soru çeşitliliği dengeli."""
    out: list[str] = []
    b = 0
    while len(out) < n:
        blk = list(QTYPES)
        rng(GAME, key, "order", b).shuffle(blk)
        if out and blk[0] == out[-1]:           # blok sınırında art arda aynı tür olmasın
            blk.append(blk.pop(0))
        out += blk
        b += 1
    return out[:n]


def window(mode: str, r: int) -> tuple[float, float]:
    hi0, hi1, n = WINDOW["daily" if mode == "daily" else "endless"]
    t = min(max(r, 0) / n, 1.0)
    return LO_GAP, hi0 + (hi1 - hi0) * t


# Soruyu cevaplatan alan kartta ASLA gönderilmez (sızıntı yok): overall -> overall_score, pts -> PTS.
_HIDE_FIELD = {"overall": "overall_score", "pts": "PTS"}


def card(pool: Pool, idx: int, q: str | None = None) -> dict:
    """İstemci kartı. `card` alanı PlayerCard'ın beklediği şekil (PLAYER_NAME, TEAM_ABBREVIATION, ...);
    sorulan metrik (q) buraya konmaz — kart o alanı boş gösterir."""
    r = pool.df.iloc[idx]
    pc = {"PLAYER_NAME": r["PLAYER_NAME"], "TEAM_ABBREVIATION": r["TEAM_ABBREVIATION"], "primary_arch": r["primary_arch"],
          "GP": int(r["GP"]), "SEASON": r["SEASON"]}
    for k in ("POSITION", "overall_score", "PTS", "REB", "AST"):
        if k == _HIDE_FIELD.get(q) or k not in r.index or pd.isna(r[k]):
            continue
        pc[k] = r[k] if k == "POSITION" else round(float(r[k]), 3)
    return {"name": r["PLAYER_NAME"], "season": r["SEASON"], "team": r["TEAM_ABBREVIATION"], "arch": r["primary_arch"], "card": pc}


def _display(q: str, v: float) -> str:
    if q in ("overall", "arch"):
        return str(int(round(v * 100)))
    return f"{v:.1f}"


def question_text(q: str, arch: str | None) -> str:
    if q == "overall":
        return "Higher overall score?"
    if q == "arch":
        return f"More of {'an' if arch[0] in 'AEIOU' else 'a'} {arch}?"
    return "More points per game?" if q == "pts" else "Higher BPM?"


def round_state(pool: Pool, mode: str, key: str, i: int) -> dict:
    """i. turun (0'dan) iki kartı ve sorusu: {left, right (indeksler), q, arch}. Zinciri baştan yürütür."""
    n = len(pool.df)
    order = question_order(key, i + 1)
    names: set[str] = set()
    left = int(rng(GAME, key, "start").randrange(n))
    for r in range(i + 1):
        names.add(pool.df.at[left, "PLAYER_NAME"])
        q = order[r]
        arch = pool.df.at[left, "primary_arch"] if q == "arch" else None
        if q == "bpm" and np.isnan(pool.raw["bpm"][left]):
            q = "pts"                                           # sol kartın BPM'i yoksa soru değişir
        m = _key(q, arch)
        right = _pick_right(pool, mode, key, r, left, m, q, names)
        if r == i:
            return {"left": left, "right": right, "q": q, "arch": arch, "metric": m}
        names.add(pool.df.at[right, "PLAYER_NAME"])
        left = right
    raise AssertionError("unreachable")


def _pick_right(pool: Pool, mode: str, key: str, r: int, left: int, m: str, q: str, names: set[str]) -> int:
    pct, raw = pool.pct[m], pool.raw[m]
    lo, hi = window(mode, r)
    p0, v0 = pct[left], raw[left]
    ok_name = ~pool.df["PLAYER_NAME"].isin(names).to_numpy()
    valid = ~np.isnan(pct) & ok_name
    gap_raw = MIN_RAW_GAP[q]
    for widen in (1.0, 1.5, 2.2, 4.0):                          # aday yoksa pencereyi genişlet (nadir)
        d = np.abs(pct - p0)
        mask = valid & (d >= lo) & (d <= hi * widen) & (np.abs(raw - v0) >= gap_raw)
        cand = np.flatnonzero(mask)
        if len(cand):
            return int(cand[rng(GAME, key, "pick", r, widen).randrange(len(cand))])
    cand = np.flatnonzero(valid & (np.abs(raw - v0) >= gap_raw))
    return int(cand[rng(GAME, key, "pick", r, "any").randrange(len(cand))])


def public_round(pool: Pool, mode: str, key: str, i: int) -> dict:
    """İstemciye giden tur: kartlar + soru, DEĞERLER YOK."""
    s = round_state(pool, mode, key, i)
    return {"i": i, "question": {"type": s["q"], "text": question_text(s["q"], s["arch"]), "arch": s["arch"], "unit": UNIT[s["q"]]},
            "left": card(pool, s["left"], s["q"]), "right": card(pool, s["right"], s["q"])}


def check_answer(pool: Pool, mode: str, key: str, i: int, pick: str) -> dict:
    s = round_state(pool, mode, key, i)
    lv, rv = float(pool.raw[s["metric"]][s["left"]]), float(pool.raw[s["metric"]][s["right"]])
    answer = "right" if rv > lv else "left"
    return {"correct": pick == answer, "answer": answer, "unit": UNIT[s["q"]],
            "left_value": _display(s["q"], lv), "right_value": _display(s["q"], rv)}


def score_run(pool: Pool, mode: str, key: str, picks: list[str]) -> dict:
    """Seçimlerden skoru sunucuda yeniden hesapla. Daily: ilk 10 seçim, skor = doğru sayısı. Endless: ilk
    yanlışta biter, skor = seri."""
    limit = DAILY_ROUNDS if mode == "daily" else len(picks)
    results: list[bool] = []
    for i, p in enumerate(picks[:limit]):
        ok = check_answer(pool, mode, key, i, p)["correct"]
        results.append(ok)
        if mode != "daily" and not ok:
            break
    return {"score": sum(results), "results": results, "total": DAILY_ROUNDS if mode == "daily" else None,
            "complete": (len(results) == DAILY_ROUNDS) if mode == "daily" else bool(results and not results[-1])}
