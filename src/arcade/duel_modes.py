# -*- coding: utf-8 -*-
"""Big Games Kart Düellosu — günlük meydan okuma + Tarih modu (D3b), SAF mantık (HTTP/DB yok).

Günlük: gün anahtarı (Europe/Istanbul) + güncel sezon → herkese AYNI 40 kartlık havuz, AYNI rakip destesi (havuzun dışından, hard AI), AYNI maç tohumu.
Tohum gizli anahtardan türer: istemci günü bilse bile tohumu hesaplayamaz (maç sonu görünümde de gizlenir, ertesi gün açıklanır).
Tarih: şampiyonlar playoff maç kaydından türetilir (sezonun son maçını kazanan; seri doğrulaması ile), rakip = o takım-sezonun kart havuzundan en iyi 12.
Takım adı/maskot/logo YOK: ad yalnız "Şehir 'YY". Hiçbir kart değeri burada yazılmaz; seçim kartların kendi statülerinden (duel.card_value) türer.
"""

from __future__ import annotations

import hashlib
import hmac
from functools import lru_cache
from typing import Callable, Optional

from src.arcade import duel as dq
from src.arcade import match as M
from src.arcade.common import rng
from src.arcade.teams import team_identity

POOL_SIZE = 40
MIN_PER_GROUP = 4
LADDER_RUNGS = 10
DECK = M.DECK_SIZE

# ── Günlük ───────────────────────────────────────────────────────────────────────


def daily_seed(day: str, secret: str) -> str:
    """Günün maç tohumu: herkese aynı, istemci türetemez (HMAC). 16 hex."""
    return hmac.new(secret.encode(), f"duel-daily:{day}".encode(), hashlib.sha256).hexdigest()[:16]


def _rarity_targets(cards: list, n: int) -> dict:
    """Genel nadirlik payları → n kartlık hedef sayılar (en büyük kalan yöntemi)."""
    tot = len(cards)
    counts: dict = {}
    for c in cards:
        counts[c["rarity"]] = counts.get(c["rarity"], 0) + 1
    raw = {k: v * n / tot for k, v in counts.items()}
    out = {k: int(x) for k, x in raw.items()}
    for k in sorted(raw, key=lambda k: -(raw[k] - out[k]))[: n - sum(out.values())]:
        out[k] += 1
    return out


def daily_pool(cards: list, day: str, season: str) -> list:
    """40 kart: her sınıf grubundan ≥4, kalanı genel nadirlik payına yakın; tavan altında anlamlı 12'li kurulabilir. Deterministik."""
    base = sorted(cards, key=lambda c: c["id"])
    if len(base) < POOL_SIZE + DECK:
        raise dq.DuelError("Card pool too small for a daily challenge", 409, "duel.daily_pool_too_small")
    targets = _rarity_targets(base, POOL_SIZE)
    for attempt in range(60):
        r = rng("duel-daily-pool", season, day, attempt)
        chosen: list = []
        seen: set = set()

        def take(c):
            chosen.append(c); seen.add(c["player_id"])
        for g in dq.GROUPS:
            cand = [c for c in base if c["class_group"] == g and c["player_id"] not in seen]
            r.shuffle(cand)
            for c in cand[:MIN_PER_GROUP]:
                take(c)
        have: dict = {}
        for c in chosen:
            have[c["rarity"]] = have.get(c["rarity"], 0) + 1
        for rar, want in sorted(targets.items()):
            need = want - have.get(rar, 0)
            if need > 0:
                cand = [c for c in base if c["rarity"] == rar and c["player_id"] not in seen]
                r.shuffle(cand)
                for c in cand[:need]:
                    take(c)
        rest = [c for c in base if c["player_id"] not in seen]
        r.shuffle(rest)
        while len(chosen) < POOL_SIZE and rest:
            c = rest.pop()
            if c["player_id"] not in seen:
                take(c)
        chosen = chosen[:POOL_SIZE]
        try:
            dq.ai_deck(chosen, f"feas:{day}", "medium")        # tavan altında geçerli bir 12'li var mı
        except dq.DuelError:
            continue
        return sorted(chosen, key=lambda c: c["id"])
    raise dq.DuelError("Could not build a daily pool", 409, "duel.daily_pool_failed")


