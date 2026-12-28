# -*- coding: utf-8 -*-
"""Franchise Roguelike R2 — JOKER kartlar, pazar, takas teklifi, karar anları (saf mantık; franchise.py çağırır). Motora dokunmaz.

Joker = oyuncu değil, koşu boyunca kalıcı sinerji (≤5 slot). Katalog ELLE bonus İÇERMEZ: etki büyüklüğü `b`, config.roles.AFFINITY_MATRIX'ten türer
  b = JOKER_K × (uyum − AFF_BASE), AFF_BASE = matrisin köşegen-dışı medyanı; sonra nadirlik çarpanı. Nadirlik, koşulun rastgele 8'li kadroda tutma
  olasılığından (Monte Carlo, tohumlu) gelir: nadir koşul = yüksek nadirlik. Etki starter KOPYALARINA uygulanır (orijinal kart bozulmaz).
Koşul kuralları (hangi arketip/rozet) veri olarak aşağıdadır — kart değeri/sabit bonus değil.
"""

from __future__ import annotations

import json
from itertools import combinations
from pathlib import Path
from typing import Optional

from config.roles import AFFINITY_MATRIX
from src.arcade.common import rng

MAX_JOKERS = 5
CALIB_FILE = Path(__file__).with_name("franchise_joker_calib.json")   # ÜRETİLMİŞ veri (scripts/bigg_franchise_balance.py --calibrate); elle düzenlenmez
CALIB_RANGE = (0.3, 1.0)  # kalibrasyon katsayısı c_j aralığı
CALIB_OVERRIDE: Optional[dict] = None   # betik tur içi geçici katsayılar (dosya yerine)
OFFER_N = 3
JOKER_K = 0.32            # uyum farkı → çarpan: matris farkı ~0.15 (en iyi çift) ≈ %5 starter çarpanı; denge ölçümüyle ayarlanır
B_FLOOR = 0.02            # modifier jokerlerinin taban etkisi (matris farkı ≤0 olsa da joker anlamlı kalsın)
AFF_PAIR_PCT = 40         # arketip ikilisi jokerleri: köşegen-dışı uyumun bu persantilinin ÜSTÜNDEKİ tüm çiftler (R3d: medyan yerine 40. persantil)
BADGE_MIN = 2             # rozet jokerleri: ≥2 starter o rozete sahip
TOP_PAIRS = None          # None: uyumu medyanın ÜSTÜNDE olan tüm köşegen-dışı ikililer (sayı sabit değil, matristen çıkar)
GAMMA = 1.0               # EV eşitleme üssü: b ∝ (p_ref/p)^γ — nadir koşul (düşük p) daha büyük etki; γ=0 → eşitleme yok, 1 → b·p ≈ sabit.
                          # γ taraması (EV botu, 40 koşu×5 sezon, scripts/bigg_franchise_balance.py --gamma): γ=.5 → şampiyonluk %18,0 / max seçilme %50; .75 → %18,5 / %50; 1.0 → %18,0 / %45;
                          # 1.25 → %19,0 / %45 (bant dışı). Seçim: γ=1.0 (bandı tutan en düşük max). ≤%30 hedefi TUTMADI — en çok seçilen joker EV'de hâlâ öne çıkıyor (uyum terimi).
B_MAX = 0.15              # etki tavanı: çok nadir koşulda (p_ref/p)^γ patlamasın (+%15 starter çarpanı üstü yok)
P_MIN = 0.01              # çok nadir koşullarda çarpanın patlamaması için olasılık tabanı
RARITY_ORDER = ("basic", "advanced", "legendary")
MC_ROSTERS = 400          # nadirlik Monte Carlo örnek sayısı
STARTERS = 5

