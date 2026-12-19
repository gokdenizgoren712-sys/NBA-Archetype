# -*- coding: utf-8 -*-
"""Franchise R2 denge ölçümü: orta bot (joker: en yüksek b; pazar: değer/maaş açgözlü; takas: değeri artarsa kabul; kararlar: beklenen değer)
N koşu × 5 sezon → şampiyonluk/sezon oranı + her jokerin seçilme oranı. `--base` R1 benzeri (joker/pazar/takas/karar kapalı) bot ile karşılaştırma.
Kullanım: python scripts/bigg_franchise_balance.py --runs 50 [--base] [--procs 4]"""

import argparse
import json
import sys
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, ROOT.as_posix())

from src.arcade import franchise as F  # noqa: E402

_U = None
EV_BOT = True              # True (varsayılan): beklenen değer b·P(koşul); --max-b: en yüksek b


def _roster_order(U, st, ids):
    """Tavana sığan en iyi kadro: değer sırasında açgözlü, kalan beşli slotlar için en ucuz kartlara pay bırakarak."""
    cs = sorted((F._card(U, st, i) for i in ids), key=lambda c: (-F.value(c), c["id"]))
    cheap = sorted(c["salary"] for c in cs)
    out, spent = [], 0
    for c in cs:
        if len(out) == F.ROSTER:
            break
        need = max(0, F.STARTERS - len(out) - 1)
        if spent + c["salary"] + sum(cheap[:need]) <= F.FRANCHISE_CAP:
            out.append(c["id"]); spent += c["salary"]
    if len(out) < F.STARTERS:
        out = [c["id"] for c in sorted(cs, key=lambda c: c["salary"])[:F.STARTERS]]
    return out


def play(args, U=None):
    seed, smart = args
    U = U or F._universe()
    st = F.new_run(U, seed)
    picked = []
    for _ in range(600):
        ph = st["phase"]
        if ph == "finished":
            break
        if ph == "draft":
            F.act(U, st, {"type": "draft_pick", "id": max(st["draft"]["ids"], key=lambda i: F._card(U, st, i)["overall_pct"])})
        elif ph == "roster":
            if smart:
                if st["joker_offer"]:
                    cat = {j["id"]: j for j in F.catalog(U)}
                    ev = (lambda j: j["b"] * j["p"]) if EV_BOT else (lambda j: j["b"])
                    jid = max(st["joker_offer"], key=lambda i: ev(cat[i]))
                    drop = None
                    if len(st["jokers"]) >= F.FJ.MAX_JOKERS:
                        drop = min(st["jokers"], key=lambda i: ev(cat[i]))
                    F.act(U, st, {"type": "joker_pick", "id": jid, **({"drop": drop} if drop else {})})
                    picked.append(jid)
                mk = st["market"]
                if mk and not mk["bought"]:
                    ros = F._cards(U, st, st["teams"][0]["roster"])
                    best = None
                    for cid in mk["ids"]:
                        c = F._card(U, st, cid)
                        worst = min(ros, key=lambda x: F.value(x))
                        gain = F.value(c) - F.value(worst)
                        if gain > 0 and F._salary([x for x in ros if x is not worst] + [c]) <= F.FRANCHISE_CAP and (best is None or gain / c["salary"] > best[0]):
                            best = (gain / c["salary"], cid, worst["id"])
                    drop = [best[2]] if best else []
                    over = len(st["teams"][0]["roster"]) + 1 - F.ROSTER
                    if best and over >= 1:
                        extra = sorted([i for i in st["teams"][0]["roster"] if i != best[2]], key=lambda i: F.value(F._card(U, st, i)))[: over - 1]
                        try:
                            F.act(U, st, {"type": "market_buy", "id": best[1], "drop": [best[2]] + extra})
                        except F.FranchiseError:
                            pass
                if st["trade"]["tokens"]:
                    ros = F._cards(U, st, st["teams"][0]["roster"])
                    give = min(ros, key=lambda c: F.value(c) / max(1, c["salary"]))
                    try:
                        F.act(U, st, {"type": "trade_propose", "give": give["id"], "team": 1 + int(F.rng(seed, "tb", st["season"]).random() * (F.TEAMS - 1))})
                        o = st["trade"]["offer"]
                        if o and F.value(F._card(U, st, o["get"])) > F.value(F._card(U, st, o["give"])):
                            F.act(U, st, {"type": "trade_accept"})
                        elif o:
                            F.act(U, st, {"type": "trade_decline"})
                    except F.FranchiseError:
                        pass
            F.act(U, st, {"type": "set_roster", "order": _roster_order(U, st, st["teams"][0]["roster"])})
        elif ph == "regular":
            if st["pending"]:
                p = st["pending"]
                if not smart:
                    F.act(U, st, F.default_decision(st))
                elif p["kind"] == "injury":
                    F.act(U, st, {"type": "decision_choose", "choice": "rest"})       # beklenen değer: −%15 uzun süreli sakatlıkta dinlenmek güvenli
                elif p["kind"] == "chem":
                    F.act(U, st, {"type": "decision_choose", "choice": "ride"})
                else:
                    gv = F.value(F._card(U, st, p["get"])) > F.value(F._card(U, st, p["give"]))
                    F.act(U, st, {"type": "decision_choose", "choice": "accept" if gv else "decline"})
            else:
                F.act(U, st, {"type": "sim_block"})
        elif ph == "playoffs":
            F.act(U, st, {"type": "series_tactic", "tactic": "zone"})
        else:
            F.act(U, st, {"type": "next_season"})
    titles = sum(1 for h in st["history"] if h["title"])
    return {"titles": titles, "seasons": len(st["history"]), "jokers": st["jokers"], "picked": picked, "score": st["score"]}


def summarize(rows):
    seasons = sum(r["seasons"] for r in rows)
    titles = sum(r["titles"] for r in rows)
    from collections import Counter
    cnt = Counter(j for r in rows for j in set(r["picked"]))
    return {"runs": len(rows), "title_per_season": round(titles / max(1, seasons), 4), "titles": titles, "seasons": seasons,
            "joker_pick_rate": {k: round(v / len(rows), 3) for k, v in cnt.most_common()}, "max_joker_rate": round(max(cnt.values(), default=0) / len(rows), 3)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=50); ap.add_argument("--procs", type=int, default=4); ap.add_argument("--base", action="store_true"); ap.add_argument("--max-b", action="store_true")
    a = ap.parse_args()
    EV_BOT = not a.max_b
    F._universe()
    with Pool(a.procs) as p:
        rows = p.map(play, [(f"bal{i}", not a.base) for i in range(a.runs)])
    print(json.dumps(summarize(rows), indent=1))