def daily_spec(cards: list, day: str, season: str, secret: str) -> dict:
    """Günün tam tanımı: havuz, rakip destesi (havuzun DIŞINDAN, hard), rakip kimliği, gizli tohum."""
    pool = daily_pool(cards, day, season)
    in_pool = {c["player_id"] for c in pool}
    outside = [c for c in cards if c["player_id"] not in in_pool]
    opp = dq.ai_deck(outside, f"duel-daily:{season}:{day}", "hard")
    return {"day": day, "season": season, "pool": pool, "opp_deck": opp, "opponent": team_identity(f"daily:{season}:{day}"),
            "seed": daily_seed(day, secret)}


def verify_replay(deck: list, ai: list, seed: str, moves: list, names, ai_cap: Optional[int] = M.SALARY_CAP) -> dict:
    """Hamle kaydından maçı BAŞTAN yeniden oynat → {score, winner}. Sunucudaki durumla karşılaştırmak için."""
    st = M.replay(deck, ai, seed, [tuple(m) for m in moves], names=tuple(names), validate=False)
    return {"score": list(st["score"]), "winner": st["winner"], "phase": st["phase"]}


def result_matches(rec_state: dict, deck: list, ai: list, ai_cap: Optional[int] = M.SALARY_CAP) -> bool:
    """Sunucu durumu (skor/kazanan) replay ile birebir mi? Değilse kayıt REDDEDİLİR."""
    if rec_state["phase"] != "done":
        return False
    try:
        rp = verify_replay(deck, ai, rec_state["seed"], rec_state["moves"], rec_state["names"], ai_cap)
    except Exception:
        return False
    return rp["phase"] == "done" and rp["score"] == list(rec_state["score"]) and rp["winner"] == rec_state["winner"]


# ── Tarih modu ───────────────────────────────────────────────────────────────────

# Kısaltma → şehir (kural verisi). Takım adı/maskot YOK.
CITY = {"ATL": "Atlanta", "BKN": "Brooklyn", "BRK": "Brooklyn", "BOS": "Boston", "CHA": "Charlotte", "CHH": "Charlotte", "CHI": "Chicago",
        "CLE": "Cleveland", "DAL": "Dallas", "DEN": "Denver", "DET": "Detroit", "GSW": "Golden State", "HOU": "Houston", "IND": "Indiana",
        "KCK": "Kansas City", "LAC": "Los Angeles", "LAL": "Los Angeles", "MEM": "Memphis", "MIA": "Miami", "MIL": "Milwaukee",
        "MIN": "Minnesota", "NJN": "New Jersey", "NOH": "New Orleans", "NOP": "New Orleans", "NOK": "New Orleans", "NYK": "New York",
        "OKC": "Oklahoma City", "ORL": "Orlando", "PHI": "Philadelphia", "PHO": "Phoenix", "PHX": "Phoenix", "POR": "Portland",
        "SAC": "Sacramento", "SAS": "San Antonio", "SEA": "Seattle", "TOR": "Toronto", "UTA": "Utah", "VAN": "Vancouver",
        "WAS": "Washington", "WSB": "Washington", "WSH": "Washington"}
# Aynı franchise'ın kısaltma aileleri (aynı sezon içinde eşleme için)
_FAMILY = [{"PHO", "PHX"}, {"WAS", "WSB", "WSH"}, {"NOH", "NOP", "NOK"}, {"BKN", "BRK", "NJN"}, {"CHA", "CHH"}, {"KCK", "SAC"}]


def same_team(a: str, b: str) -> bool:
    return a == b or any(a in f and b in f for f in _FAMILY)


def champion_label(season: str, abbr: str) -> str:
    """"Chicago '96": yalnız şehir + sezonun bitiş yılı (iki hane)."""
    return f"{CITY.get(abbr, abbr)} '{season[-2:]}"


