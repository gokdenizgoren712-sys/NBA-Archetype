# -*- coding: utf-8 -*-
"""Kart Düellosu — oda sürücülerinin ORTAK maç koşucusu (D2 özel oda, D3 dereceli/turnuva): tek bir maçı yürüten düz-dict "koşu" durumu.

Koşu = {"match": match.state, "ai": [bool, bool], "dl": [son_tarih|None, son_tarih|None], "key": …}. Tamamı JSON'a yazılabilir (oda dump/load).
Kurallar (D2 ile aynı): her bekleyen hamle için MOVE_SECONDS sayacı (lineup'ta taraf başına eşzamanlı, eşleşmede sırası olan taraf); süre dolunca orta AI o
tek hamleyi oynar; `ai[taraf]=True` olan taraf kalıcı AI'dır (bekleyen hamleleri anında oynanır). Maç motoruna (match.py) dokunmaz.
`public_view` izleyici görünümüdür: yalnız AÇILMIŞ kartlar, skor, log — gizli seçim/oynanmamış kart yok.
"""

from __future__ import annotations

from typing import Optional

from src.arcade import match as M
from src.arcade import match_ai as AI

MOVE_SECONDS = 30


def new_run(deck_a: list, deck_b: list, names: tuple, seed: Optional[str] = None) -> dict:
    st = M.new_match(deck_a, deck_b, seed or M.new_seed(), names=names)
    return {"match": st, "ai": [False, False], "dl": [None, None], "key": None}


def pending(st: dict) -> set:
    """Şu an hamle bekleyen taraflar."""
    if st["phase"] == "lineup":
        return {i for i in (0, 1) if st["pending"][i] is None}
    if st["phase"] == "matchup" and M._open(st, st["matchup"]["turn"])[0]:
        return {st["matchup"]["turn"]}
    return set()


def advance(run: dict, now: float, move_seconds: int = MOVE_SECONDS) -> bool:
    """AI tarafların hamlelerini oyna, süre sayaçlarını (yalnız YENİ bekleme başlayınca) kur. Maç bittiyse True."""
    st = run["match"]
    guard = 0
    while st["phase"] != "done" and guard < 400:
        moved = False
        for i in (0, 1):
            if run["ai"][i]:
                mv = AI.bot_move(st, i, "medium")
                if mv:
                    M.act(st, i, mv)
                    moved = True
                    if st["phase"] == "done":
                        break
        guard += 1
        if not moved:
            break
    if st["phase"] == "done":
        run["dl"] = [None, None]
        return True
    pend = pending(st)
    key = [st["quarter"], st["phase"], st["matchup"]["turn"] if st["matchup"] else None, sorted(pend), len(st["moves"])]
    if key != run["key"]:
        # lineup fazında iki taraf eşzamanlı bekler: önce gönderenin hamlesi diğerinin sayacını SIFIRLAMAZ; eşleşmede her yeni sıra taze süre alır
        same_lineup = run["key"] and run["key"][0] == key[0] and run["key"][1] == "lineup" and key[1] == "lineup"
        run["dl"] = [(run["dl"][i] if same_lineup and run["dl"][i] is not None else now + move_seconds) if (i in pend and not run["ai"][i]) else None for i in (0, 1)]
        run["key"] = key
    return False


def act(run: dict, side: int, mv: dict, now: float, move_seconds: int = MOVE_SECONDS) -> bool:
    """İnsan hamlesi (MatchError yukarı fırlar). Maç bittiyse True."""
    M.act(run["match"], side, {k: mv.get(k) for k in ("type", "lineup", "tactic", "defender", "attacker") if k in mv})
    return advance(run, now, move_seconds)


def tick_moves(run: dict, now: float, move_seconds: int = MOVE_SECONDS) -> tuple:
    """Süresi dolan bekleyen hamleleri orta AI ile oynat (oyuncu kontrolde kalır). (değişti, bitti)."""
    st = run["match"]
    changed = False
    for i in (0, 1):
        if run["dl"][i] is not None and now >= run["dl"][i] and not run["ai"][i] and st["phase"] != "done":
            mv = AI.bot_move(st, i, "medium")
            if mv:
                M.act(st, i, mv)
                changed = True
    return (changed, advance(run, now, move_seconds)) if changed else (False, st["phase"] == "done")


def set_ai(run: dict, side: int, now: float, move_seconds: int = MOVE_SECONDS) -> bool:
    """Tarafı kalıcı AI yap, bekleyen hamlelerini hemen oynat. Maç bittiyse True."""
    run["ai"][side] = True
    return advance(run, now, move_seconds)


def dump(run: dict, now: float) -> dict:
    return {**run, "dl": [None if t is None else t - now for t in run["dl"]]}


def load(data: dict, t0: float) -> dict:
    return {**data, "dl": [None if x is None else t0 + x for x in data["dl"]]}


def public_view(run: dict) -> dict:
    """İZLEYİCİ görünümü (herkese açık): iki tarafın yalnız AÇILMIŞ kartları + skor + log. Gizli beşli seçimi (pending), oynanmamış kartlar ve tohum
    (maç bitene dek) YOK. Kural match.view ile aynı: beşli yalnız açılmışsa (eşleşme/sonraki çeyrekler) görünür."""
    st = run["match"]
    opened = st["phase"] != "lineup" or bool(st["quarters"])
    sides = []
    for i in (0, 1):
        s = st["sides"][i]
        sides.append({"name": st["names"][i], "revealed": [s["deck"][cid] for cid in s["revealed"]], "lineup": list(s["lineup"]) if opened else [],
                      "tactic": s["tactic"] if opened else None, "benched": list(s["benched"]), "submitted": st["pending"][i] is not None,
                      "ai": run["ai"][i]})
    out = {"phase": st["phase"], "quarter": st["quarter"], "score": list(st["score"]), "names": list(st["names"]), "sides": sides,
           "quarters": st["quarters"], "log": st["log"][-60:], "winner": st["winner"]}
    if st["phase"] == "done":
        out["seed"] = st["seed"]
        out["mvp"] = M.match_mvp(st)
    return out
