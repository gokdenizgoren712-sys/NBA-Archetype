# -*- coding: utf-8 -*-
"""Asistan takas motoru: İKİ TARAFIN gözünden değerlendirme + kabul edilebilirlik. Hesap deterministik; model yalnız açıklar.

Değer birimi: VOR (oyuncu değeri − lig havuzunun hemen dışındaki oyuncu), "ilk turun son oyuncusu" = 1.0.
Yıldız primi STAR_EXP üssüyle (iki orta oyuncu bir yıldız etmez) — HER İKİ TARAF için de uygulanır: rakip "kendi gözünden"
kaybeder/kazanır. İhtiyaç ayarı (çarpan, 0.85–1.20):
  kategori formatı : takımın kategori toplamları (kadro Z puanları) lig içinde sıralanır; zayıf kategoriler daha çok ağırlık alır,
                     oyuncunun ihtiyaca göre ayarlı Z toplamı / ham Z toplamı oranı çarpan olur.
  puan formatı     : POS_GROUP (G/F/C) derinliği — ince grupta oyuncu biraz daha değerli, fazla grupta biraz daha az.
Bir taraf fazla oyuncu alırsa kadrosunun en zayıfını bırakır (kayıp = üslü değeri); az alırsa boş yeri serbest oyuncu (yedek
seviyesi, VOR=0) doldurur — katkı 0 (iki tarafa da aynı kural). Kazanç = alınanların − verilenlerin (üslü) değeri ± bırakma/ekleme.

Kabul olasılığı: p = lojistik(rakip_kazancı / ACCEPT_SCALE). Etiket: likely (p≥0.5, kazanç≥0), possible (p≥0.2), long shot (p≥0.05),
altı "unlikely" (= lopsided; öneri listelerinden ELENİR). Sıralama: bizim kazancımız × p. Eşikler sezgisel, backtest edilmedi.
"""

from __future__ import annotations

import math
from itertools import combinations

import pandas as pd

from .matching import NameIndex, fold

STAR_EXP = 1.5
MIN_GAIN = 0.05               # bizim için asgari kazanç (birim)
ACCEPT_SCALE = 0.05           # lojistik ölçeği (rakip kazancı 0 → p=0.5; −0.10 → ~0.12)
P_LIKELY, P_POSSIBLE, P_LONG = 0.5, 0.2, 0.05
LEAGUE_TEAMS, ROSTER_SIZE = 12, 13           # kısmen girilmiş ligde bile yedek seviyesi gerçek lig boyutuna göre
MULT_LO, MULT_HI = 0.92, 1.10
NEED_K = 0.3
GIVE_POOL, GET_POOL = 8, 6
SHAPES = ((1, 1), (2, 1), (1, 2))
PER_PARTNER = 2

POS_ALIASES = {"guard": "G", "guards": "G", "wing": "F", "forward": "F", "forwards": "F", "big": "C", "bigs": "C", "center": "C", "centre": "C"}
POS_CODES = {"PG", "SG", "SF", "PF", "C", "G", "F"}


def _sig(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, x))))


def accept_prob(partner_gain: float) -> float:
    return _sig(partner_gain / ACCEPT_SCALE)


def acceptance_label(p: float) -> str:
    return "likely" if p >= P_LIKELY else "possible" if p >= P_POSSIBLE else "long shot" if p >= P_LONG else "unlikely"


def _zcol(cat: str) -> str:
    return "Z_" + ("3PM" if cat.upper() in ("3PM", "FG3M") else "TO" if cat.upper() in ("TO", "TOV") else cat.upper())