def derive_champions(games) -> list:
    """playoff maç tablosu (GAME_DATE, GAME_ID, TEAM_ABBREVIATION, OPP_ABBREVIATION, WL, SEASON; kayıt çoğunlukla EV SAHİBİ satırıdır) → [{season, abbr}].
    Şampiyon = sezonun SON maçını kazanan takım (WL ev sahibi için; ev sahibi kaybettiyse kazanan rakiptir). Doğrulama: aynı iki takımın kayıtlı
    maçı ≥4 ve şampiyon bunların çoğunu kazanmış olmalı (eksik/bozuk veri sezonu atlanır)."""
    out = []
    for season, g in games.groupby("SEASON"):
        g = g.sort_values(["GAME_DATE", "GAME_ID"])
        row = g.iloc[-1]
        champ, opp = (row["TEAM_ABBREVIATION"], row["OPP_ABBREVIATION"]) if row["WL"] == "W" else (row["OPP_ABBREVIATION"], row["TEAM_ABBREVIATION"])
        pair = g[((g["TEAM_ABBREVIATION"] == champ) & (g["OPP_ABBREVIATION"] == opp)) | ((g["TEAM_ABBREVIATION"] == opp) & (g["OPP_ABBREVIATION"] == champ))]
        won = int((((pair["TEAM_ABBREVIATION"] == champ) & (pair["WL"] == "W")) | ((pair["TEAM_ABBREVIATION"] == opp) & (pair["WL"] == "L"))).sum())
        if len(pair) >= 4 and won * 2 > len(pair):
            out.append({"season": season, "abbr": champ})
    return sorted(out, key=lambda x: x["season"])


def champion_deck(season_cards: list, abbr: str, size: int = DECK) -> dict:
    """O takım-sezonun en iyi 12'si (maaş tavanı YOK, gerçek kadro). 12'den azsa sezonun en iyi serbest kartlarıyla tamamlanır; tamamlananlar `filled`."""
    mine = [c for c in season_cards if c.get("team") and same_team(c["team"], abbr)]
    mine = sorted(mine, key=lambda c: (-dq.card_value(c), c["id"]))
    seen: set = set()
    deck = []
    for c in mine:
        if c["player_id"] not in seen and len(deck) < size:
            deck.append(c); seen.add(c["player_id"])
    filled = []
    if len(deck) < size:
        for c in sorted(season_cards, key=lambda c: (-dq.card_value(c), c["id"])):
            if c["player_id"] not in seen and len(deck) < size:
                deck.append(c); seen.add(c["player_id"]); filled.append(c["id"])
    return {"deck": deck, "filled": filled}


def ladder_picks(champs: list, seed: str, n: int = LADDER_RUNGS) -> list:
    """Tohumlu (kullanıcıya kalıcı) n şampiyon seçimi; sıralama güçten sonra yapılır."""
    pool = sorted(champs, key=lambda x: x["season"])
    r = rng("duel-ladder", seed)
    idx = list(range(len(pool)))
    r.shuffle(idx)
    return [pool[i] for i in sorted(idx[: min(n, len(pool))])]


def build_ladder(champs: list, seed: str, cards_for: Callable[[str], list], n: int = LADDER_RUNGS) -> list:
    """10 basamak, destenin en iyi beşli gücüne göre ARTAN. Her basamak: rung, season, abbr, label, power, deck, filled."""
    rungs = []
    for ch in ladder_picks(champs, seed, n):
        cd = champion_deck(cards_for(ch["season"]), ch["abbr"])
        rungs.append({"season": ch["season"], "abbr": ch["abbr"], "label": champion_label(ch["season"], ch["abbr"]),
                      "power": round(dq.best_five_power(cd["deck"]), 1), "deck": cd["deck"], "filled": cd["filled"]})
    rungs.sort(key=lambda x: (x["power"], x["season"]))
    for i, r in enumerate(rungs):
        r["rung"] = i
    return rungs
