# -*- coding: utf-8 -*-
"""Daily Player — günün gizli oyuncusunu 8 tahminde bul (Wordle benzeri, sütun geri bildirimli).

Her oyuncu "peak sezonu" ile temsil edilir (en yüksek overall_score; GP>=40, MIN>=20, çok takımlı satır yok):
arketip / modifier / takım / pozisyon / peak overall o sezondan. Cevap havuzu = tanınır oyuncular: bir sezonda kendi
sezonunun üst %10 overall'ına girmiş VE 3+ uygun sezonu olan; o sezonda overall >= 0.62 (MIN_PEAK). Tahmin ise HER oyuncuyla yapılabilir.

Geri bildirim sütunları (state: green / yellow / gray / na; dir: cevap daha yüksek -> "up", düşük -> "down"):
  arch    yeşil: aynı birincil arketip; sarı: tahminin arketipi cevabın ilk-3 arketip skorunda
  mod     aynı mantık, modifier skorlarıyla (yalnız 2013+ peak sezonlarında var; yoksa "na")
  era     on yıl; yeşil aynı, sarı bitişik on yıl, ok yönü
  team    yeşil: cevabın peak takımı; sarı: cevabın kariyer takımlarından biri
  pos     yeşil aynı, sarı komşu (PG-SG-SF-PF-C)
  height  ok yönü; yeşil eşit, sarı ±1 inç (boy yalnız 2013+ sezon dosyalarında var; yoksa "na")
  peak    peak overall (0-100), ok yönü; yeşil eşit, sarı ±3 puan
"""

from __future__ import annotations

import unicodedata

import numpy as np
import pandas as pd

from src.arcade.common import rng

GAME = "daily-player"
MODES = ("daily", "practice")
MAX_GUESSES = 8
MIN_GP, MIN_MPG = 40, 20
MIN_SEASONS = 3
TOP_FRAC = 0.10            # sezon içi overall üst %10 -> "tanınır"
MIN_PEAK = 0.62            # ... ve peak overall bu tabanın üstünde (zayıf sezonların "üst %10"u tanınır sayılmaz)
MULTI_TEAM = {"2TM", "3TM", "4TM", "5TM", "TOT"}
CORE = ["Engine", "Ecosystem", "Hub", "Connector", "Creator", "Anchor", "Spacer", "Finisher", "Force", "Initiator",
        "Stopper", "Rim Runner"]
MODIFIERS = ["Heliocentric", "Pressure", "Shotmaker", "Three-Level", "Scoring", "Speed", "All-Around", "Gravity",
             "Stretch", "Slashing", "Pick-and-Roll", "3-and-D", "Playmaking"]
POS_ORDER = ["PG", "SG", "SF", "PF", "C"]
COLUMNS = ("arch", "mod", "era", "team", "pos", "height", "peak")


def fold(s: str) -> str:
    """Aksan + büyük/küçük harf + noktalama temizliği (arama ve eşleştirme)."""
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    return "".join(ch for ch in s.lower() if ch.isalnum() or ch == " ").strip()


def _decade(season: str) -> int:
    y = int(str(season)[:4])
    return y // 10 * 10


def _pos5(df: pd.DataFrame) -> pd.Series:
    from score_compat import assign_pos5
    return assign_pos5(df)


def _num(v):
    return None if v is None or pd.isna(v) else round(float(v), 1)


def _height_lookup(heights: pd.DataFrame | None) -> dict[str, list[tuple[int, int, float]]]:
    """B-Ref oyuncu dizini (bkz. src/fetch_bref_heights.py) → {fold(ad): [(ilk_yıl, son_yıl, boy_inç)]}. Aynı ad birden çok oyuncuya
    ait olabilir; sezon yılı aralığa düşen tek aday seçilir."""
    out: dict[str, list[tuple[int, int, float]]] = {}
    if heights is None or heights.empty:
        return out
    for n, a, b, h in zip(heights["fold"], heights["from_year"], heights["to_year"], heights["height_in"]):
        if pd.notna(h):
            out.setdefault(n, []).append((int(a), int(b), float(h)))
    return out


def _lookup_height(table: dict, name: str, season: str) -> float | None:
    cands = table.get(fold(name))
    if not cands:
        return None
    end_year = int(str(season)[:4]) + 1                     # "1996-97" → B-Ref sezon yılı 1997
    hit = {h for a, b, h in cands if a <= end_year <= b}
    return next(iter(hit)) if len(hit) == 1 else None      # belirsizse (aynı adlı iki oyuncu) boy uydurma


