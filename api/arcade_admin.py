# -*- coding: utf-8 -*-
"""Admin › Arcade balance (İŞ-22): canlıdaki Big Games dengesini MEVCUT tablolardan okur (HESAP/REPLAY YOK).
Franchise: franchise_runs (biten koşular) · Card Duel: arcade_runs (game='duel') + duel_daily. 10 dk bellek önbelleği, yalnız admin.
Bantlar (kullanıcı kararı A): campaign ort. şampiyonluk 1–2, 0-şampiyonluk oranı ≤%45, joker max ≤%35 (5 sezon) / ≤%55 (10 sezon);
Düello sınıf yaslanması (destede o sınıftan daha çok kart taşıyanın kazanma oranı) 0.45–0.55. Bayrak: kırmızı = %95 güven aralığı bandın
tamamen dışında; sarı = nokta tahmini dışında ama aralık bandı kesiyor; gri = N<30 (yetersiz veri)."""
from __future__ import annotations

import json
import math
import time
from typing import Any

from fastapi import APIRouter, Depends

from .auth import require_admin
from .db import get_conn
from .errors import api_error

router = APIRouter(prefix="/api/admin", tags=["admin-arcade"])

MIN_N = 30
CACHE_SECONDS = 600
DAY_CHOICES = (7, 30)
TITLES_BAND = (1.0, 2.0)
ZERO_MAX = 0.45
JOKER_MAX = {"campaign": 0.55, "short": 0.35}        # 10 sezonluk campaign / 5 sezonluk (daily + eski kayıtlar)
LEAN_BAND = (0.45, 0.55)
GROUPS = ("carrier", "finisher", "defense", "system")
LEGACY_SEASONS = 5                                    # st["total"] yoksa (R1/R2 koşuları) 5 sezon
_CACHE: dict = {}