class TradeDesk:
    """df: api.fantasy._valued çıktısı; rosters: takım_anahtarı → [player_id]; names: anahtar → takım adı; cats: kategori listesi (puan → None)."""

    def __init__(self, df: pd.DataFrame, rosters: dict, names: dict, mine_key, cats: list[str] | None = None):
        self.d = df.drop_duplicates("PLAYER_ID").set_index("PLAYER_ID", drop=False)
        self.rosters = {k: [p for p in v if p in self.d.index] for k, v in rosters.items()}
        self.names, self.mine = names, mine_key
        self.cats = [c for c in (cats or []) if _zcol(c) in self.d.columns]
        self.owner = {p: k for k, r in self.rosters.items() for p in r}
        vals = self.d["VALUE"].sort_values(ascending=False)
        n_pool = max(LEAGUE_TEAMS * ROSTER_SIZE, len(self.owner))
        repl = float(vals.iloc[min(n_pool, len(vals) - 1)])
        v = (self.d["VALUE"] - repl).clip(lower=0.0)
        unit = float(v.sort_values(ascending=False).iloc[min(LEAGUE_TEAMS, len(v)) - 1]) or 1.0
        self.u = v / unit
        self._mult_cache: dict = {}
        self._needs = self._team_needs()
        self.index = NameIndex(zip(self.d["PLAYER_ID"], self.d["PLAYER_NAME"]))

    # ── ihtiyaç ────────────────────────────────────────────────────────────
    def _team_needs(self) -> dict:
        """Kategori: {team: {cat: yüzdelik (1=en güçlü)}}; boş kadro/veri yoksa {}."""
        out: dict = {}
        if not self.cats:
            return out
        tot = {}
        for k, r in self.rosters.items():
            if len(r) >= 3:
                tot[k] = {c: float(self.d.loc[r, _zcol(c)].fillna(0.0).sum()) for c in self.cats}
        if len(tot) < 2:
            return out
        for c in self.cats:
            order = sorted(tot, key=lambda k: tot[k][c])
            for i, k in enumerate(order):
                out.setdefault(k, {})[c] = i / (len(order) - 1)
        return out

    def weak_cats(self, team, n: int = 3) -> list[str]:
        pct = self._needs.get(team)
        return [c for c, _ in sorted(pct.items(), key=lambda kv: kv[1])[:n]] if pct else []

    def mult(self, team, pid) -> float:
        key = (team, pid)
        if key in self._mult_cache:
            return self._mult_cache[key]
        m = 1.0
        pct = self._needs.get(team)
        if pct:
            base = adj = 0.0
            for c, p in pct.items():
                z = float(self.d.at[pid, _zcol(c)]) if not pd.isna(self.d.at[pid, _zcol(c)]) else 0.0
                w = min(1.5, max(0.5, 1.0 + NEED_K * (0.5 - p)))
                base += z
                adj += w * z
            if base > 0.5:
                m = adj / base
        elif "POS_GROUP" in self.d.columns and team in self.rosters:
            grp = self.d.at[pid, "POS_GROUP"]
            n = sum(1 for q in self.rosters[team] if self.d.at[q, "POS_GROUP"] == grp)
            m = 1.08 if n <= 2 else 0.94 if n >= 6 else 1.0
        m = min(MULT_HI, max(MULT_LO, m))
        self._mult_cache[key] = m
        return m

    # ── iki taraflı kazanç ─────────────────────────────────────────────────
    def _val(self, team, pid) -> float:
        return (float(self.u[pid]) * self.mult(team, pid)) ** STAR_EXP

    def side_gain(self, team, give: list[int], get: list[int]) -> tuple[float, list[str]]:
        """`team` give'i verir, get'i alır → (kazanç, notlar)."""
        gain = sum(self._val(team, p) for p in get) - sum(self._val(team, p) for p in give)
        notes = []
        extra = len(get) - len(give)
        rest = sorted((self._val(team, p), p) for p in self.rosters.get(team, []) if p not in set(give))
        if extra > 0:
            lost = rest[:extra]
            gain -= sum(v for v, _ in lost)
            notes += [f"{self.name(p)} would be dropped" for val, p in lost if val > 0.02]
        # extra < 0: boş kalan yer serbest oyuncuyla dolar; gerçek serbest oyuncu yedek seviyesinde (VOR=0) → katkı 0.
        # (Kısmen girilmiş ligde "girilmemiş takımların oyuncuları" serbest sayılmaz — aksi halde ekleme kazancı şişer.)
        return gain, notes

    def name(self, pid) -> str:
        return str(self.d.at[pid, "PLAYER_NAME"])

    def brief(self, pid) -> dict:
        return {"player_id": int(pid), "name": self.name(pid), "team": self.d.at[pid, "TEAM"], "pos": self.d.at[pid, "ELIGIBLE"],
                "rank": int(self.d.at[pid, "RANK"]), "value": round(float(self.d.at[pid, "VALUE"]), 2)}

    def score(self, partner, give: list[int], get: list[int]) -> dict:
        mine, notes_m = self.side_gain(self.mine, give, get)
        theirs, notes_p = self.side_gain(partner, get, give)
        p = accept_prob(theirs)
        return {"my_gain": round(mine, 3), "partner_gain": round(theirs, 3), "accept_prob": round(p, 2),
                "acceptance": acceptance_label(p), "_notes_me": notes_m, "_notes_partner": notes_p}

    # ── ad çözümleme ───────────────────────────────────────────────────────
    def resolve_player(self, raw: str, prefer: list[int] | None = None) -> tuple[int | None, dict | None]:
        """→ (player_id, None) | (None, {"error", "did_you_mean"}). Tam/kısaltılmış ad eşleştirici + TEK kelimelik soyad
        (`prefer` kadrosunda ya da tüm havuzda tekilse). Belirsiz/bulunamazsa model kullanıcıya sorar."""
        pid, _, _ = self.index.match(raw)
        if pid is not None:
            return pid, None
        n = fold(raw)
        if n and " " not in n:
            for pool in ([p for p in (prefer or []) if p in self.d.index], list(self.d.index)):
                hits = [p for p in pool if fold(self.name(p)).split()[-1:] == [n]]
                if len(hits) == 1:
                    return hits[0], None
        sug = self.index_suggest(n, prefer or list(self.d.index))
        if prefer and not sug:
            sug = self.index_suggest(n, list(self.d.index))
        return None, {"error": f"No single player matched '{raw}'. Ask the user which player they mean.", "did_you_mean": sug}

    def index_suggest(self, n: str, pool: list[int], k: int = 3) -> list[str]:
        from difflib import SequenceMatcher

        def sc(p):
            full = fold(self.name(p))
            return max(SequenceMatcher(None, n, full).ratio(), *(SequenceMatcher(None, n, t).ratio() for t in full.split()))
        scored = sorted(((sc(p), p) for p in pool), reverse=True)[:k]
        return [self.name(p) for r, p in scored if r >= 0.6]

    def resolve_team(self, raw: str | None):
        if not raw:
            return None
        n = fold(raw)
        for k, nm in self.names.items():
            if k != self.mine and fold(nm) == n:
                return k
        hits = [k for k, nm in self.names.items() if k != self.mine and (n in fold(nm) or fold(nm) in n)]
        return hits[0] if len(hits) == 1 else None

    # ── araç: evaluate_trade ───────────────────────────────────────────────
    def evaluate(self, give: list[str], get: list[str], partner_team: str | None = None) -> dict:
        if not give or not get:
            return {"error": "Provide at least one player to give and one to get."}
        mine_ids = self.rosters.get(self.mine, [])
        gids = []
        for raw in give:
            pid, err = self.resolve_player(raw, mine_ids)
            if err:
                return err
            if pid not in mine_ids:
                return {"error": f"{self.name(pid)} is not on the user's team, so they can't be given in a trade."}
            gids.append(pid)
        tids = []
        for raw in get:
            pid, err = self.resolve_player(raw)
            if err:
                return err
            if pid in mine_ids:
                return {"error": f"{self.name(pid)} is already on the user's team."}
            if pid not in self.owner:
                return {"error": f"{self.name(pid)} is a free agent (not on any entered team) — that's a waiver pickup, not a trade."}
            tids.append(pid)
        owners = {self.owner[p] for p in tids}
        if len(owners) > 1:
            return {"error": "The players to get must all come from one team: " + ", ".join(f"{self.name(p)} ({self.names[self.owner[p]]})" for p in tids)}
        partner = owners.pop()
        asked = self.resolve_team(partner_team)
        if partner_team and asked is not None and asked != partner:
            return {"error": f"{', '.join(self.name(p) for p in tids)} play for {self.names[partner]}, not {self.names[asked]}."}
        s = self.score(partner, gids, tids)
        m_notes, p_notes = s.pop("_notes_me"), s.pop("_notes_partner")
        verdict = "good for the user" if s["my_gain"] >= MIN_GAIN else "bad for the user" if s["my_gain"] <= -MIN_GAIN else "about even"
        out = {"partner": self.names[partner], "give": [self.brief(p) for p in gids], "get": [self.brief(p) for p in tids],
               **s, "verdict_for_user": verdict,
               "user_notes": m_notes, "partner_notes": p_notes}
        if self.cats:
            out["user_weak_categories"], out["partner_weak_categories"] = self.weak_cats(self.mine), self.weak_cats(partner)
        if s["acceptance"] == "unlikely":
            out["warning"] = "The other manager would lose too much value — they are very unlikely to accept. Say so plainly."
        return out

    # ── araç: find_trades / aday üretimi ───────────────────────────────────
    def _focus_ok(self, pid, focus) -> bool:
        f = (focus or "").strip()
        if not f:
            return True
        code = POS_ALIASES.get(f.lower(), f.upper())
        if code in POS_CODES:
            elig = {x.strip() for x in str(self.d.at[pid, "ELIGIBLE"]).split(",")}
            return code in elig or str(self.d.at[pid, "POS_GROUP"]) == code if "POS_GROUP" in self.d.columns else code in elig
        for c in self.cats:
            if fold(c) == fold(f) or _zcol(c) == _zcol(f):
                z = self.d.at[pid, _zcol(c)]
                return not pd.isna(z) and float(z) >= 0.75
        return False

    def find(self, target: str | None = None, partner_team: str | None = None, give_player: str | None = None,
             focus: str | None = None, limit: int = 5) -> dict:
        mine_ids = self.rosters.get(self.mine, [])
        tgt = give = None
        if target:
            tgt, err = self.resolve_player(target)
            if err:
                return err
            if tgt in mine_ids or tgt not in self.owner:
                return {"error": f"{self.name(tgt)} is not on another entered team."}
        if give_player:
            give, err = self.resolve_player(give_player, mine_ids)
            if err:
                return err
            if give not in mine_ids:
                return {"error": f"{self.name(give)} is not on the user's team."}
        pk = self.resolve_team(partner_team) if partner_team else None
        if partner_team and pk is None:
            return {"error": f"No team matched '{partner_team}'.", "teams": [n for k, n in self.names.items() if k != self.mine]}
        if tgt is not None:
            if pk is not None and self.owner[tgt] != pk:
                return {"error": f"{self.name(tgt)} plays for {self.names[self.owner[tgt]]}, not {self.names[pk]}."}
            pk = self.owner[tgt]
        res = self._enumerate(pk, tgt, give, focus)
        out = {"trades": res[:limit]}
        if not res:
            out["note"] = "No acceptable trade found for those constraints (every option was either not an upgrade for the user or too lopsided for the other manager)."
        return out

    def _enumerate(self, partner_key, target, give, focus) -> list[dict]:
        mine_ids = self.rosters.get(self.mine, [])
        give_pool = sorted(mine_ids, key=lambda p: -float(self.u[p]))[:GIVE_POOL]
        give_pool = [p for p in give_pool if self.u[p] > 0]
        if give is not None and give not in give_pool:
            give_pool.append(give)
        cands = []
        for partner, roster in self.rosters.items():
            if partner == self.mine or (partner_key is not None and partner != partner_key):
                continue
            get_pool = [p for p in sorted(roster, key=lambda p: -float(self.u[p]))[:GET_POOL] if self.u[p] > 0]
            if target is not None and target not in get_pool:
                get_pool.append(target)
            for n_give, n_get in SHAPES:
                for g in combinations(give_pool, n_give):
                    if give is not None and give not in g:
                        continue
                    for t in combinations(get_pool, n_get):
                        if target is not None and target not in t:
                            continue
                        if focus and not any(self._focus_ok(p, focus) for p in t):
                            continue
                        s = self.score(partner, list(g), list(t))
                        if s["my_gain"] < MIN_GAIN or s["acceptance"] == "unlikely":
                            continue
                        cands.append((s["my_gain"] * s["accept_prob"], partner, g, t, s))
        out, seen_t, per_partner = [], set(), {}
        for score, partner, g, t, s in sorted(cands, key=lambda x: -x[0]):
            key = (partner, frozenset(t))
            if key in seen_t or per_partner.get(partner, 0) >= (PER_PARTNER if partner_key is None else 5):
                continue
            seen_t.add(key)
            per_partner[partner] = per_partner.get(partner, 0) + 1
            m_notes, p_notes = s.pop("_notes_me"), s.pop("_notes_partner")
            out.append({"partner": self.names[partner], "shape": f"{len(g)}x{len(t)}", "kind": "value", "gain": s["my_gain"],
                        **s, "give": [self.brief(p) for p in g], "get": [self.brief(p) for p in t],
                        "user_notes": m_notes, "partner_notes": p_notes})
            if len(out) >= 12:
                break
        return out

    def candidates(self, limit: int = 6) -> list[dict]:
        return self._enumerate(None, None, None, None)[:limit]

    def rescore(self, ideas: list[dict], limit: int = 6) -> list[dict]:
        """Sezon içi trade_ideas çıktısı (id'li give/get, partner anahtarlı) → kabul filtresinden geçir, iki taraf skoru ekle."""
        out = []
        for i in ideas:
            if not all(p in self.d.index for p in i["give"] + i["get"]) or i["partner"] not in self.rosters:
                continue
            s = self.score(i["partner"], i["give"], i["get"])
            if s["acceptance"] == "unlikely":
                continue
            m_notes, p_notes = s.pop("_notes_me"), s.pop("_notes_partner")
            out.append((i["ros_gain"] * s["accept_prob"], {
                "partner": self.names.get(i["partner"], str(i["partner"])), "shape": i["shape"], "kind": i["kind"],
                "gain": i["ros_gain"], **s, "give": [self.brief(p) for p in i["give"]], "get": [self.brief(p) for p in i["get"]],
                "user_notes": m_notes, "partner_notes": p_notes}))
        return [x for _, x in sorted(out, key=lambda t: -t[0])[:limit]]