def build_records(frames: list[pd.DataFrame], heights: pd.DataFrame | None = None) -> dict[str, dict]:
    """frames: SEASON sütunlu tablolar; AYNI (oyuncu, sezon) için ÖNCEKİ çerçeve kazanır (zengin sezon dosyaları önce).
    heights: tarihsel (2013 öncesi) oyuncuların boyu için B-Ref dizini; sezon dosyasındaki boy her zaman önceliklidir."""
    parts = []
    for f in frames:
        keep = [c for c in ["PLAYER_NAME", "SEASON", "TEAM_ABBREVIATION", "POSITION", "GP", "MIN", "AST", "REB", "PTS", "overall_score",
                            "primary_arch", "PLAYER_HEIGHT_INCHES"] + [f"score_{a}" for a in CORE + MODIFIERS] if c in f.columns]
        parts.append(f[keep])
    d = pd.concat(parts, ignore_index=True).drop_duplicates(["PLAYER_NAME", "SEASON"], keep="first")
    d = d[d["overall_score"].notna() & d["primary_arch"].notna()]
    d["POS5"] = _pos5(d)
    height = {}
    if "PLAYER_HEIGHT_INCHES" in d:
        h = d.dropna(subset=["PLAYER_HEIGHT_INCHES"]).sort_values("SEASON")
        height = {n: float(v) for n, v in zip(h["PLAYER_NAME"], h["PLAYER_HEIGHT_INCHES"])}
    hl_table = _height_lookup(heights)
    ok = d[(d["GP"] >= MIN_GP) & (d["MIN"] >= MIN_MPG) & ~d["TEAM_ABBREVIATION"].isin(MULTI_TEAM)].copy()
    ok["_top"] = ok["overall_score"] >= ok.groupby("SEASON")["overall_score"].transform(lambda s: s.quantile(1 - TOP_FRAC))
    out: dict[str, dict] = {}
    for name, g in ok.groupby("PLAYER_NAME"):
        peak = g.sort_values(["overall_score", "SEASON"], ascending=[False, True]).iloc[0]
        arch_scores = {a: float(peak.get(f"score_{a}", np.nan)) for a in CORE}
        arch_scores = {a: v for a, v in arch_scores.items() if not np.isnan(v)}
        top3 = [a for a, _ in sorted(arch_scores.items(), key=lambda kv: (-kv[1], kv[0]))[:3]] or [peak["primary_arch"]]
        mods = {m: float(peak.get(f"score_{m}", np.nan)) for m in MODIFIERS}
        mods = {m: v for m, v in mods.items() if not np.isnan(v)}
        mtop = [m for m, _ in sorted(mods.items(), key=lambda kv: (-kv[1], kv[0]))[:3]] if mods else None
        out[name] = {
            "name": name, "season": peak["SEASON"], "team": peak["TEAM_ABBREVIATION"],
            "teams": sorted(set(g["TEAM_ABBREVIATION"])), "pos": peak["POS5"] if peak["POS5"] in POS_ORDER else None,
            "arch": peak["primary_arch"], "arch_top3": top3, "mod": mtop[0] if mtop else None, "mod_top3": mtop,
            "decade": _decade(peak["SEASON"]), "peak": int(round(float(peak["overall_score"]) * 100)),
            "height": height.get(name) if name in height else _lookup_height(hl_table, name, peak["SEASON"]), "seasons": int(len(g)),
            "gp": int(peak["GP"]), "pts": _num(peak.get("PTS")), "reb": _num(peak.get("REB")), "ast": _num(peak.get("AST")),
            "overall": round(float(peak["overall_score"]), 3),
            "recognizable": bool(len(g) >= MIN_SEASONS and (g["_top"] & (g["overall_score"] >= MIN_PEAK)).any()),
        }
    return out


def answer_pool(records: dict[str, dict]) -> list[str]:
    return sorted(n for n, r in records.items() if r["recognizable"])


def pick_answer(records: dict[str, dict], key: str) -> str:
    pool = answer_pool(records)
    if not pool:
        raise ValueError("No recognizable players available")
    return rng(GAME, "answer", key).choice(pool)


def search(records: dict[str, dict], q: str, limit: int = 8) -> list[dict]:
    """Aksansız, büyük/küçük harfsiz ad arama: önce önek, sonra herhangi bir kelime başı, sonra içerme.
    Tek harfte yalnız önek/kelime başı (içerme çok gürültülü): "l" → Lebron, "Kevin Love"."""
    f = fold(q)
    if not f:
        return []
    scored = []
    for n, r in records.items():
        fn = fold(n)
        if fn.startswith(f):
            rank = 0
        elif any(w.startswith(f) for w in fn.split()):
            rank = 1
        elif len(f) >= 2 and f in fn:
            rank = 2
        else:
            continue
        scored.append((rank, -r["seasons"], n))
    scored.sort()
    return [{"name": n} for _, _, n in scored[:limit]]