# ── istatistik yardımcıları ───────────────────────────────────────────────────
def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Oran için Wilson %95 güven aralığı."""
    if n <= 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def _flag(n: int, point: float, lo: float, hi: float, band: tuple[float, float]) -> str:
    """ok | warn (nokta bant dışı, aralık bandı kesiyor) | bad (aralığın tamamı bant dışı) | insufficient."""
    if n < MIN_N:
        return "insufficient"
    if hi < band[0] or lo > band[1]:
        return "bad"
    if point < band[0] or point > band[1]:
        return "warn"
    return "ok"


def _r(x: float, d: int = 3) -> float:
    return round(float(x), d)


# ── Franchise ──────────────────────────────────────────────────────────────────
def _franchise(conn, days: int) -> dict:
    rows = conn.execute(
        "SELECT json_extract(state_json,'$.mode') AS mode, json_extract(state_json,'$.total') AS total, "
        "json_extract(state_json,'$.history') AS history, json_extract(state_json,'$.moves') AS moves "
        "FROM franchise_runs WHERE finished=1 AND updated >= datetime('now', ?) ORDER BY updated DESC LIMIT 5000",
        (f"-{days} days",)).fetchall()
    camp: list = []                 # (şampiyonluk sayısı, joker kümesi)
    short: list = []
    other: dict = {}
    for r in rows:
        total = r["total"] if r["total"] is not None else LEGACY_SEASONS
        try:
            hist = json.loads(r["history"] or "[]")
            moves = json.loads(r["moves"] or "[]")
        except ValueError:
            continue
        picks = {m.get("id") for m in moves if isinstance(m, dict) and m.get("type") == "joker_pick" and not m.get("me") and m.get("id")}
        titles = sum(1 for h in hist if isinstance(h, dict) and h.get("title"))
        if r["mode"] == "campaign" and total >= 10:
            camp.append((titles, picks))
        elif total < 10:
            short.append((titles, picks))
        else:
            other[r["mode"] or "campaign"] = other.get(r["mode"] or "campaign", 0) + 1
    return {"campaign": _camp_block(camp), "jokers": {"campaign": _joker_block(camp, "campaign"), "short": _joker_block(short, "short")},
            "short_runs": len(short), "other_modes": other}


def _camp_block(runs: list) -> dict:
    n = len(runs)
    out: dict[str, Any] = {"n": n, "target": {"titles": list(TITLES_BAND), "zero_max": ZERO_MAX}}
    if not n:
        return {**out, "titles_mean": None, "zero_rate": None, "dist": {"0": 0, "1": 0, "2": 0, "3+": 0}, "flags": {"titles": "insufficient", "zero": "insufficient"}}
    t = [x[0] for x in runs]
    mean = sum(t) / n
    sd = math.sqrt(sum((x - mean) ** 2 for x in t) / (n - 1)) if n > 1 else 0.0
    half = 1.96 * sd / math.sqrt(n)
    zero = sum(1 for x in t if x == 0)
    zlo, zhi = wilson(zero, n)
    dist = {"0": zero, "1": sum(1 for x in t if x == 1), "2": sum(1 for x in t if x == 2), "3+": sum(1 for x in t if x >= 3)}
    return {**out, "titles_mean": _r(mean, 2), "titles_ci": [_r(mean - half, 2), _r(mean + half, 2)], "dist": dist,
            "zero_rate": _r(zero / n), "zero_ci": [_r(zlo), _r(zhi)],
            "flags": {"titles": _flag(n, mean, mean - half, mean + half, TITLES_BAND),
                      # 0 oranı yalnız ÜST sınırla yargılanır: alt uç hedefin üstündeyse kırmızı, nokta üstündeyse sarı
                      "zero": _flag(n, zero / n, zlo, zhi, (0.0, ZERO_MAX))}}


def _joker_block(runs: list, kind: str) -> dict:
    n = len(runs)
    cap = JOKER_MAX[kind]
    out: dict[str, Any] = {"n": n, "target_max": cap, "top": [], "max_rate": None, "flag": "insufficient"}
    if not n:
        return out
    cnt: dict = {}
    for _, picks in runs:
        for j in picks:
            cnt[j] = cnt.get(j, 0) + 1
    top = sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))[:10]
    out["top"] = [{"id": j, "picks": c, "rate": _r(c / n)} for j, c in top]
    if top:
        c = top[0][1]
        lo, hi = wilson(c, n)
        out["max_rate"] = _r(c / n)
        out["max_ci"] = [_r(lo), _r(hi)]
        out["flag"] = _flag(n, c / n, lo, hi, (0.0, cap))
    return out


# ── Card Duel ─────────────────────────────────────────────────────────────────
def _counts(deck: list) -> dict:
    c = {g: 0 for g in GROUPS}
    for x in deck or []:
        g = x.get("class_group") if isinstance(x, dict) else None
        if g in c:
            c[g] += 1
    return c


def _lean_rows(conn, days: int) -> list:
    """Deste anlık görüntüsü olan bitmiş maçlar: [(mode, insan_vs_ai, A_deste, B_deste, A_kazandı)] — A = insan/ilk taraf."""
    out: list = []
    seen: set = set()
    q = conn.execute("SELECT mode, detail_json FROM arcade_runs WHERE game='duel' AND created_at >= datetime('now', ?) ORDER BY id DESC LIMIT 20000",
                     (f"-{days} days",))
    for r in q.fetchall():
        try:
            d = json.loads(r["detail_json"] or "{}")
        except ValueError:
            continue
        mode = r["mode"] or ""
        if mode.startswith("single-"):
            if d.get("deck_cards") and d.get("ai_deck_cards") and d.get("winner") in (0, 1):
                out.append(("single", True, d["deck_cards"], d["ai_deck_cards"], d["winner"] == 0))
        elif mode == "room":                                         # iki oyuncunun satırı aynı maç: oda koduyla tek sayılır
            key = ("room", d.get("room"))
            if key in seen or not d.get("deck_cards") or d.get("winner") not in (0, 1) or d.get("side") not in (0, 1):
                continue
            seen.add(key)
            side = d["side"]
            out.append(("room", False, d["deck_cards"], d.get("opp_deck_cards") or [], d["winner"] == side))
        elif mode == "cup":
            for m in d.get("matches") or []:
                key = ("cup", d.get("room"), m.get("id"))
                if key in seen or not m.get("deck_cards") or m.get("winner") not in (0, 1) or m.get("side") not in (0, 1):
                    continue
                seen.add(key)
                out.append(("cup", False, m["deck_cards"], m.get("opp_deck_cards") or [], m["winner"] == m["side"]))
    return out


def _duel(conn, days: int) -> dict:
    win = f"-{days} days"
    modes: dict[str, dict] = {}

    def add(mode: str, n: int, wins: int | None) -> None:
        row: dict[str, Any] = {"n": n, "wins": wins}
        if wins is not None and n:
            lo, hi = wilson(wins, n)
            row.update({"win_rate": _r(wins / n), "win_ci": [_r(lo), _r(hi)]})
        else:
            row["win_rate"] = None
        row["flag"] = "insufficient" if n < MIN_N else "ok"
        modes[mode] = row

    # insan-vs-AI modlar: kazanma oranı anlamlı
    for key, like in (("single", "single-%"), ("history", "history")):
        rows = conn.execute("SELECT detail_json FROM arcade_runs WHERE game='duel' AND mode LIKE ? AND created_at >= datetime('now', ?)", (like, win)).fetchall()
        n = w = 0
        for r in rows:
            try:
                d = json.loads(r["detail_json"] or "{}")
            except ValueError:
                continue
            won = d.get("won") if key == "history" else (d.get("winner") == 0 if d.get("winner") in (0, 1) else None)
            if won is None:
                continue
            n += 1
            w += bool(won)
        add(key, n, w)
    # daily: misafirler dahil duel_daily (arcade_runs'ta yalnız girişliler var)
    n = w = 0
    for r in conn.execute("SELECT detail_json FROM duel_daily WHERE finished=1 AND created_at >= datetime('now', ?)", (win,)).fetchall():
        try:
            d = json.loads(r["detail_json"] or "{}")
        except ValueError:
            continue
        if d.get("winner") in (0, 1):
            n += 1
            w += d["winner"] == 0
    add("daily", n, w)
    # insan-insan modlar (oda = arkadaş + dereceli, ayrılamaz): kazanma oranı 50% olduğundan yalnız N
    lean = _lean_rows(conn, days)
    for key in ("room", "cup"):
        add(key, sum(1 for x in lean if x[0] == key), None)
    ai_total = sum(modes[k]["n"] for k in ("single", "history", "daily"))
    ai_wins = sum(modes[k]["wins"] or 0 for k in ("single", "history", "daily"))
    add("total_vs_ai", ai_total, ai_wins)

    classes: dict[str, dict] = {}
    for g in GROUPS:
        k = n_ = hk = hn = 0                                        # k/n_: daha çok taşıyan taraf kazandı; hk/hn: insanın daha çok taşıdığı insan-vs-AI maçlarında insan kazandı
        for mode, vs_ai, a, b, a_won in lean:
            d = _counts(a)[g] - _counts(b)[g]
            if not d:
                continue
            n_ += 1
            k += (a_won if d > 0 else not a_won)
            if vs_ai and d > 0:
                hn += 1
                hk += bool(a_won)
        lo, hi = wilson(k, n_)
        hlo, hhi = wilson(hk, hn)
        classes[g] = {"n": n_, "rate": _r(k / n_) if n_ else None, "ci": [_r(lo), _r(hi)] if n_ else None,
                      "flag": _flag(n_, k / n_ if n_ else 0.5, lo, hi, LEAN_BAND),
                      "human": {"n": hn, "rate": _r(hk / hn) if hn else None, "ci": [_r(hlo), _r(hhi)] if hn else None,
                                "flag": _flag(hn, hk / hn if hn else 0.5, hlo, hhi, LEAN_BAND)}}
    return {"modes": modes, "class_lean": classes, "lean_matches": len(lean), "lean_band": list(LEAN_BAND),
            "note": "Class lean is measured from DECK composition (the card-snapshot saved with each match), not the on-court lineup. "
                    "Only modes that save deck snapshots (vs-AI single, rooms, cups) are counted; friend and ranked rooms share one mode."}


def build(conn, days: int) -> dict:
    return {"days": days, "min_n": MIN_N, "franchise": _franchise(conn, days), "duel": _duel(conn, days)}


@router.get("/arcade-balance")
def arcade_balance(days: int = 7, _user=Depends(require_admin)):
    if days not in DAY_CHOICES:
        raise api_error(400, "arcade.invalid_request", f"days must be one of {', '.join(map(str, DAY_CHOICES))}")
    now = time.monotonic()
    hit = _CACHE.get(days)
    if hit and now - hit[0] < CACHE_SECONDS:
        return {**hit[1], "cached": True}
    with get_conn() as conn:
        out = build(conn, days)
    out["generated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    _CACHE[days] = (now, out)
    return {**out, "cached": False}