# Modifier jokerleri: koşul kuralı (veri). archs = b'yi matristen türetmek için başvurulan arketipler (satır ortalaması).
MOD_RULES = (
    {"id": "five-out", "name": "Five-Out", "archs": ("Spacer",), "arch": ("Spacer",), "badges": ("Three-Level", "Stretch"), "min": 3,
     "text": "3+ starters are Spacers or Three-Level/Stretch shooters: offense up, defense slightly down"},
    {"id": "grit-grind", "name": "Grit & Grind", "archs": ("Stopper", "Connector"), "arch": ("Stopper", "Connector"), "badges": (), "min": 2,
     "text": "2+ Stopper/Connector starters: opponents score less in playoff series"},
    {"id": "heliocentric-bargain", "name": "Heliocentric Bargain", "archs": ("Engine", "Creator"), "arch": (), "badges": ("Heliocentric",), "min": 1,
     "text": "One Heliocentric starter with four different archetypes around him: he soars, the rest give a little"},
    {"id": "twin-towers", "name": "Twin Towers", "archs": ("Anchor", "Rim Runner"), "arch": ("Anchor", "Rim Runner"), "badges": (), "min": 2,
     "text": "Two bigs (Anchor / Rim Runner) start together: defense up, offense slightly down"},
)


def calib() -> dict:
    """Joker kalibrasyon katsayıları {id: c_j}; dosya yoksa/bozuksa boş (hepsi 1.0)."""
    if CALIB_OVERRIDE is not None:
        return CALIB_OVERRIDE
    try:
        return {k: min(CALIB_RANGE[1], max(CALIB_RANGE[0], float(v))) for k, v in json.loads(CALIB_FILE.read_text())["coef"].items()}
    except Exception:
        return {}


def _aff():
    return AFFINITY_MATRIX