def resolve_name(records: dict[str, dict], name: str) -> str | None:
    """Tam eşleşme ya da aksansız eşleşme (tek sonuç)."""
    if name in records:
        return name
    f = fold(name)
    hits = [n for n in records if fold(n) == f]
    return hits[0] if len(hits) == 1 else None


def _cell(value, state, dir_=None):
    return {"value": value, "state": state, "dir": dir_}


def _arrow(g, a):
    return "up" if a > g else "down" if a < g else None


def feedback(g: dict, a: dict) -> dict:
    """g = tahmin kaydı, a = cevap kaydı."""
    cells = {}
    cells["arch"] = _cell(g["arch"], "green" if g["arch"] == a["arch"] else "yellow" if g["arch"] in a["arch_top3"] else "gray")
    if g["mod"] is None or a["mod"] is None:
        cells["mod"] = _cell(g["mod"] or "—", "na")
    else:
        cells["mod"] = _cell(g["mod"], "green" if g["mod"] == a["mod"] else "yellow" if g["mod"] in a["mod_top3"] else "gray")
    dd = a["decade"] - g["decade"]
    cells["era"] = _cell(f"{g['decade']}s", "green" if dd == 0 else "yellow" if abs(dd) == 10 else "gray", _arrow(g["decade"], a["decade"]))
    cells["team"] = _cell(g["team"], "green" if g["team"] == a["team"] else "yellow" if g["team"] in a["teams"] else "gray")
    if g["pos"] is None or a["pos"] is None:
        cells["pos"] = _cell(g["pos"] or "—", "na")
    else:
        d = abs(POS_ORDER.index(g["pos"]) - POS_ORDER.index(a["pos"]))
        cells["pos"] = _cell(g["pos"], "green" if d == 0 else "yellow" if d == 1 else "gray")
    if g["height"] is None or a["height"] is None:
        cells["height"] = _cell(_fmt_h(g["height"]), "na")
    else:
        d = a["height"] - g["height"]
        cells["height"] = _cell(_fmt_h(g["height"]), "green" if d == 0 else "yellow" if abs(d) <= 1 else "gray", _arrow(g["height"], a["height"]))
    d = a["peak"] - g["peak"]
    cells["peak"] = _cell(g["peak"], "green" if d == 0 else "yellow" if abs(d) <= 3 else "gray", _arrow(g["peak"], a["peak"]))
    return cells


def _fmt_h(inches) -> str:
    if inches is None:
        return "—"
    i = int(round(inches))
    return f"{i // 12}'{i % 12}\""


def guess_card(g: dict) -> dict:
    return {"name": g["name"], "season": g["season"]}


def evaluate(records: dict[str, dict], answer: str, name: str) -> dict:
    g = records[name]
    return {"guess": guess_card(g), "correct": name == answer, "cells": feedback(g, records[answer])}


def reveal(rec: dict) -> dict:
    """Oyun bitince gösterilen cevap kartı."""
    return {"name": rec["name"], "season": rec["season"], "team": rec["team"], "arch": rec["arch"], "mod": rec["mod"],
            "pos": rec["pos"], "peak": rec["peak"], "height": _fmt_h(rec["height"]), "era": f"{rec['decade']}s",
            # PlayerCard şekli — yalnızca OYUN BİTİNCE (cevap kartı); oyun sürerken hiçbir yanıtta yok.
            "card": {k: v for k, v in {
                "PLAYER_NAME": rec["name"], "TEAM_ABBREVIATION": rec["team"], "POSITION": rec["pos"], "primary_arch": rec["arch"],
                "overall_score": rec.get("overall"), "PTS": rec.get("pts"), "REB": rec.get("reb"), "AST": rec.get("ast"),
                "GP": rec.get("gp"), "SEASON": rec["season"]}.items() if v is not None}}


_SQ = {"green": "🟩", "yellow": "🟨", "gray": "⬛", "na": "⬜"}


def share_text(rows: list[dict], solved: bool, site_path: str) -> str:
    """rows = her tahminin cells'i; ad YOK."""
    grid = "\n".join("".join(_SQ[r[c]["state"]] for c in COLUMNS) for r in rows)
    return f"Daily Player {len(rows) if solved else 'X'}/{MAX_GUESSES}\n{grid}\n{site_path}"