# ── Model araçları ──────────────────────────────────────────────────────────

TOOLS = [
    {"name": "evaluate_trade",
     "description": ("Evaluate ONE specific trade the user asks about. Returns both sides' value gain, an acceptance label "
                     "(likely / possible / long shot / unlikely) and probability, weak categories and drop/pickup notes. "
                     "Player names may be loosely spelled; if a name can't be matched you get did_you_mean suggestions."),
     "input_schema": {"type": "object", "properties": {
         "give": {"type": "array", "items": {"type": "string"}, "description": "Players from the user's team to give"},
         "get": {"type": "array", "items": {"type": "string"}, "description": "Players from the other team to get"},
         "partner_team": {"type": "string", "description": "The other team's name (optional; inferred from the players)"}},
         "required": ["give", "get"], "additionalProperties": False}},
    {"name": "find_trades",
     "description": ("Search NEW acceptable trades under constraints, ranked by the user's gain x the other manager's acceptance "
                     "probability. All constraints are optional."),
     "input_schema": {"type": "object", "properties": {
         "target_player": {"type": "string", "description": "A player the user wants to acquire"},
         "partner_team": {"type": "string", "description": "Only trade with this team"},
         "give_player": {"type": "string", "description": "A player from the user's team the user wants to move"},
         "position_or_category": {"type": "string", "description": "Position (PG/SG/SF/PF/C/G/F) or scoring category (e.g. BLK, 3PM) the user wants help in"}},
         "additionalProperties": False}},
]


def run_tool(desk: TradeDesk, name: str, args: dict) -> dict:
    """Araç çağrısını çalıştır. Hata/eksik → {"error"} (istisna fırlatmaz; model kullanıcıya sorar)."""
    try:
        args = args if isinstance(args, dict) else {}
        if name == "evaluate_trade":
            lst = lambda v: [str(x) for x in v] if isinstance(v, list) else [str(v)] if v else []  # noqa: E731
            return desk.evaluate(lst(args.get("give")), lst(args.get("get")), args.get("partner_team"))
        if name == "find_trades":
            return desk.find(args.get("target_player") or None, args.get("partner_team") or None,
                             args.get("give_player") or None, args.get("position_or_category") or None)
        return {"error": f"Unknown tool {name}"}
    except Exception as e:                                          # noqa: BLE001 — araç hatası sohbeti düşürmesin
        return {"error": f"Tool failed ({type(e).__name__}). Tell the user you couldn't evaluate that."}