def aff_base() -> float:
    """Matrisin köşegen-dışı medyanı."""
    m = _aff().values
    n = len(m)
    off = [m[i][j] for i in range(n) for j in range(n) if i != j]
    return float(sorted(off)[len(off) // 2])


def _row_mean(arch: str) -> float:
    m = _aff()
    return float((m.loc[arch].sum() - m.loc[arch, arch]) / (len(m) - 1))


# ── Koşullar ─────────────────────────────────────────────────────────────────────
def _has_badge(c: dict, names) -> bool:
    return any(b["name"] in names for b in c.get("badges", []))


def check(j: dict, starters: list) -> dict:
    """Koşul durumu: {"active": bool, "who": [card id, ...]} (etkilenen/şart sağlayan kartlar)."""
    k = j["kind"]
    if k == "pair":
        a, b = j["pair"]
        ca = [c for c in starters if c["primary_arch"] == a]
        cb = [c for c in starters if c["primary_arch"] == b]
        return {"active": bool(ca and cb), "who": [c["id"] for c in ca + cb]}
    if k == "badge":
        hit = [c for c in starters if _has_badge(c, (j["rule"]["badge"],))]
        return {"active": len(hit) >= j["rule"]["min"], "who": [c["id"] for c in hit]}
    r = j["rule"]
    if j["id"] == "heliocentric-bargain":
        hel = [c for c in starters if _has_badge(c, r["badges"])]
        if len(hel) == 1 and len({c["primary_arch"] for c in starters}) == STARTERS:
            return {"active": True, "who": [hel[0]["id"]]}
        return {"active": False, "who": []}
    if j["id"] == "twin-towers":
        a = [c for c in starters if c["primary_arch"] == "Anchor"]
        rr = [c for c in starters if c["primary_arch"] == "Rim Runner"]
        ok = len(a) >= 2 or (a and rr)
        return {"active": bool(ok), "who": [c["id"] for c in a + rr]}
    hit = [c for c in starters if c["primary_arch"] in r["arch"] or (r["badges"] and _has_badge(c, r["badges"]))]
    return {"active": len(hit) >= r["min"], "who": [c["id"] for c in hit]}


def _clip(x: float) -> int:
    return max(1, min(99, int(round(x))))


def apply(j: dict, starters: list) -> list:
    """Joker etkisi: starter KOPYALARI döner (orijinaller değişmez). Etkin değilse aynı kopyalar. Grit & Grind rakipte çalışır (opp_mod)."""
    out = [dict(c) for c in starters]
    st = check(j, starters)
    if not st["active"] or j["kind"] == "opp":
        return out
    b = j["b"]
    who = set(st["who"])
    for c in out:
        if j["kind"] in ("pair", "badge"):
            c["off"], c["dfn"] = _clip(c["off"] * (1 + b)), _clip(c["dfn"] * (1 + b))
        elif j["id"] == "five-out":
            c["off"], c["dfn"] = _clip(c["off"] * (1 + b)), _clip(c["dfn"] * (1 - b / 2))
        elif j["id"] == "twin-towers":
            c["off"], c["dfn"] = _clip(c["off"] * (1 - b / 3)), _clip(c["dfn"] * (1 + b))
        elif j["id"] == "heliocentric-bargain":
            m = 1 + 2 * b if c["id"] in who else 1 - b / 4
            c["off"], c["dfn"] = _clip(c["off"] * m), _clip(c["dfn"] * m)
    return out


def opp_mod(jokers: list, starters: list, opp: list) -> list:
    """Playoff serilerinde rakip kopyaları: Grit & Grind etkinse rakip off −b."""
    out = [dict(c) for c in opp]
    for j in jokers:
        if j["kind"] == "opp" and check(j, starters)["active"]:
            for c in out:
                c["off"] = _clip(c["off"] * (1 - j["b"]))
    return out


def apply_all(jokers: list, starters: list) -> list:
    """Tüm joker etkileri art arda starter kopyalarına."""
    cur = [dict(c) for c in starters]
    for j in jokers:
        cur = apply_with(j, cur)
    return cur


def apply_with(j: dict, cur: list) -> list:
    """Koşul ORİJİNAL (etkisiz) starter listesinden değil, o anki listeden denetlenir; arketip/rozet alanları kopyada korunur."""
    return apply(j, cur)


# ── Katalog ─────────────────────────────────────────────────────────────────────
def _rare_probability(j: dict, universe: list, seed: str) -> float:
    """Koşulun rastgele 8'li kadroda (en iyi 5 starter) tutma oranı."""
    r = rng(seed, "joker-mc", j["id"])
    hit = 0
    for _ in range(MC_ROSTERS):
        ros = r.sample(universe, 8)
        top = sorted(ros, key=lambda c: (-(0.55 * c["off"] + 0.45 * c["dfn"]), c["id"]))[:STARTERS]
        hit += check(j, top)["active"]
    return hit / MC_ROSTERS


def _badge_archs(universe: list) -> dict:
    """Rozet → o rozetin en sık eşlendiği 2 farklı primary_arch (kart verisinden; eşitlikte alfabetik). Ender rozetler (<5 kart) atlanır."""
    from collections import Counter
    cnt: dict = {}
    for c in universe:
        for b in c.get("badges", []):
            cnt.setdefault(b["name"], Counter())[c["primary_arch"]] += 1
    out = {}
    for name, ctr in sorted(cnt.items()):
        if sum(ctr.values()) < 5 or len(ctr) < 2:
            continue
        top = sorted(ctr.items(), key=lambda kv: (-kv[1], kv[0]))[:2]
        out[name] = (top[0][0], top[1][0])
    return out


def build_catalog(universe: list, seed: str = "joker-catalog") -> list:
    """Katalog (otomatik): arketip ikilisi jokerleri (matriste en yüksek TOP_PAIRS çift) + modifier jokerleri. Her jokerin b'si matristen, nadirliği
    koşulun tutma olasılığından (olasılık sırasına göre üçe bölünür: yüksek olasılık=basic … düşük=legendary)."""
    m = _aff()
    names = list(m.index)
    base = aff_base()
    jokers = []
    allp = sorted(float(m.loc[a, b]) for a, b in combinations(sorted(names), 2))
    cut = allp[int(len(allp) * AFF_PAIR_PCT / 100)]                  # köşegen-dışı uyumun 40. persantili
    pairs = sorted(((float(m.loc[a, b]), a, b) for a, b in combinations(sorted(names), 2) if m.loc[a, b] > cut), key=lambda x: (-x[0], x[1], x[2]))[:TOP_PAIRS]
    for aff, a, b in pairs:
        jokers.append({"id": f"pair-{a}-{b}".lower().replace(" ", "-"), "kind": "pair", "name": f"{a} + {b}", "pair": [a, b], "aff": round(aff, 3),
                       "b0": JOKER_K * (aff - base), "text": f"{a} and {b} both start: all starters' offense and defense up"})
    for badge, archs in _badge_archs(universe).items():              # her rozet için "≥2 starter bu rozete sahip" jokeri (veriden)
        a, b = archs
        aff = float(m.loc[a, b]) if a != b else float(m.loc[a, a])
        jokers.append({"id": "badge-" + badge.lower().replace(" ", "-").replace("&", "and"), "kind": "badge", "name": f"{badge} x{BADGE_MIN}", "aff": round(aff, 3),
                       "rule": {"badge": badge, "min": BADGE_MIN, "archs": [a, b]}, "b0": max(B_FLOOR, JOKER_K * (aff - base)),
                       "text": f"{BADGE_MIN}+ starters carry the {badge} badge: all starters' offense and defense up"})
    for r in MOD_RULES:
        aff = sum(_row_mean(x) for x in r["archs"]) / len(r["archs"])
        jokers.append({"id": r["id"], "kind": "opp" if r["id"] == "grit-grind" else "mod", "name": r["name"], "rule": r, "aff": round(aff, 3),
                       "b0": max(B_FLOOR, JOKER_K * (aff - base)), "text": r["text"]})
    for j in jokers:
        j["p"] = round(_rare_probability(j, universe, seed), 4)
    order = sorted(jokers, key=lambda j: (-j["p"], j["id"]))          # olası → nadir
    n = len(order)
    ps = sorted(max(P_MIN, j["p"]) for j in jokers)
    p_ref = ps[len(ps) // 2]                                           # katalog p medyanı
    for i, j in enumerate(order):
        j["rarity"] = RARITY_ORDER[min(2, i * 3 // n)]                 # yalnız gösterim (p tercili)
        j["c"] = calib().get(j["id"], 1.0)                                # otomatik kalibrasyon (çok seçilen jokerin bonusu yeniden türetilir)
        j["b"] = round(min(B_MAX, max(B_FLOOR, j["b0"]) * (p_ref / max(P_MIN, j["p"])) ** GAMMA) * j["c"], 4)
        del j["b0"]
    return sorted(jokers, key=lambda j: j["id"])


def public(j: dict, active: Optional[bool] = None, who=None) -> dict:
    out = {k: j[k] for k in ("id", "name", "kind", "rarity", "b", "text") if k in j}
    if active is not None:
        out["active"] = active
        out["who"] = who or []
    return out


def _archs(j: dict) -> set:
    """Jokerin dayandığı arketipler (teklifte çakışma denetimi): ikili → iki arketip; modifier → kural arketipleri + kimliği (aynı modifier tekrarlanmaz)."""
    if j["kind"] == "pair":
        return set(j["pair"])
    return {j["id"]} if j["kind"] == "badge" else set(j["rule"]["archs"]) | {j["id"]}


def offer(catalog: list, owned: list, seed: str, season: int) -> list:
    """Draft sonrası "3'ten 1": sahip olunmayanlardan tohumlu OFFER_N joker id'si. Çekim ağırlığı w ∝ c_j² (kalibrasyon: çok seçilen joker daha seyrek,
    az seçilen daha sık teklif edilir) ve teklif içinde aynı arketipi paylaşan joker tekrarlanmaz (imkânsızsa gevşer)."""
    left = [j for j in catalog if j["id"] not in owned]
    r = rng(seed, "joker-offer", season)
    out: list = []
    used: set = set()
    while left and len(out) < OFFER_N:
        cand = [j for j in left if not (_archs(j) & used)] or left
        pick = r.choices(cand, weights=[j.get("c", 1.0) ** 2 for j in cand])[0]
        out.append(pick["id"]); used |= _archs(pick)
        left = [j for j in left if j["id"] != pick["id"]]
    return out
