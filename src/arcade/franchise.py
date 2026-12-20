# -*- coding: utf-8 -*-
"""Franchise Roguelike (R1, tek oyunculu, 5 sezon) — sunucu-otoriter çekirdek.

Hiçbir kart değeri elle yazılmaz: kartlar cards.py'den (1983+ tüm sezonlar), güç `match.lineup_strength`'ten. Aşağıdaki
sabitler yalnız OYUN KURALI ağırlıklarıdır (yorumlu, tek yerde); SCALE ölçümle kalibre edilir (bkz. `calibrate`).

Akış (sezon başına): draft (3 çaylak, 1 seç) → kadro (8 kart, tavan) → 82 maç (oyuncunun maçları GERÇEK motorla, diğerleri hızlı model;
10 maçlık bloklar) → playoff (16 takım, 1v16, best-of-7; oyuncunun serileri gerçek motor, seri başına 1 taktik) → sezon sonu (yaşlanma:
gerçek sonraki sezon kartı, yoksa yaş eğrisi, yoksa emeklilik) → sonraki sezon. Skor: şampiyonluk×100 + kazanılan playoff turu×15.

Durum düz dict (JSON); istemci yalnız niyet yollar; tüm rastgelelik `common.rng(tohum, ...)` ile bağlamdan türetilir → aynı tohum + hamle
kaydı = aynı sonuç (`replay`). Tohum koşu bitince açılır. Gelecek sezon kartları (yaşlanma hedefleri) hiçbir görünümde yok.
"""

from __future__ import annotations

import math
import unicodedata
from functools import lru_cache
from typing import Optional

from src.arcade import cards as C
from src.arcade import duel as dq
from src.arcade import match as M
from src.arcade import match_ai as AI
from src.arcade.common import rng
from src.arcade import franchise_jokers as FJ
from src.arcade import franchise_meta as FM
from src.arcade.teams import team_identity

# ── Oyun kuralları ──────────────────────────────────────────────────────────────
SEASONS = 10                 # R3: kampanya 10 sezon
DAILY_SEASONS = 5            # günlük koşu 5 sezon
LEGACY_SEASONS = 5           # R1/R2 dönemi kayıtlı koşular (st["total"] yok) 5 sezonluktu
TEAMS = 20                   # oyuncu + 19 AI takım
ROSTER = 8                   # 5 starter + 3 yedek
STARTERS = M.LINEUP_SIZE
FRANCHISE_CAP = 80           # kadro maaş tavanı (kart maaşı cards.salary; 8 kart × ort. ~10)
START_CAP_FRAC = 0.70        # oyuncunun başlangıç kadrosu: bench/rotation kartlarından tavanın ~%70'i
START_POOL = (110, 25)       # başlangıç havuzu: (bench, rotation) kart sayısı — çoğunlukla bench → lig sıralamasında alt çeyrek
GAMES = 82
BLOCK = 10                   # sezon simü blok büyüklüğü (istemci ilerleme gösterir)
PLAYOFF_TEAMS = 16
WINS_NEEDED = 4              # best-of-7
BRACKET16 = (1, 16, 8, 9, 5, 12, 4, 13, 6, 11, 3, 14, 7, 10, 2, 15)   # klasik 16'lı ağaç: bitişik çiftler maçlaşır
SCALE = 5.0                  # hızlı model: P(A yener) = 1/(1+exp(-(rA−rB)/SCALE)); `calibrate` ile gerçek motora uyarlandı (3 ölçüm: 5.0/4.5/5.5 → 5.0)
ROTATE_AFTER = 2             # starter üst üste bu kadar çeyrek oynadıysa yorgunluk için yedekle değiştirmeyi düşün
MAX_SWAPS = 2                # çeyrek başına en çok değişiklik
SCORE_TITLE = 100            # şampiyonluk
SCORE_ROUND = 15             # kazanılan her playoff turu
SCORE_MVP = 25               # sezon MVP'si oyuncunun kartıysa
SCORE_ALL_LEAGUE = 5         # All-League 1. beşinde oyuncunun her kartı
DYNASTY_STEP = 0.25          # üst üste şampiyonlukta o sezonun şampiyonluk puanı ×(1 + 0.25·(seri−1))
CAPPED_FRAC = 0.85           # "$20 front office" modu: maaş tavanı ×0.75
DRAFT_LOTTERY_K = 1.0         # R3c: oyuncunun draft adayı çekimi önceki sezon sıralamasına bağlı (kötü sezon → yüksek nadirlik ağırlığı yükselir)
HOME_MULT = 0.04             # R3d saha avantajı: gerçek motor maçlarında ev sahibi starter KOPYALARINA off/dfn ×(1+HOME_MULT) (motor dosyasına dokunulmaz)
HOME_EDGE = 1.0              # hızlı modelde ev sahibi için Δr bonusu: `calibrate_home` (n=1500) HOME_MULT=0,04 için gerçek motorda kazanma oranı %45,3→%50,3 ⇒ edge ≈ 1,0 (0,02 → 0,58)
HOME_GAMES = (0, 1, 4, 6)    # bo7 serisinde yüksek tohum 1-2-5-7. maçlarda ev sahibi
LEAGUE_ROUNDS = 2            # R4 lig: yılan draft turu (her insan sezon başı 2 çaylak seçer; sıra 1-2-3-3-2-1)
AI_TOP_TIER = 4             # R3b ikinci düğme: önceki sezon ilk 4 AI takımın tavanı sezon başına AI_TOP_CAP_STEP artar (0 = kapalı)
AI_TOP_CAP_STEP = 0
AI_DRAFT_LOOK = 1            # AI draftta kaç adaya bakar (1 = ağırlıklı çekilen ilk aday; 3 = oyuncu gibi en değerlisini seçer)
AI_FA_SAMPLE = 15             # AI serbest oyuncu imzası: havuzdan tohumlu örnek (değer/maaş açgözlü seçim)
CAPPED_BAND_Q = 0.15         # capped başlangıç havuzu: kart maaşının en ucuz %15'lik bandı
AWARD_W_VALUE, AWARD_W_WINS = 0.6, 0.4    # MVP/All-League bileşiği: bireysel katkı (0.55·HÜC+0.45·SAV)/99 ve takım galibiyet oranı
DRAFT_CHOICES = 3
RARITY_WEIGHT = {"legend": 6, "star": 5, "starter": 4, "rotation": 2, "bench": 1}   # çaylak adayı çekilişi: iyi çaylaklar nadir ama çıkar
HINT_K = 5

# Yaşlanma (gerçek sonraki sezon kartı YOKSA): (azami yaş, HÜC adımı, SAV adımı, KİM adımı) — genç gelişir, 30+ düşer.
AGE_CURVE = ((22, 3, 3, 1), (24, 2, 2, 1), (26, 1, 1, 0), (29, 0, 0, 0), (32, -2, -2, 0), (35, -3, -3, -1), (99, -4, -4, -1))
AGE_NOISE = 1                # her stat için ±1 tohumlu oynama
ROOKIE_AGE = 19              # yaşı olmayan (tarihsel) kartta: ilk sezon yaşı
RETIRE_AGE = 36              # sonraki sezon verisi yok ve yaş ≥ bu → emeklilik

PHASES = ("draft", "roster", "regular", "playoffs", "season_end", "finished")
# R2: pazar / takas / karar anları sabitleri (denge ölçümüyle ayarlanır)
MARKET_SIZE = 5
TRADE_NOISE = 0.06           # AI karşılık teklifinin değer gürültüsü (±)
TRADE_NEED_BONUS = 0.04      # AI, takas edilen kartın sınıf grubu beşlisindeki en zayıf grupsa biraz daha cömert teklif eder
PROTECTED_TOP = 2            # AI en iyi 2 kartını takasa koymaz
DECISION_WINDOWS = {"injury": (8, 28), "chem": (32, 50), "deadline": (54, 66)}   # sezon günü aralıkları (tohumlu zamanlama)
INJURY_GAMES = (5, 15)
INJURY_PLAY_MULT = 0.85      # "play through": o süre off/dfn −%15
INJURY_EXTEND_P = 0.20       # "play through": süre uzama ihtimali
INJURY_EXTEND_X = 1.5
CHEM_GAMES = 10
CHEM_RIDE_MULT = 0.95        # "ride it out": o süre beşli −%5
OUTCOME_RANK = {"Superstar": 5, "All-Star": 4, "Quality Starter": 3, "Starter": 2, "Rotation": 1, "Fringe": 0}


class FranchiseError(Exception):
    """İstemciye gösterilebilir kural hatası."""

    def __init__(self, message: str, code: str = "bad_request", ec: str | None = None, params: dict | None = None):
        super().__init__(message)
        self.code = code
        self.ec = ec                  # API hata kodu (api/error_codes.json); metin değişmez
        self.params = params or {}


# ── Kart evreni ──────────────────────────────────────────────────────────────────
def fold(name: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", str(name)) if unicodedata.category(c) != "Mn").lower().strip()


def year_of(season: str) -> int:
    return int(str(season)[:4])


def value(c: dict) -> float:
    """Takım gücü için kart değeri (sunucu sezgisi): 0.55·HÜC + 0.45·SAV."""
    return 0.55 * c["off"] + 0.45 * c["dfn"]


class Universe:
    """Tüm sezon kartları + oyuncu kariyer dizini (ad bazlı: tarihsel/modern dosyalarda aynı oyuncunun id'si değişebilir)."""

    def __init__(self, cards_by_season: dict):
        self.by_season = cards_by_season
        self.by_id: dict = {}
        self.career: dict = {}
        for s, cs in cards_by_season.items():
            y = year_of(s)
            for c in cs:
                self.by_id[c["id"]] = c
                self.career.setdefault(fold(c["name"]), []).append((y, c["id"]))
        for v in self.career.values():
            v.sort()
        self.rookies = [self.by_id[v[0][1]] for v in self.career.values() if len(v) >= 2]    # ilk sezon kartı + en az 2 sezonluk kariyer
        self.rookies.sort(key=lambda c: c["id"])
        self.all = sorted(self.by_id.values(), key=lambda c: c["id"])

    def restrict(self, y0: int, y1: int) -> "Universe":
        """Dönem (era) evreni: yalnız başlangıç yılı [y0, y1] olan sezonların kartları (AI takımlar, draft, pazar dahil). Önbellekli."""
        cache = self.__dict__.setdefault("_eras", {})
        if (y0, y1) not in cache:
            sub = Universe({s: cs for s, cs in self.by_season.items() if y0 <= year_of(s) <= y1})
            sub._base = getattr(self, "_base", self)
            cache[(y0, y1)] = sub
        return cache[(y0, y1)]

    def first_year(self, name: str) -> int:
        return self.career[fold(name)][0][0]

    def next_card(self, card: dict) -> Optional[dict]:
        """Aynı oyuncunun GERÇEK bir sonraki sezon kartı (yoksa None)."""
        y = year_of(card["season"]) + 1
        for yy, cid in self.career.get(fold(card["name"]), []):
            if yy == y:
                return self.by_id[cid]
        return None


@lru_cache(maxsize=1)
def _universe() -> Universe:
    """Tüm sezonların kartları (ilk çağrıda ~10 sn, sonra önbellekte). Testlerde monkeypatch edilir."""
    return Universe({s: C.build_cards(s) for s in C.seasons_available()})


def warm() -> dict:
    """Uygulama açılışında arka planda (api/main.py, RANKIT_BACKGROUND_JOBS=1 iken): kart evreni + comparables havuzu önbelleğe alınır;
    ilk /franchise/new ve ilk draft beklemesin."""
    import time
    t0 = time.time()
    U = _universe()
    try:
        from api import season_data
        from src import comparables as CP
        CP._load_pool(str(season_data.path("historical__labeled.parquet")))
    except Exception:
        pass
    return {"cards": len(U.by_id), "rookies": len(U.rookies), "seconds": round(time.time() - t0, 1)}


def _hint(card: dict) -> dict:
    """Draft ipucu: comparables ("plays like young X") + bu komparablların zirvesinden türetilen not. Nadirlik KULLANILMAZ.
    Veri yoksa nötr ipucu. Adayın kendi adı komparablardan çıkarılır (kendi geleceğini sızdırmasın)."""
    try:
        from api import season_data
        from src import comparables as CP
        vec = [card["scores"].get(n, 0.0) for n in CP.CORE]
        comps = [x for x in CP.find_comparables(vec, season_data.path("historical__labeled.parquet"), k=HINT_K + 1, pos=card.get("position"))
                 if fold(x["name"]) != fold(card["name"])][:HINT_K]
    except Exception:
        comps = []
    if not comps:
        return {"comps": [], "note": "No comparable players found", "tier": "unknown"}
    rank = sum(OUTCOME_RANK.get(x["outcome"], 0) for x in comps) / len(comps)
    tier = "star upside" if rank >= 3.5 else "quality starter" if rank >= 2.5 else "solid starter" if rank >= 1.5 else "role player"
    top = comps[0]
    return {"comps": comps, "tier": tier, "note": f"Plays like young {top['name']} ({top['entry_season']}) — comparables peaked as: {tier}"}


# ── Takım gücü ve hızlı model ────────────────────────────────────────────────────
def best_five(cards: list) -> list:
    return sorted(cards, key=lambda c: (-value(c), c["id"]))[:STARTERS]


def team_power(cards: list) -> float:
    """r = lineup_strength(en iyi 5).mult × ort(0.55·HÜC + 0.45·SAV). Hızlı model ve standings özeti."""
    top = best_five(cards)
    if len(top) < STARTERS:
        return 0.0
    return M.lineup_strength(top)["mult"] * sum(value(c) for c in top) / STARTERS


def p_win(r_a: float, r_b: float, scale: float = SCALE) -> float:
    return 1.0 / (1.0 + math.exp(-(r_a - r_b) / scale))


# ── Yaşlanma ─────────────────────────────────────────────────────────────────────
def card_age(U: Universe, c: dict) -> int:
    if c.get("age") is not None:
        return int(c["age"])
    return ROOKIE_AGE + year_of(c["season"]) - U.first_year(c["name"])


def _curve(age: int) -> tuple:
    return next(row[1:] for row in AGE_CURVE if age <= row[0])


def age_card(U: Universe, c: dict, extra: dict, seed, tag) -> tuple:
    """(yeni_kart | None, 'real' | 'curve' | 'retired'). Gerçek sonraki sezon kartı varsa o; yoksa yaş eğrisi; veri yok + yaş ≥ RETIRE_AGE → emeklilik.
    Eğri kartı (id sonu '*') `extra` sözlüğüne yazılır (evrende yok)."""
    nxt = U.next_card(c) if c["id"] in U.by_id else None      # eğri (projeksiyon) kartının gerçek devamı yok
    if nxt is not None:
        return nxt, "real"
    age = card_age(U, c)
    if age >= RETIRE_AGE:
        return None, "retired"
    r = rng(seed, "age", tag, c["id"])
    d_off, d_dfn, d_chem = _curve(age)
    n = lambda: r.randint(-AGE_NOISE, AGE_NOISE)
    off, dfn, chem = (max(1, min(99, c["off"] + d_off + n())), max(1, min(99, c["dfn"] + d_dfn + n())), max(1, min(99, c["chem"] + d_chem + n())))
    ratio = ((off + dfn) / max(1, c["off"] + c["dfn"]))
    season = f"{year_of(c['season']) + 1}-{(year_of(c['season']) + 2) % 100:02d}"
    new = {**c, "id": f"{c['player_id']}:{season}*", "season": season, "off": off, "dfn": dfn, "chem": chem,
           "salary": int(max(4, min(30, round(c["salary"] * ratio)))), "age": age + 1, "projected": True}
    extra[new["id"]] = new
    return new, "curve"


# ── Durum ────────────────────────────────────────────────────────────────────────
def _card(U: Universe, st: dict, cid: str) -> dict:
    c = U.by_id.get(cid) or st["extra"].get(cid)
    if c is None:
        raise FranchiseError("Unknown card", "unknown_card", ec="franchise.unknown_card")
    return c


def _cards(U, st, ids) -> list:
    return [_card(U, st, i) for i in ids]


def _names_in_use(U, st) -> set:
    return {fold(_card(U, st, i)["name"]) for t in st["teams"] for i in t["roster"]}


def _salary(cards) -> int:
    return sum(c["salary"] for c in cards)


def _pick_roster(U: Universe, r, pool: list, cap: int, taken: set, size: int = ROSTER, greedy: bool = True) -> list:
    """Havuzdan tavan altında `size` farklı oyunculu kadro, kalan slotlara en ucuz kart payı bırakarak. greedy: değer sırasında (güçlü takım);
    değilse tohumlu rastgele sıra (oyuncunun ZAYIF başlangıcı — bench/rotation havuzundan "ne gelirse")."""
    if greedy:
        order = sorted(pool, key=lambda c: (-value(c) * (1 + r.uniform(-0.15, 0.15)), c["id"]))
    else:
        order = sorted(pool, key=lambda c: (r.random(), c["id"]))
    out, names, spent = [], set(taken), 0
    cheapest = sorted(c["salary"] for c in pool)
    for c in order:
        if len(out) == size:
            break
        if fold(c["name"]) in names:
            continue
        left = size - len(out) - 1
        if spent + c["salary"] + sum(cheapest[:left]) <= cap:
            out.append(c); names.add(fold(c["name"])); spent += c["salary"]
    if len(out) < size:                              # havuz yetmediyse: evrenin en ucuz kartlarıyla tamamla (her takım 8 kart)
        for c in sorted(U.all, key=lambda c: (c["salary"], c["id"])):
            if len(out) == size:
                break
            if fold(c["name"]) not in names:
                out.append(c); names.add(fold(c["name"]))
    return out


def new_run(U: Universe, seed: str, mode: str = "campaign", opts: Optional[dict] = None, humans: int = 1) -> dict:
    """Yeni koşu: oyuncu + 19 AI takım. Oyuncu ZAYIF başlar (bench/rotation, tavanın ~%70'i); AI takımları zayıftan güçlüye çeşitli.
    mode: campaign (10 sezon) | daily (5 sezon, meta kilitleri kapalı) | era-80s/90s/00s/10s (evren o on yılla sınırlı) | capped (tavan ×0.75, min maaş bandı).
    opts: {coach, scout4} (meta kilitleri API katmanında doğrulanır; günlük modda yok sayılır)."""
    era = FM.era_of(mode)
    opts = FM.normalize_opts(mode, opts)
    U = U.restrict(*FM.ERAS[era]) if era else U
    capped = mode == "capped"
    cap = int(FRANCHISE_CAP * CAPPED_FRAC) if capped else FRANCHISE_CAP
    st = {"v": 2, "humans": list(range(humans)), "seed": seed, "mode": mode, "era": era, "opts": opts, "total": DAILY_SEASONS if mode == "daily" else SEASONS, "streak": 0,
          **({"cap": cap} if capped else {}), "season": 1, "phase": "draft", "moves": [], "extra": {}, "teams": [], "history": [], "score": 0,
          "day": 0, "block": [], "draft": None, "playoffs": None, "season_end": None,
          "jokers": [], "joker_offer": None, "market": None, "trade": {"tokens": 0, "offer": None}, "decisions": [], "pending": None, "effects": [],
          "ready": [], "htrades": []}
    r = rng(seed, "league")
    ra = rng(seed, "start-pool")
    base = U.all
    if capped:                                                   # yalnız en ucuz maaş bandı
        sal = sorted(c["salary"] for c in U.all)
        base = [c for c in U.all if c["salary"] <= sal[int(len(sal) * CAPPED_BAND_Q)]]
    bench = [c for c in base if c["rarity"] == "bench"]
    rot = [c for c in base if c["rarity"] == "rotation"]
    weak = ra.sample(bench, min(len(bench), START_POOL[0])) + ra.sample(rot, min(len(rot), START_POOL[1]))
    mine = _pick_roster(U, rng(seed, "start"), weak, int(cap * START_CAP_FRAC), set(), greedy=False)
    taken = {fold(c["name"]) for c in mine}
    m_ai = TEAMS - humans
    tiers = [i / (m_ai - 1) for i in range(m_ai)]
    rng(seed, "tiers").shuffle(tiers)
    st["teams"].append({"i": 0, "ident": {**team_identity(f"{seed}:you"), "name": "Your Franchise" if humans == 1 else "Franchise 1"}, "roster": [c["id"] for c in mine], "w": 0, "l": 0})
    for hi in range(1, humans):                                    # lig: her insana ayrı zayıf başlangıç (aynı kural, ayrı tohum)
        wk = rng(seed, "start-pool", hi)
        weak_h = wk.sample([c for c in base if c["rarity"] == "bench"], min(len([c for c in base if c["rarity"] == "bench"]), START_POOL[0])) + \
            wk.sample([c for c in base if c["rarity"] == "rotation"], min(len([c for c in base if c["rarity"] == "rotation"]), START_POOL[1]))
        mh = _pick_roster(U, rng(seed, "start", hi), weak_h, int(cap * START_CAP_FRAC), taken, greedy=False)
        taken |= {fold(c["name"]) for c in mh}
        st["teams"].append({"i": hi, "ident": {**team_identity(f"{seed}:you{hi}"), "name": f"Franchise {hi + 1}"}, "roster": [c["id"] for c in mh], "w": 0, "l": 0, "h": new_human()})
    for i, t in enumerate(tiers, start=humans):
        ri = rng(seed, "team", i)
        cap_i = int(FRANCHISE_CAP * (0.62 + 0.38 * t))                  # AI normal tavanda (capped yalnız oyuncuya)                  # güçlü takım tavanı daha çok kullanır
        pool = ri.sample(U.all, min(len(U.all), 90))
        ros = _pick_roster(U, ri, pool, cap_i, taken)
        taken |= {fold(c["name"]) for c in ros}
        st["teams"].append({"i": i, "ident": team_identity(f"{seed}:{i}"), "roster": [c["id"] for c in ros], "w": 0, "l": 0})
    _unique_shorts(st)
    _open_draft(U, st)
    return st


def _unique_shorts(st: dict) -> None:
    """Koşu içinde takım kısaltmaları benzersiz: oyuncu "YOU"; çakışan AI kısaltması deterministik olarak 3. harf yerine rakam alır (A→A2…A9, sonra 2. harf de)."""
    hs = _humans(st)
    taken = set()
    for i in hs:
        st["teams"][i]["ident"]["short"] = "YOU" if len(hs) == 1 else f"H{i + 1}"
        taken.add(st["teams"][i]["ident"]["short"])
    for t in st["teams"]:
        if t["i"] in hs:
            continue
        sh = t["ident"]["short"]
        if sh in taken:
            for a in sh[:2], sh[:1] + "X":
                alt = next((a + str(k) for k in range(2, 10) if (a + str(k)) not in taken), None)
                if alt:
                    sh = alt
                    break
            else:
                sh = next(f"T{k:02d}" for k in range(100) if f"T{k:02d}" not in taken)
        t["ident"]["short"] = sh
        taken.add(sh)


def _standing_pos(st: dict, me: int = 0) -> float:
    """Oyuncunun önceki sezon sırası 0 (en kötü) … 1 (en iyi); ilk sezonda/kayıt yokken nötr 0,5. (Lottery: iyi çaylak şansı kötü sezonda artar.)"""
    order = st.get("prev_order")
    return order.index(me) / (len(order) - 1) if order and me in order and len(order) > 1 else 0.5


def _open_draft(U: Universe, st: dict) -> None:
    r = rng(st["seed"], "draft", st["season"])
    used = _names_in_use(U, st)
    pool = [c for c in U.rookies if fold(c["name"]) not in used]
    cand = []
    nh = len(_humans(st))
    n_cand = DRAFT_CHOICES + (1 if (st.get("opts") or {}).get("scout4") else 0) if nh == 1 else LEAGUE_ROUNDS * nh + 2       # lig: ortak havuz (her insan LEAGUE_ROUNDS çaylak seçer)        # meta kilidi: 4. aday (seçenek, güç değil)
    pos = _standing_pos(st)
    expo = 1 + DRAFT_LOTTERY_K * (0.5 - pos)       # pos 0 (en kötü) → üs 1,5: nadirlik ağırlıkları açılır; pos 1 (şampiyon sınıfı) → üs 0,5: düzleşir
    while len(cand) < min(n_cand, len(pool)):
        w = [RARITY_WEIGHT.get(c["rarity"], 1) ** expo for c in pool]
        pick = r.choices(pool, weights=w)[0]
        cand.append(pick)
        pool = [c for c in pool if fold(c["name"]) != fold(pick["name"])]
    st["draft"] = {"ids": [c["id"] for c in cand], "hints": {c["id"]: _hint(c) for c in cand}}
    st["phase"] = "draft"
    if len(_humans(st)) > 1:
        _league_draft_setup(U, st, r)
    if st["season"] > 1 and st.get("prev_order"):
        _ai_offseason(U, st, pool, r)


def _league_draft_setup(U: Universe, st: dict, r) -> None:
    """Lig: ortak aday havuzu + YILAN pick sırası. Sıra = önceki sezonun en kötüsü önce (ilk sezon tohumlu karışık); tur 2 ters sıra."""
    hs = _humans(st)
    prev = st.get("prev_order")
    order = [i for i in (prev or []) if i in hs] if prev else rng(st["seed"], "draft-order", st["season"]).sample(hs, len(hs))
    seq = []
    for rd in range(LEAGUE_ROUNDS):
        seq += order if rd % 2 == 0 else order[::-1]
    st["draft"]["order"], st["draft"]["seq"], st["draft"]["picks"] = order, seq, []


def league_on_clock(st: dict) -> Optional[int]:
    d = st.get("draft")
    return d["seq"][len(d["picks"])] if d and d.get("seq") and len(d["picks"]) < len(d["seq"]) else None


def league_bot_pick(U: Universe, st: dict) -> Optional[str]:
    """Süre dolunca sırası gelen insan yerine bot seçimi: kalan adaylardan en yüksek değer (id eşitlik bozucu). Dönüş: kart id."""
    d = st.get("draft")
    if not d or league_on_clock(st) is None:
        return None
    left = [i for i in d["ids"] if i not in {c for _, c in d["picks"]}]
    return max(left, key=lambda i: (value(_card(U, st, i)), i))


def _ai_offseason(U: Universe, st: dict, pool: list, r) -> None:
    """R3b: AI takımlar oyuncuyla AYNI ekonomiyle yaşar. Önceki sezon standings'inin tersi sırasıyla (en kötü önce): (a) AI draft — oyuncunun adayları dışında
    kalan aynı çaylak havuzundan 3 nadirlik-ağırlıklı adaydan en değerlisi; kadro 8'i aşarsa en düşük değerli bırakılır; (b) AI serbest oyuncu — tavan altındaysa
    havuzdan tohumlu örnekten değer/maaş-açgözlü 1 imza (sığmazsa imza yok). İsteğe bağlı üst-kademe tavan artışı (AI_TOP_CAP_STEP)."""
    order = [i for i in st["prev_order"] if i not in _humans(st)]
    used = _names_in_use(U, st)
    top = set(order[-AI_TOP_TIER:]) if AI_TOP_CAP_STEP else set()
    for ti in order:
        t = st["teams"][ti]
        if ti in top:
            t["cap_bonus"] = t.get("cap_bonus", 0) + AI_TOP_CAP_STEP
        cap = _team_cap(t)
        ros = _cards(U, st, t["roster"])
        # (a) draft
        picks, p = [], [c for c in pool if fold(c["name"]) not in used]
        for _ in range(min(AI_DRAFT_LOOK, len(p))):
            pk = r.choices(p, weights=[RARITY_WEIGHT.get(c["rarity"], 1) for c in p])[0]
            picks.append(pk)
            p = [c for c in p if fold(c["name"]) != fold(pk["name"])]
        if picks:
            best = max(picks, key=lambda c: (value(c), c["id"]))
            ros.append(best); used.add(fold(best["name"]))
            pool = [c for c in pool if fold(c["name"]) != fold(best["name"])]
        # (b) serbest oyuncu
        room = cap - _salary(ros)
        fa = [c for c in U.all if fold(c["name"]) not in used]
        sample = r.sample(fa, min(AI_FA_SAMPLE, len(fa)))
        fit = [c for c in sample if c["salary"] <= room]                           # yalnız tavan altı boşluğa sığan imza
        if fit:
            sg = max(fit, key=lambda c: (value(c) / max(1, c["salary"]), c["id"]))
            ros.append(sg); used.add(fold(sg["name"]))
        while len(ros) > ROSTER:
            ros.remove(min(ros, key=lambda c: (value(c), c["id"])))
        while _salary(ros) > cap and len(ros) > STARTERS:
            ros.remove(min(ros, key=lambda c: (value(c) / max(1, c["salary"]), c["id"])))
        t["roster"] = [c["id"] for c in ros]


# ── Maç oynatma (gerçek motor) ───────────────────────────────────────────────────
def _rotation_lineup(st_m: dict, side: int, starters: list, bench: list) -> list:
    """Starter beşli; üst üste ≥ROTATE_AFTER çeyrek oynayan starter, yorgunluk çarpanıyla bile yedekten zayıfsa değişir (en çok MAX_SWAPS)."""
    av = set(M.available(st_m, side))
    lineup = [c for c in starters if c in av]
    for cid in sorted(av - set(lineup), key=lambda x: -value(M._card(st_m, side, x))):
        if len(lineup) == STARTERS:
            break
        lineup.append(cid)
    if st_m["quarter"] == 1:
        return lineup[:STARTERS]
    s = st_m["sides"][side]
    pool = [b for b in bench if b in av and b not in lineup]
    swaps = 0
    for cid in sorted(lineup, key=lambda x: -s["streak"].get(x, 0)):
        n = s["streak"].get(cid, 0)
        if n < ROTATE_AFTER or swaps >= MAX_SWAPS or not pool:
            continue
        tired = value(M._card(st_m, side, cid)) * (1 - M.FATIGUE_STEP) ** n
        best = max(pool, key=lambda x: value(M._card(st_m, side, x)))
        if value(M._card(st_m, side, best)) > tired:
            lineup[lineup.index(cid)] = best
            pool.remove(best)
            swaps += 1
    return lineup


def _unbench_if_thin(st_m: dict, side: int) -> bool:
    """8 kartlık kadroda faul cezası (Pressure) 4+ kartı aynı çeyrek oturtursa beşli kurulamaz (motor 12 kart varsayar). Kural: kadro
    inceyse cezalı kartlar geri döner. Motor dosyasına dokunmadan, durumdan çağıran tarafta uygulanır."""
    if st_m["phase"] == "lineup" and len(M.available(st_m, side)) < STARTERS:
        st_m["sides"][side]["benched"] = []
        return True
    return False


def play_game(cards_a: list, cards_b: list, seed: str, mine: Optional[int] = None, starters: Optional[list] = None,
              bench: Optional[list] = None, tactic: Optional[str] = None) -> dict:
    """Tek maç, gerçek motorla. `mine` tarafı (0/1) oyuncunun kadro kuralıyla (starter + yorgunlukta yedek) oynar, diğer taraf orta AI.
    `tactic` verilirse oyuncu tarafı her çeyrek o taktiği oynar. Döner: {score:[a,b], winner:0|1}."""
    st = M.new_match(cards_a, cards_b, seed, validate=False, cap=10 ** 6)
    guard = 0
    while st["phase"] != "done" and guard < 600:
        moved = False
        for side in (0, 1):
            _unbench_if_thin(st, side)
            if side == mine and st["phase"] == "lineup" and st["pending"][side] is None:
                mv = AI.choose_lineup(st, side, "medium")
                mv = {**mv, "lineup": _rotation_lineup(st, side, starters or [], bench or []), "tactic": tactic or mv["tactic"]}
            else:
                mv = AI.bot_move(st, side, "medium")
            if mv:
                M.act(st, side, mv)
                moved = True
                if st["phase"] == "done":
                    break
        guard += 1
        if not moved:
            break
    return {"score": list(st["score"]), "winner": st["winner"]}


def _user_game(U, st, opp: int, seed: str, tactic: Optional[str] = None, day: Optional[int] = None, playoffs: bool = False,
               home: Optional[bool] = None, me: int = 0, opp_h: Optional[int] = None) -> tuple:
    """Oyuncunun bir maçı → (kazandı mı, [oyuncu_sayı, rakip_sayı]). Taraf tohumdan (alternatif ev sahibi yok; adil yazı-tura).
    R2: jokerler + sakatlık/kimya etkileri starter KOPYALARINA uygulanır (day=None → etkisiz süre); Grit & Grind playoff'ta rakip kopyalarına."""
    mine_cards, sid, bid = _eff_cards(U, st, day, playoffs, me)
    if opp_h is not None:                                                             # insan-insan: rakibin de joker/sakatlık/saha kopyaları
        opp_cards = _eff_cards(U, st, day, playoffs, opp_h)[0]
    else:
        opp_cards = _cards(U, st, st["teams"][opp]["roster"])
    if playoffs:
        opp_cards = FJ.opp_mod(_jokers(U, st, me), _cards(U, st, sid), opp_cards)
    if home is None:                                                                  # normal sezon: tohumlu yarı yarıya ev/deplasman
        home = rng(seed, "home").random() < 0.5
    if home:                                                                           # ev sahibi starter KOPYALARI ×(1+HOME_MULT)
        for c in mine_cards[:STARTERS]:
            c["off"], c["dfn"] = FJ._clip(c["off"] * (1 + HOME_MULT)), FJ._clip(c["dfn"] * (1 + HOME_MULT))
    else:
        opp_cards = [dict(c, off=FJ._clip(c["off"] * (1 + HOME_MULT)), dfn=FJ._clip(c["dfn"] * (1 + HOME_MULT))) for c in opp_cards]
    side = rng(seed, "side").randint(0, 1)
    a, b = (mine_cards, opp_cards) if side == 0 else (opp_cards, mine_cards)
    res = play_game(a, b, seed, mine=side, starters=sid, bench=bid, tactic=tactic)
    pts = res["score"] if side == 0 else res["score"][::-1]
    return res["winner"] == side, pts


def _fast_winner(st, a: int, b: int, power: dict, key) -> int:
    """Normal sezon hızlı model: ev sahibi tohumlu yazı-tura (yarı yarıya), ev sahibine +HOME_EDGE."""
    edge = HOME_EDGE if rng(st["seed"], "homec", *key).random() < 0.5 else -HOME_EDGE
    return a if rng(st["seed"], "fast", *key).random() < p_win(power[a] + edge, power[b]) else b


def _powers(U, st) -> dict:
    return {t["i"]: team_power(_cards(U, st, t["roster"])) for t in st["teams"]}


# ── Sezon simü ───────────────────────────────────────────────────────────────────
def _schedule(seed, season, me: int = 0) -> list:
    """İnsan `me`'nin 82 rakibi: 19 rakibin her biri 4 kez + 6 tohumlu fazladan; karışık sırada. (me=0 için R1–R3 ile birebir aynı.)"""
    r = rng(seed, "sched", season) if me == 0 else rng(seed, "sched", season, me)
    pool = [i for i in range(TEAMS) if i != me]
    opp = pool * 4
    opp += r.sample(pool, GAMES - len(opp))
    r.shuffle(opp)
    return opp


def sim_block(U: Universe, st: dict) -> None:
    """Sezon simü bloğu (10 gün). Her gün her insan kendi tohumlu programındaki rakiple gerçek motorda oynar (rakip insan ise iki tarafın kopyalarıyla,
    sonuç ikisine de yazılır); kalan takımlar hızlı modelle eşleşir. Karar anı gelen İNSAN bloğu durdurur; herhangi bir insanın bekleyen kararı varken
    simü ilerlemez (L2: 30 sn varsayılan seçenek)."""
    if st["phase"] != "regular":
        raise FranchiseError("Not in the regular season", "bad_phase", ec="franchise.not_regular_season")
    _ensure(st)
    hs = _humans(st)
    if any(_H(st, m)["pending"] for m in hs):
        raise FranchiseError("Make your decision first", "pending_decision", ec="franchise.pending_decision")
    power = _powers(U, st)
    scheds = {m: _schedule(st["seed"], st["season"], m) for m in hs}
    for m in hs:
        _H(st, m)["block"] = []
    for day in range(st["day"], min(GAMES, st["day"] + BLOCK)):
        opened = False
        for m in hs:                                            # karar anı: ilk gelen insan bloğu durdurur
            dec = next((d for d in _H(st, m)["decisions"] if not d["done"] and d["day"] <= day), None)
            if dec and _open_decision(U, st, dec, m):
                opened = True
        if opened:
            break
        used = set()
        for m in hs:
            if m in used:
                continue                                        # başka bir insanın rakibi olarak bu gün zaten oynadı
            opp = scheds[m][day]
            if opp in used:                                     # rakip bugün başka bir insanla oynuyor → sıradaki boş takım
                opp = next(x for x in ((opp + k) % TEAMS for k in range(1, TEAMS)) if x != m and x not in used)
            opp_h = opp if opp in hs else None
            won, pts = _user_game(U, st, opp, f"{st['seed']}:{st['season']}:g{day}" if m == 0 else f"{st['seed']}:{st['season']}:g{day}:{m}", day=day, me=m, opp_h=opp_h)
            tm, to = st["teams"][m], st["teams"][opp]
            (tm if won else to)["w"] += 1
            (to if won else tm)["l"] += 1
            _H(st, m)["block"].append({"day": day + 1, "opp": opp, "won": won, "pts": pts})
            if opp_h is not None:
                _H(st, opp_h)["block"].append({"day": day + 1, "opp": m, "won": not won, "pts": pts[::-1]})
            used |= {m, opp}
        others = [i for i in range(TEAMS) if i not in used]
        rng(st["seed"], "pair", st["season"], day).shuffle(others)
        for k in range(0, len(others) - 1, 2):
            a, b = others[k], others[k + 1]
            w = _fast_winner(st, a, b, power, (st["season"], day, a, b))
            st["teams"][w]["w"] += 1
            st["teams"][a + b - w]["l"] += 1
        st["day"] = day + 1
    if st["day"] >= GAMES and not any(_H(st, m)["pending"] for m in hs):
        _start_playoffs(U, st)


def _seeds(st) -> list:
    r = rng(st["seed"], "seeds", st["season"])
    tie = {t["i"]: r.random() for t in st["teams"]}
    return [t["i"] for t in sorted(st["teams"], key=lambda t: (-t["w"], tie[t["i"]]))]


def _start_playoffs(U: Universe, st: dict) -> None:
    order = _seeds(st)[:PLAYOFF_TEAMS]
    hs = _humans(st)
    st["playoffs"] = {"seeds": order, "bracket": [order[s - 1] for s in BRACKET16], "round": 1, "rounds": [],
                      "hs": {str(m): {"in": m in order, "rounds": 0, "out": m not in order} for m in hs}, "tactics": {}}
    _po_mirror(st["playoffs"])
    st["phase"] = "playoffs"
    if not any(st["playoffs"]["hs"][str(m)]["in"] for m in hs):
        _finish_playoffs(U, st)


def _po_mirror(po: dict) -> None:
    """İnsan 0'ın alanları eski anahtarlarda da durur (R1–R3 uyumu): user_in / user_rounds / out."""
    h0 = po["hs"]["0"]
    po["user_in"], po["user_rounds"] = h0["in"], h0["rounds"]
    if h0["out"] and h0["in"]:
        po["out"] = True


def _higher_seed(st, a: int, b: int) -> int:
    seeds = st["playoffs"]["seeds"]
    return a if seeds.index(a) < seeds.index(b) else b


def _series_fast(st, a, b, power, key) -> int:
    """Hızlı model bo7: yüksek tohum 1-2-5-7. maçlarda ev sahibi (+HOME_EDGE)."""
    wa = wb = g = 0
    hi = _higher_seed(st, a, b)
    while wa < WINS_NEEDED and wb < WINS_NEEDED:
        home = hi if g in HOME_GAMES else (a + b - hi)
        edge = HOME_EDGE if home == a else -HOME_EDGE
        if rng(st["seed"], "sfast", *key, g).random() < p_win(power[a] + edge, power[b]):
            wa += 1
        else:
            wb += 1
        g += 1
    return a if wa == WINS_NEEDED else b


def series_tactic(U: Universe, st: dict, tactic: str, me: int = 0) -> None:
    """İnsan `me` bu tur taktiğini gönderir. Turdaki TÜM hayattaki insanlar gönderince tur oynanır (insan serileri gerçek motor, seçilen taktiklerle;
    insan-insan seride iki taktik; diğer seriler hızlı model). Tek insanda gönderim turu hemen oynatır (R1–R3 ile aynı)."""
    po = st.get("playoffs")
    hm = po["hs"].get(str(me)) if po else None
    if st["phase"] != "playoffs" or not hm or not hm["in"] or hm["out"]:
        raise FranchiseError("No series to play", "bad_phase", ec="franchise.no_series")
    if tactic not in M.TACTICS:
        raise FranchiseError("Pick a tactic", "bad_move", ec="duel.pick_tactic")
    po["tactics"][str(me)] = tactic
    if all(str(m) in po["tactics"] for m in _humans(st) if po["hs"][str(m)]["in"] and not po["hs"][str(m)]["out"]):
        _play_round(U, st)


def _play_round(U: Universe, st: dict) -> None:
    po = st["playoffs"]
    hs = _humans(st)
    power = _powers(U, st)
    alive, rd = po["bracket"], po["round"]
    tac = {int(k): v for k, v in po["tactics"].items()}
    nxt, results = [], []
    for k in range(0, len(alive), 2):
        a, b = alive[k], alive[k + 1]
        ha, hb = a in hs, b in hs
        if ha or hb:
            me, opp = (a, b) if ha else (b, a)                      # insan-insan seride a "me" olur
            opp_h = opp if opp in hs else None
            wm = wo = 0
            games = []
            hi_me = _higher_seed(st, me, opp) == me
            while wm < WINS_NEEDED and wo < WINS_NEEDED:
                seed_g = f"{st['seed']}:{st['season']}:p{rd}:{len(games)}" if (me == 0 and opp_h is None) else f"{st['seed']}:{st['season']}:p{rd}:{me}v{opp}:{len(games)}"
                won, pts = _user_game(U, st, opp, seed_g, tac.get(me), playoffs=True, home=(len(games) in HOME_GAMES) == hi_me, me=me, opp_h=opp_h)
                wm += won
                wo += not won
                games.append({"won": won, "pts": pts})
            winner = me if wm == WINS_NEEDED else opp
            results.append({"a": a, "b": b, "winner": winner, "wins": [wm, wo] if a == me else [wo, wm], "user": True, "games": games,
                            **({"human": [a, b]} if opp_h is not None else {})})
        else:
            winner = _series_fast(st, a, b, power, (st["season"], rd, a, b))
            results.append({"a": a, "b": b, "winner": winner, "user": False})
        nxt.append(winner)
    po["rounds"].append({"round": rd, "series": results})
    for m in hs:
        hm = po["hs"][str(m)]
        if hm["in"] and not hm["out"]:
            if m in nxt:
                hm["rounds"] += 1
            else:
                hm["out"] = True
    po["bracket"], po["round"], po["tactics"] = nxt, rd + 1, {}
    _po_mirror(po)
    alive_h = [m for m in hs if po["hs"][str(m)]["in"] and not po["hs"][str(m)]["out"]]
    if len(nxt) == 1 or not alive_h:
        _finish_playoffs(U, st)


def _awards(U: Universe, st: dict, me: int = 0) -> dict:
    """Sezon ödülleri (sunucuda). Katkı = AWARD_W_VALUE·(0.55·HÜC+0.45·SAV)/99 + AWARD_W_WINS·takım galibiyet oranı, her takımın en iyi 5'i (starter) arasında.
    MVP = en yüksek katkı; All-League 1. beşi = en yüksek 5 (farklı oyuncu). Eşitlikte kart id sırası (deterministik)."""
    rows = []
    for t in st["teams"]:
        g = t["w"] + t["l"]
        wp = t["w"] / g if g else 0.0
        for c in best_five(_cards(U, st, t["roster"])):
            rows.append((AWARD_W_VALUE * value(c) / 99.0 + AWARD_W_WINS * wp, c["id"], t["i"], c))
    rows.sort(key=lambda r: (-r[0], r[1]))
    top = rows[:STARTERS]
    mvp = rows[0] if rows else None
    return {"mvp": {"id": mvp[1], "name": mvp[3]["name"], "team": mvp[2]} if mvp else None, "mvp_you": bool(mvp and mvp[2] == me),
            "all_league": [r[1] for r in top], "all_league_you": sum(1 for r in top if r[2] == me)}


def _finish_playoffs(U: Universe, st: dict) -> None:
    """Kalan turları hızlı modelle bitir, şampiyonu yaz, HER İNSAN için sezonu puanla (ödül + hanedan), yaşlandır."""
    po = st["playoffs"]
    power = _powers(U, st)
    while len(po["bracket"]) > 1:
        rd, alive, nxt, res = po["round"], po["bracket"], [], []
        for k in range(0, len(alive), 2):
            a, b = alive[k], alive[k + 1]
            w = _series_fast(st, a, b, power, (st["season"], rd, a, b))
            res.append({"a": a, "b": b, "winner": w, "user": False})
            nxt.append(w)
        po["rounds"].append({"round": rd, "series": res})
        po["bracket"], po["round"] = nxt, rd + 1
    champ = po["bracket"][0]
    for m in _humans(st):
        h = _H(st, m)
        hm = po["hs"][str(m)]
        won_title = champ == m
        h["streak"] = h.get("streak", 0) + 1 if won_title else 0                  # üst üste şampiyonluk serisi (hanedan)
        title_pts = SCORE_TITLE * (1 + DYNASTY_STEP * (h["streak"] - 1)) if won_title else 0
        aw = _awards(U, st, m)
        pts = int(round(SCORE_ROUND * hm["rounds"] + title_pts + (SCORE_MVP if aw["mvp_you"] else 0) + SCORE_ALL_LEAGUE * aw["all_league_you"]))
        h["score"] += pts
        t = st["teams"][m]
        h["history"].append({"season": st["season"], "record": [t["w"], t["l"]], "champion": champ, "champion_name": st["teams"][champ]["ident"]["name"],
                             "made_playoffs": hm["in"], "rounds_won": hm["rounds"], "title": won_title, "points": pts, "streak": h["streak"], **aw})
    st["season_end"] = _age_all(U, st)
    st["phase"] = "season_end"


# ── Sezon sonu: yaşlanma ─────────────────────────────────────────────────────────
def _age_all(U: Universe, st: dict) -> dict:
    """Tüm takımların kartları bir sonraki sezona taşınır. İnsanların kartları için önce/sonra raporu döner (insan 0: "aging"; diğerleri "by")."""
    hs = _humans(st)
    reports = {m: [] for m in hs}
    extra = st["extra"]
    for t in st["teams"]:
        new_ids = []
        for cid in t["roster"]:
            c = _card(U, st, cid)
            new, how = age_card(U, c, extra, st["seed"], (st["season"], t["i"]))
            if t["i"] in hs:
                reports[t["i"]].append({"before": _brief(c), "after": _brief(new) if new else None, "how": how})
            if new is not None:
                new_ids.append(new["id"])
        t["roster"] = new_ids
    _refill(U, st)
    champ = _H(st, 0)["history"][-1]["champion"]
    out = {"aging": reports[0], "champion": champ}
    if len(hs) > 1:
        out["by"] = {str(m): reports[m] for m in hs if m != 0}
    return out


def _brief(c: dict) -> dict:
    return {k: c[k] for k in ("id", "name", "season", "off", "dfn", "chem", "salary", "rarity", "primary_arch") if k in c}


def _refill(U: Universe, st: dict) -> None:
    """Emeklilik/tavan sonrası kadro tamamlama: AI takımları tavana sığdırılır, eksikler en ucuz çaylaklarla doldurulur (oyuncu da 8'e)."""
    used = _names_in_use(U, st)
    for t in st["teams"]:
        r = rng(st["seed"], "refill", st["season"], t["i"])
        ros = _cards(U, st, t["roster"])
        if t["i"] not in _humans(st):                            # AI: tavanı aşıyorsa en düşük değer/maaşlıyı at
            while ros and _salary(ros) > _team_cap(t):
                ros.remove(min(ros, key=lambda c: (value(c) / c["salary"], c["id"])))
        pool = [c for c in U.rookies if fold(c["name"]) not in used]
        pool.sort(key=lambda c: (c["salary"], c["id"]))
        while len(ros) < ROSTER and pool:
            cand = r.choice(pool[:30])
            if t["i"] not in _humans(st) and _salary(ros) + cand["salary"] > _team_cap(t):
                pool.remove(cand)
                continue
            ros.append(cand); used.add(fold(cand["name"]))
            pool = [c for c in pool if fold(c["name"]) != fold(cand["name"])]
        t["roster"] = [c["id"] for c in ros]



# ── R2: joker / pazar / takas / karar anları ──────────────────────────────────────
def catalog(U: Universe) -> list:
    """Joker kataloğu (otomatik; evren başına bir kez; dönem evrenleri taban evrenin kataloğunu paylaşır)."""
    U = getattr(U, "_base", U)
    if getattr(U, "_jokers", None) is None:
        U._jokers = FJ.build_catalog(U.all)
    return U._jokers


def _H(st: dict, me: int = 0) -> dict:
    """İnsan `me`'nin kişisel durumu. İnsan 0'ın alanları (jokers, market, trade, pending, effects, score, history, streak …) eski tek-insan durumla uyumlu
    olarak st'in KENDİSİNDE durur (R1–R3 kayıtları/testleri değişmeden çalışır); diğer insanlarınki teams[me]["h"] altında aynı anahtarlarla."""
    if me == 0:
        return st
    t = st["teams"][me]
    if "h" not in t:
        t["h"] = new_human()
    return t["h"]


def new_human() -> dict:
    return {"jokers": [], "joker_offer": None, "market": None, "trade": {"tokens": 0, "offer": None}, "decisions": [], "pending": None, "effects": [],
            "score": 0, "history": [], "streak": 0, "block": []}


def _humans(st: dict) -> list:
    """Koşudaki insan takım indeksleri (tek insan: [0]; lig: [0..n-1])."""
    return st.get("humans") or [0]


def _cap(st: dict) -> int:
    """Koşunun maaş tavanı: capped modda ×0.75, aksi halde FRANCHISE_CAP."""
    return st.get("cap") or FRANCHISE_CAP


def _team_cap(t: dict) -> int:
    """AI takım tavanı: HER ZAMAN normal tavan (capped yalnız oyuncuyu kısıtlar) + varsa üst-kademe artışı."""
    return FRANCHISE_CAP + t.get("cap_bonus", 0)


def _total(st: dict) -> int:
    return st.get("total", LEGACY_SEASONS)


def _scope(U: Universe, st: dict) -> Universe:
    """Era modunda koşunun evreni; diğer modlarda aynı evren."""
    era = st.get("era")
    return U.restrict(*FM.ERAS[era]) if era else U


def _ensure(st: dict) -> dict:
    """Eski (R1) durumlara R2 alanlarını ekler; replay'de new_run zaten ekler."""
    st.setdefault("jokers", []); st.setdefault("joker_offer", None); st.setdefault("market", None)
    st.setdefault("trade", {"tokens": 0, "offer": None}); st.setdefault("decisions", []); st.setdefault("pending", None); st.setdefault("effects", [])
    st.setdefault("humans", [0]); st.setdefault("block", []); st.setdefault("ready", []); st.setdefault("htrades", [])      # R4: eski kayıtlar tek insan [0] olarak yüklenir
    for m in st["humans"]:
        if m:
            _H(st, m)
    po = st.get("playoffs")
    if po and "hs" not in po:                                              # R4 öncesi kayıtlı playoff durumu → insan 0 alanlarına göç
        po["hs"] = {"0": {"in": po.get("user_in", False), "rounds": po.get("user_rounds", 0), "out": bool(po.get("out")) or not po.get("user_in", False)}}
        po.setdefault("tactics", {})
    return st


def _jokers(U, st, me: int = 0) -> list:
    h = _H(st, me)
    by = {j["id"]: j for j in catalog(U)}
    return [by[i] for i in h["jokers"] if i in by]


def _open_roster(U: Universe, st: dict, me: int = 0) -> None:
    """Draft sonrası kadro aşaması: 3'ten 1 joker teklifi, sezon başı pazar vitrini, 1 takas jetonu."""
    h = _H(st, me)
    _ensure(st)
    st["phase"] = "roster"
    ids = FJ.offer(catalog(U), h["jokers"], st["seed"] if me == 0 else f"{st['seed']}:h{me}", st["season"])
    h["joker_offer"] = ids or None
    h["market"] = {"ids": _market_ids(U, st, me), "bought": False}
    h["trade"] = {"tokens": 1, "offer": None}
    h["pending"], h["effects"], h["decisions"] = None, [], []


def _market_ids(U, st, me: int = 0) -> list:
    r = rng(st["seed"], "market", st["season"]) if me == 0 else rng(st["seed"], "market", st["season"], me)
    used = _names_in_use(U, st)
    ros = _cards(U, st, st["teams"][me]["roster"])
    room = _cap(st) - (_salary(ros) - max((c["salary"] for c in ros), default=0))      # en pahalı kartı bırakırsa kalan tavan payı
    pool = [c for c in U.all if fold(c["name"]) not in used]
    out = []
    while len(out) < min(MARKET_SIZE, len(pool)):
        w = [(3 if c["salary"] <= room else 1) * RARITY_WEIGHT.get(c["rarity"], 1) for c in pool]
        pick = r.choices(pool, weights=w)[0]
        out.append(pick["id"])
        pool = [c for c in pool if fold(c["name"]) != fold(pick["name"])]
    return out


def _as_list(x) -> list:
    return [] if x is None else list(x) if isinstance(x, (list, tuple)) else [x]


def _joker_pick(U, st, action, me: int = 0) -> None:
    h = _H(st, me)
    if st["phase"] != "roster" or not h["joker_offer"]:
        raise FranchiseError("No joker offer right now", "bad_phase", ec="franchise.no_joker_offer")
    jid, drop = action.get("id"), action.get("drop")
    if jid not in h["joker_offer"]:
        raise FranchiseError("Pick one of the three jokers", "bad_move", ec="franchise.pick_joker")
    if len(h["jokers"]) >= FJ.MAX_JOKERS:
        if drop not in h["jokers"]:
            raise FranchiseError(f"Joker slots are full ({FJ.MAX_JOKERS}). Choose one to drop", "joker_full", ec="franchise.joker_slots_full", params={"max": FJ.MAX_JOKERS})
        h["jokers"].remove(drop)
    h["jokers"].append(jid)
    h["joker_offer"] = None


def _joker_drop(U, st, action, me: int = 0) -> None:
    h = _H(st, me)
    if st["phase"] not in ("roster", "regular"):
        raise FranchiseError("Not now", "bad_phase", ec="franchise.not_now")
    if action.get("id") not in h["jokers"]:
        raise FranchiseError("You do not own that joker", "bad_move", ec="franchise.joker_not_owned")
    h["jokers"].remove(action["id"])


def _market_buy(U, st, action, me: int = 0) -> None:
    h = _H(st, me)
    mk = h["market"]
    if st["phase"] != "roster" or not mk:
        raise FranchiseError("The market is closed", "bad_phase", ec="franchise.market_closed")
    if mk["bought"]:
        raise FranchiseError("One signing per season", "market_used", ec="franchise.one_signing")
    cid = action.get("id")
    if cid not in mk["ids"]:
        raise FranchiseError("That player is not on the board", "bad_move", ec="franchise.player_not_on_board")
    roster = st["teams"][me]["roster"]
    drop = _as_list(action.get("drop"))
    if any(d not in roster for d in drop) or len(set(drop)) != len(drop):
        raise FranchiseError("Release cards you own", "bad_move", ec="franchise.release_owned")
    new = [i for i in roster if i not in drop] + [cid]
    card = _card(U, st, cid)
    if fold(card["name"]) in {fold(_card(U, st, i)["name"]) for t in st["teams"] for i in t["roster"]}:
        raise FranchiseError("That player is already on a roster", "bad_move", ec="franchise.player_taken")
    if len(new) > ROSTER:
        raise FranchiseError(f"Your roster is full ({ROSTER}). Release a player first", "roster_full", ec="franchise.roster_full", params={"max": ROSTER})
    if _salary(_cards(U, st, new)) > _cap(st):
        raise FranchiseError("Over the salary cap", "over_cap", ec="franchise.over_cap")
    st["teams"][me]["roster"] = new
    mk["bought"] = True


def _team_need(U, st, ti) -> Optional[str]:
    """AI beşlisinin en zayıf sınıf grubu (en az temsil edilen; eşitlikte alfabetik)."""
    five = best_five(_cards(U, st, st["teams"][ti]["roster"]))
    groups = ("carrier", "defense", "finisher", "system")
    return min(groups, key=lambda g: (sum(c["class_group"] == g for c in five), g))


def ai_offer(U, st, ti: int, give_id: str, key, me: int = 0) -> Optional[str]:
    """AI takım `ti`, oyuncunun `give_id` kartına karşılık kendi kartından birini önerir (değer yakını ± gürültü; ihtiyaç doldurma eğilimi; en iyi 2'si
    korunur; iki tarafta tavan kötüleşmez). Uygun yoksa None. Deterministik (koşu tohumu + key)."""
    r = rng(st["seed"], "ai-offer", st["season"], ti, give_id, *key) if me == 0 else rng(st["seed"], "ai-offer", st["season"], ti, give_id, *key, me)
    give = _card(U, st, give_id)
    target = value(give) * (1 + r.uniform(-TRADE_NOISE, TRADE_NOISE))
    if give["class_group"] == _team_need(U, st, ti):
        target *= 1 + TRADE_NEED_BONUS
    mine = _cards(U, st, st["teams"][me]["roster"])
    theirs = _cards(U, st, st["teams"][ti]["roster"])
    protected = {c["id"] for c in sorted(theirs, key=lambda c: (-value(c), c["id"]))[:PROTECTED_TOP]}
    my_sal, th_sal = _salary(mine), _salary(theirs)
    best = None
    for c in sorted(theirs, key=lambda c: c["id"]):
        if c["id"] in protected:
            continue
        my_new, th_new = my_sal - give["salary"] + c["salary"], th_sal - c["salary"] + give["salary"]
        if (my_new > _cap(st) and my_new > my_sal) or (th_new > _team_cap(st["teams"][ti]) and th_new > th_sal):
            continue
        d = abs(value(c) - target)
        if best is None or d < best[0]:
            best = (d, c["id"])
    return best[1] if best else None


def _trade_propose(U, st, action, me: int = 0) -> None:
    h = _H(st, me)
    _ensure(st)
    if st["phase"] != "roster":
        raise FranchiseError("Trades happen before the season starts", "bad_phase", ec="franchise.trade_window")
    tr = h["trade"]
    if tr["tokens"] < 1:
        raise FranchiseError("No trade token left this season", "no_token", ec="franchise.no_trade_token")
    give, ti = action.get("give"), action.get("team")
    if give not in st["teams"][me]["roster"]:
        raise FranchiseError("Offer one of your own players", "bad_move", ec="franchise.offer_own_player")
    if not isinstance(ti, int) or isinstance(ti, bool) or not 1 <= ti < TEAMS:
        raise FranchiseError("Pick an AI team", "bad_move", ec="franchise.pick_ai_team")
    got = ai_offer(U, st, ti, give, ("user",), me)
    tr["tokens"] -= 1
    if got is None:
        tr["offer"] = None
        raise_none = True
    else:
        tr["offer"] = {"team": ti, "give": give, "get": got}
        raise_none = False
    st["trade_note"] = "no_offer" if raise_none else None


def _swap(U, st, ti, give, got, me: int = 0) -> bool:
    """Oyuncu `give` ↔ AI `got` takası; tavanlar tekrar denetlenir. Başarılıysa True."""
    mine, th = st["teams"][me], st["teams"][ti]
    if give not in mine["roster"] or got not in th["roster"]:
        return False
    cg, ct = _card(U, st, give), _card(U, st, got)
    my_sal, th_sal = _salary(_cards(U, st, mine["roster"])), _salary(_cards(U, st, th["roster"]))
    my_new, th_new = my_sal - cg["salary"] + ct["salary"], th_sal - ct["salary"] + cg["salary"]
    if (my_new > _cap(st) and my_new > my_sal) or (th_new > _team_cap(th) and th_new > th_sal):
        raise FranchiseError("The trade breaks the salary cap", "over_cap", ec="franchise.trade_over_cap")
    mine["roster"][mine["roster"].index(give)] = got
    th["roster"][th["roster"].index(got)] = give
    return True


def _trade_answer(U, st, accept: bool, me: int = 0) -> None:
    h = _H(st, me)
    tr = h["trade"]
    o = tr.get("offer")
    if st["phase"] != "roster" or not o:
        raise FranchiseError("There is no offer on the table", "bad_phase", ec="franchise.no_offer")
    if accept:
        _swap(U, st, o["team"], o["give"], o["get"], me)
    tr["offer"] = None


# karar anları
def _schedule_decisions(st: dict, me: int = 0) -> None:
    h = _H(st, me)
    r = rng(st["seed"], "decisions", st["season"])
    h["decisions"] = sorted(({"kind": k, "day": r.randint(*DECISION_WINDOWS[k]), "done": False} for k in DECISION_WINDOWS), key=lambda d: d["day"])
    h["pending"], h["effects"] = None, []


def _active_effects(st: dict, day: Optional[int], me: int = 0) -> list:
    h = _H(st, me)
    return [] if day is None else [e for e in h.get("effects", []) if e["from"] <= day < e["until"]]


def _open_decision(U, st, dec: dict, me: int = 0) -> bool:
    """Karar anını aç (sim bloğu burada durur). Uygulanamıyorsa (ör. uygun takas yok) kararı atlar ve False döner."""
    h = _H(st, me)
    r = rng(st["seed"], "decision", st["season"], dec["kind"])
    roster = st["teams"][me]["roster"]
    starters = roster[:STARTERS]
    if dec["kind"] == "injury":
        cid = r.choice(starters)
        n = r.randint(*INJURY_GAMES)
        h["pending"] = {"kind": "injury", "cid": cid, "options": ["rest", "play_through"], "secret": {"n": n, "ext": r.random() < INJURY_EXTEND_P}}
    elif dec["kind"] == "chem":
        pair = sorted(starters, key=lambda i: (_card(U, st, i)["chem"], i))[:2]
        h["pending"] = {"kind": "chem", "cids": pair, "options": ["bench", "ride"], "secret": {}}
    else:
        ti = r.randint(1, TEAMS - 1)
        give = r.choice(roster)
        got = ai_offer(U, st, ti, give, ("deadline",), me)
        if got is None:
            dec["done"] = True
            return False
        h["pending"] = {"kind": "deadline", "team": ti, "give": give, "get": got, "options": ["accept", "decline"], "secret": {}}
    h["pending"]["day"] = dec["day"]
    return True


def default_decision(st: dict, me: int = 0) -> dict:
    """Bekleyen karar için varsayılan eylem (bot/test): ilk seçenek; kimya krizinde "bench" ilk oyuncuyla."""
    h = _H(st, me)
    p = h["pending"]
    ch = p["options"][0]
    a = {"type": "decision_choose", "choice": ch}
    if p["kind"] == "chem" and ch == "bench":
        a["id"] = p["cids"][0]
    return a


def _decision_choose(U, st, action, me: int = 0) -> None:
    h = _H(st, me)
    p = h.get("pending")
    if not p:
        raise FranchiseError("There is no decision to make", "bad_phase", ec="franchise.no_decision")
    ch = action.get("choice")
    if ch not in p["options"]:
        raise FranchiseError("Pick one of the options", "bad_move", ec="franchise.pick_option")
    day, k = st["day"], p["kind"]
    if k == "injury":
        n = p["secret"]["n"]
        if ch == "rest":
            h["effects"].append({"kind": "out", "cid": p["cid"], "from": day, "until": day + n})
        else:
            m = int(n * INJURY_EXTEND_X) if p["secret"]["ext"] else n
            h["effects"].append({"kind": "hurt", "cid": p["cid"], "from": day, "until": day + m})
    elif k == "chem":
        if ch == "bench":
            if action.get("id") not in p["cids"]:
                raise FranchiseError("Pick one of the two players", "bad_move", ec="franchise.pick_one_of_two")
            h["effects"].append({"kind": "bench", "cid": action["id"], "from": day, "until": day + CHEM_GAMES})
        else:
            h["effects"].append({"kind": "ride", "cid": None, "from": day, "until": day + CHEM_GAMES})
    else:
        if ch == "accept":
            _swap(U, st, p["team"], p["give"], p["get"], me)
    for d in h["decisions"]:
        if d["kind"] == k and not d["done"]:
            d["done"] = True
    h["pending"] = None


def _eff_cards(U, st, day: Optional[int], playoffs: bool = False, me: int = 0) -> tuple:
    """Oyuncunun o maçtaki ETKİN kartları: (kartlar, starter_ids, bench_ids). Sakatlık/yedek etkileri + joker çarpanları KOPYALARA uygulanır;
    orijinal kart sözlükleri değişmez."""
    roster = st["teams"][me]["roster"]
    eff = _active_effects(st, day, me)
    out = {e["cid"] for e in eff if e["kind"] == "out"}
    bnc = {e["cid"] for e in eff if e["kind"] == "bench"}
    order = [i for i in roster if i not in out and i not in bnc] + [i for i in roster if i in bnc]
    if len(order) < STARTERS:
        order, out = list(roster), set()
    sid, bid = order[:STARTERS], order[STARTERS:]
    starters = [_card(U, st, i) for i in sid]
    copies = FJ.apply_all(_jokers(U, st, me), starters)
    om, dm = FM.coach_mult((st.get("opts") or {}).get("coach"))                    # koç yan değişimi (toplam sıfır; statü artırmaz)
    if (om, dm) != (1.0, 1.0):
        for c in copies:
            c["off"], c["dfn"] = FJ._clip(c["off"] * om), FJ._clip(c["dfn"] * dm)
    for c in copies:
        for e in eff:
            if e["kind"] == "hurt" and e["cid"] == c["id"]:
                c["off"], c["dfn"] = FJ._clip(c["off"] * INJURY_PLAY_MULT), FJ._clip(c["dfn"] * INJURY_PLAY_MULT)
            elif e["kind"] == "ride":
                c["off"], c["dfn"] = FJ._clip(c["off"] * CHEM_RIDE_MULT), FJ._clip(c["dfn"] * CHEM_RIDE_MULT)
    return copies + [_card(U, st, i) for i in bid], sid, bid


def joker_status(U, st, me: int = 0) -> list:
    """Kadro tahtası için: sahip olunan jokerler + koşul durumu (aktif/pasif) — şu anki ilk 5 (ya da en iyi 5)."""
    ros = _cards(U, st, st["teams"][me]["roster"])
    top = ros[:STARTERS] if st["phase"] in ("regular", "playoffs") else ros[:STARTERS]
    out = []
    for j in _jokers(U, st, me):
        c = FJ.check(j, top) if len(top) >= STARTERS else {"active": False, "who": []}
        out.append(FJ.public(j, c["active"], c["who"]))
    return out


# ── Eylemler ─────────────────────────────────────────────────────────────────────
def act(U: Universe, st: dict, action: dict, me: int = 0) -> dict:
    """Tek giriş noktası (istemci yalnız niyet): draft_pick | set_roster | sim_block | series_tactic | next_season | joker/pazar/takas/karar eylemleri.
    `me`: eylemi yapan insan (tek insan: 0). Kayıtlı hamleye me yalnız 0 değilse yazılır (tek-insan replay'leri değişmez)."""
    if st["phase"] == "finished":
        raise FranchiseError("The run is over", "finished", ec="franchise.run_over")
    U = _scope(U, st)
    t = (action or {}).get("type")
    _ensure(st)
    if me not in _humans(st):
        raise FranchiseError("You are not in this league", "not_a_player", ec="franchise.not_in_league")
    snap = {k: v for k, v in action.items() if k in ("type", "id", "order", "tactic", "drop", "team", "give", "get", "to", "choice")}
    if me != 0:
        snap["me"] = me
    if t == "draft_pick":
        _draft_pick(U, st, action.get("id"), me)
    elif t == "set_roster":
        _set_roster(U, st, action.get("order"), me)
    elif t == "sim_block":
        sim_block(U, st)
    elif t == "series_tactic":
        series_tactic(U, st, action.get("tactic"), me)
    elif t == "next_season":
        _next_season(U, st)
    elif t == "joker_pick":
        _joker_pick(U, st, action, me)
    elif t == "joker_drop":
        _joker_drop(U, st, action, me)
    elif t == "market_buy":
        _market_buy(U, st, action, me)
    elif t == "trade_propose":
        _trade_propose(U, st, action, me)
    elif t == "trade_accept":
        _trade_answer(U, st, True, me)
    elif t == "trade_decline":
        _trade_answer(U, st, False, me)
    elif t == "decision_choose":
        _decision_choose(U, st, action, me)
    elif t == "htrade_propose":
        htrade_propose(U, st, action, me)
    elif t == "htrade_answer":
        htrade_answer(U, st, bool(action.get("accept")), me)
    elif t == "htrade_expire":                                              # L2 sürücüsü: 60 sn dolan açık insan teklifleri (replay'de de oynanır)
        htrade_expire(st)
    else:
        raise FranchiseError("Unknown action", "bad_action", ec="franchise.unknown_action")
    st["moves"].append(snap)
    return st


# ── R4: insanlar arası takas (lig) ─────────────────────────────────────────────────
HTRADE_SECONDS = 60          # lig sürücüsü teklifi bu süre sonunda düşürür (htrade_expire)


def htrade_propose(U, st, action, me: int = 0) -> None:
    """İnsan `me`, başka bir insana 1-1 takas önerir (veriyor `give`, istiyor `get`). Sezonda 1 takas jetonu (YZ takasıyla ortak); karşı taraf kabul/ret eder."""
    h = _H(st, me)
    to, give, get = action.get("to"), action.get("give"), action.get("get")
    if st["phase"] != "roster":
        raise FranchiseError("Trades happen before the season starts", "bad_phase", ec="franchise.trade_window")
    if to not in _humans(st) or to == me:
        raise FranchiseError("Pick another player", "bad_move", ec="franchise.pick_another_player")
    if h["trade"]["tokens"] < 1:
        raise FranchiseError("No trade token left this season", "no_token", ec="franchise.no_trade_token")
    if give not in st["teams"][me]["roster"] or get not in st["teams"][to]["roster"]:
        raise FranchiseError("Both players must be on their rosters", "bad_move", ec="franchise.trade_not_on_rosters")
    if any(o["status"] == "open" and o["from"] == me for o in st["htrades"]):
        raise FranchiseError("You already have an open offer", "bad_move", ec="franchise.open_offer_exists")
    h["trade"]["tokens"] -= 1
    st["htrades"].append({"id": len(st["htrades"]) + 1, "from": me, "to": to, "give": give, "get": get, "status": "open"})


def _htrade_cap_ok(U, st, a: int, give: str, b: int, get: str) -> bool:
    ra, rb = _cards(U, st, st["teams"][a]["roster"]), _cards(U, st, st["teams"][b]["roster"])
    cg, ct = _card(U, st, give), _card(U, st, get)
    sa, sb = _salary(ra), _salary(rb)
    na, nb = sa - cg["salary"] + ct["salary"], sb - ct["salary"] + cg["salary"]
    return not ((na > _cap(st) and na > sa) or (nb > _cap(st) and nb > sb))


def htrade_answer(U, st, accept: bool, me: int = 0) -> None:
    """Alıcı insan açık teklife cevap verir; kabulde iki kadro güncellenir (tavan iki tarafta kötüleşmez, kartlar hâlâ yerinde olmalı)."""
    o = next((x for x in st["htrades"] if x["status"] == "open" and x["to"] == me), None)
    if st["phase"] != "roster" or not o:
        raise FranchiseError("There is no offer for you", "bad_phase", ec="franchise.no_offer_for_you")
    if accept:
        ra, rb = st["teams"][o["from"]]["roster"], st["teams"][me]["roster"]
        if o["give"] not in ra or o["get"] not in rb or not _htrade_cap_ok(U, st, o["from"], o["give"], me, o["get"]):
            o["status"] = "void"
            raise FranchiseError("The trade is no longer possible", "over_cap", ec="franchise.trade_no_longer_possible")
        ra[ra.index(o["give"])] = o["get"]
        rb[rb.index(o["get"])] = o["give"]
        o["status"] = "accepted"
    else:
        o["status"] = "declined"


def auto_roster(U: Universe, st: dict, me: int = 0) -> list:
    """Süre dolunca/AI devralınca otomatik kadro: mevcut kartlardan değer sırasıyla açgözlü, tavan altında, beşli için kalan slotlara en ucuz payı bırakarak
    (≥5, ≤8); gerekirse en düşük değerliler bırakılır. Dönüş: set_roster `order` listesi (ilk 5 starter)."""
    cs = sorted(_cards(U, st, st["teams"][me]["roster"]), key=lambda c: (-value(c), c["id"]))
    cheap = sorted(c["salary"] for c in cs)
    out, spent = [], 0
    for c in cs:
        if len(out) == ROSTER:
            break
        need = max(0, STARTERS - len(out) - 1)
        if spent + c["salary"] + sum(cheap[:need]) <= _cap(st):
            out.append(c); spent += c["salary"]
    if len(out) < STARTERS:
        out = sorted(cs, key=lambda c: (c["salary"], c["id"]))[:STARTERS]
    return [c["id"] for c in sorted(out, key=lambda c: (-value(c), c["id"]))]


def htrade_expire(st: dict) -> int:
    """Süresi dolan (L2 sürücüsünün 60 sn'si) açık teklifleri düşürür; kaç teklif düştüğünü döner."""
    n = 0
    for o in st.get("htrades", []):
        if o["status"] == "open":
            o["status"] = "expired"
            n += 1
    return n


def _draft_pick(U, st, cid, me: int = 0) -> None:
    if st["phase"] != "draft":
        raise FranchiseError("Not the draft phase", "bad_phase", ec="franchise.not_draft_phase")
    if cid not in st["draft"]["ids"]:
        raise FranchiseError("Pick one of the three prospects", "bad_move", ec="franchise.pick_prospect")
    d = st["draft"]
    if d.get("seq"):                                                          # lig: yılan sırası
        if league_on_clock(st) != me:
            raise FranchiseError("It is not your turn to pick", "not_your_turn", ec="franchise.not_your_pick")
        if cid in {c for _, c in d["picks"]}:
            raise FranchiseError("That prospect is already taken", "bad_move", ec="franchise.prospect_taken")
        st["teams"][me]["roster"].append(cid)
        d["picks"].append((me, cid))
        if len(d["picks"]) >= len(d["seq"]):
            st["draft"] = None
            st["ready"] = []
            for m in _humans(st):
                _open_roster(U, st, m)
        return
    st["teams"][me]["roster"].append(cid)
    st["draft"] = None
    _open_roster(U, st, me)


def _set_roster(U, st, order, me: int = 0) -> None:
    h = _H(st, me)
    if st["phase"] != "roster":
        raise FranchiseError("Not the roster phase", "bad_phase", ec="franchise.not_roster_phase")
    if me in st.get("ready", []):
        raise FranchiseError("You are already ready", "already_ready", ec="franchise.already_ready")
    owned = st["teams"][me]["roster"]
    # 5–8 kart: en az bir beşli. Yaşlanmayla maaşlar artınca 8 kart tavana sığmayabilir; oyuncu daha az kartla devam edebilsin (kilitlenme yok).
    if (not isinstance(order, list) or not STARTERS <= len(order) <= ROSTER or len(set(order)) != len(order) or any(i not in owned for i in order)):
        raise FranchiseError(f"Keep {STARTERS}–{ROSTER} of your players (first {STARTERS} start)", "bad_roster", ec="franchise.keep_roster", params={"starters": STARTERS, "roster": ROSTER})
    cards = _cards(U, st, order)
    if _salary(cards) > _cap(st):
        raise FranchiseError(f"Over the salary cap (${_salary(cards)} / ${_cap(st)})", "over_cap", ec="franchise.roster_over_cap", params={"spent": _salary(cards), "cap": _cap(st)})
    st["teams"][me]["roster"] = list(order)
    st.setdefault("ready", [])
    if me not in st["ready"]:
        st["ready"].append(me)
    if all(m in st["ready"] for m in _humans(st)):                              # herkes hazır → sezon başlar
        st["phase"] = "regular"
        st["day"] = 0
        st["ready"] = []
        for m in _humans(st):
            hm = _H(st, m)
            hm["joker_offer"], hm["market"], hm["trade"] = None, None, {"tokens": 0, "offer": None}      # vitrin kaybolur; alınmayan joker teklifi düşer
            _schedule_decisions(st, m)


def _next_season(U, st) -> None:
    if st["phase"] != "season_end":
        raise FranchiseError("The season is not over", "bad_phase", ec="franchise.season_not_over")
    if st["season"] >= _total(st):
        st["phase"] = "finished"
        return
    st["prev_order"] = [t["i"] for t in sorted(st["teams"], key=lambda t: (t["w"], t["i"]))]        # kötüden iyiye (AI draft sırası)
    st["season"] += 1
    for t in st["teams"]:
        t["w"] = t["l"] = 0
    st["day"], st["playoffs"], st["season_end"] = 0, None, None
    for m in _humans(st):
        hm = _H(st, m)
        hm["block"], hm["pending"], hm["effects"], hm["decisions"] = [], None, [], []
    _open_draft(U, st)


# ── Replay (hile önleme / doğrulama) ──────────────────────────────────────────────
def replay(U: Universe, seed: str, moves: list, mode: str = "campaign", opts: Optional[dict] = None, humans: int = 1, total: Optional[int] = None) -> dict:
    st = new_run(U, seed, mode, opts, humans)
    if total:
        st["total"] = total                                                    # lig: 5 sezon (new_run varsayılanı kampanya 10)
    for m in moves:
        act(U, st, m, m.get("me", 0))
    return st


# ── Görünüm ──────────────────────────────────────────────────────────────────────
def view(U: Universe, st: dict, me: int = 0) -> dict:
    """İstemci görünümü: kendi kadro tam; AI takımları yalnız ad/rozet/güç özeti + standings; gelecek sezon kartı ve (bitene dek) tohum YOK."""
    U = _scope(U, st)
    h = _H(st, me)
    mt = st["teams"][me]
    ros = _cards(U, st, mt["roster"])
    power = _powers(U, st)
    stand = sorted(({"team": t["i"], "name": t["ident"]["name"], "short": t["ident"]["short"], "colors": t["ident"]["colors"], "badge": t["ident"]["badge"],
                     "w": t["w"], "l": t["l"], "rating": round(power[t["i"]], 1), "you": t["i"] == me} for t in st["teams"]),
                    key=lambda x: (-x["w"], -x["rating"]))
    out = {"phase": st["phase"], "season": st["season"], "seasons": _total(st), "score": h["score"], "cap": _cap(st), "mode": st.get("mode", "campaign"), "streak": h.get("streak", 0),
           "coach": (st.get("opts") or {}).get("coach"),
           "race_code": st.get("race"), "roster_size": ROSTER, "starters": STARTERS,
           "roster": ros, "salary": _salary(ros), "standings": stand, "day": st["day"], "games": GAMES, "history": h["history"], "block": h["block"]}
    if len(ros) >= STARTERS:
        top = ros[:STARTERS] if st["phase"] in ("regular", "playoffs") else best_five(ros)
        ls = M.lineup_strength(top)
        out["strength"] = {"lineup": [c["id"] for c in top], "mult": ls["mult"], "power": ls["power"], "affinity": ls["affinity"], "chem": ls["chem"],
                           "pillars": ls["pillars"], "pair_fit": M.pair_fit(top)}
    out["jokers"] = joker_status(U, st, me)
    out["joker_slots"] = FJ.MAX_JOKERS
    if h.get("joker_offer"):
        by = {j["id"]: j for j in catalog(U)}
        out["joker_offer"] = [FJ.public(by[i]) for i in h["joker_offer"]]
    if h.get("market"):
        out["market"] = {"cards": [_card(U, st, i) for i in h["market"]["ids"]], "bought": h["market"]["bought"]}
    tr = h.get("trade") or {"tokens": 0, "offer": None}
    out["trade"] = {"left": tr["tokens"], "no_offer": st.get("trade_note") == "no_offer" and not tr.get("offer"),
                    "offer": ({"team": tr["offer"]["team"], "give": _card(U, st, tr["offer"]["give"]), "get": _card(U, st, tr["offer"]["get"])} if tr.get("offer") else None)}
    if h.get("pending"):                                     # gizli süre (sakatlık N, uzama) ASLA çıkmaz
        p = h["pending"]
        pv = {"kind": p["kind"], "options": p["options"]}
        if p["kind"] == "injury":
            pv["card"] = _card(U, st, p["cid"])
        elif p["kind"] == "chem":
            pv["cards"] = [_card(U, st, i) for i in p["cids"]]
        else:
            pv.update({"team": p["team"], "give": _card(U, st, p["give"]), "get": _card(U, st, p["get"])})
        out["pending_decision"] = pv
    out["decisions_left"] = sum(1 for d in h.get("decisions", []) if not d["done"])
    out["effects"] = [{"kind": e["kind"], "cid": e["cid"]} for e in _active_effects(st, st["day"], me) if st["phase"] == "regular"]
    if st["phase"] == "draft" and st["draft"]:
        d = st["draft"]
        taken = {c for _, c in d["picks"]} if d.get("seq") else set()
        out["draft"] = {"candidates": [{"card": _card(U, st, i), "hint": d["hints"][i], "taken": i in taken} for i in d["ids"]],
                        "must_release": max(0, len(mt["roster"]) + (LEAGUE_ROUNDS if d.get("seq") else 1) - ROSTER)}
        if d.get("seq"):                                                                  # lig: yılan sırası (herkese açık; kimin ne seçeceği gizli değil)
            clock = league_on_clock(st)
            out["draft"]["league"] = {"on_clock": clock, "your_turn": clock == me, "seq": d["seq"], "picks": [{"team": m, "card": _card(U, st, c)} for m, c in d["picks"]],
                                      "remaining": len(d["seq"]) - len(d["picks"])}
    if st["playoffs"]:
        po = st["playoffs"]
        hm = po["hs"][str(me)]
        out["playoffs"] = {"round": po["round"], "user_in": hm["in"], "out": bool(hm["out"] and hm["in"]), "bracket": po["bracket"], "seeds": po["seeds"],
                           "tactic_sent": str(me) in po["tactics"], "waiting_for": sum(1 for m in _humans(st) if po["hs"][str(m)]["in"] and not po["hs"][str(m)]["out"] and str(m) not in po["tactics"]),
                           "rounds": [{"round": r["round"], "series": [{k: v for k, v in s.items() if k != "games"} | ({"games": s["games"]} if s.get("user") else {})
                                                                     for s in r["series"]]} for r in po["rounds"]]}
    if st["phase"] == "season_end" and st["season_end"]:
        out["season_end"] = {k: v2 for k, v2 in st["season_end"].items() if k != "by"}
        if me != 0:
            out["season_end"]["aging"] = st["season_end"].get("by", {}).get(str(me), [])
        hist = h["history"][-1] if h["history"] else None
        if hist and hist.get("all_league"):                            # ödül kartları (önceki sezon kartları evrende durur)
            out["season_end"]["awards"] = {"mvp": _card(U, st, hist["mvp"]["id"]) if hist.get("mvp") else None, "mvp_you": hist.get("mvp_you", False),
                                           "all_league": [_card(U, st, i) for i in hist["all_league"]], "all_league_you": hist.get("all_league_you", 0),
                                           "streak": hist.get("streak", 0), "title": hist["title"]}
    if len(_humans(st)) > 1:                                              # lig: kimler var + hazır durumu; yalnız KENDİ teklifleri/seçimleri tam görünür
        out["league"] = {"you": me, "humans": [{"team": m, "name": st["teams"][m]["ident"]["name"], "ready": m in st.get("ready", [])} for m in _humans(st)],
                         "htrades": [{"id": o["id"], "from": o["from"], "to": o["to"], "status": o["status"], "give": _card(U, st, o["give"]), "get": _card(U, st, o["get"])}
                                     for o in st.get("htrades", []) if me in (o["from"], o["to"]) and o["status"] == "open"],
                         "rosters": ({str(m): _cards(U, st, st["teams"][m]["roster"]) for m in _humans(st) if m != me} if st["phase"] == "roster" else {}),
                         "ranking": sorted(({"team": m, "name": st["teams"][m]["ident"]["name"], "score": _H(st, m)["score"]} for m in _humans(st)), key=lambda x: -x["score"])}
    if st["phase"] == "finished" and st.get("mode") != "daily":        # günlük tohum gün bitene dek hiçbir yanıtta yok
        out["seed"] = st["seed"]
    return out


def strength_of(U: Universe, st: dict, ids: list, me: int = 0) -> dict:
    """Kadro tahtası önizlemesi: seçilen beşlinin gücü (+ pair_fit). Kartlar koşunun KENDİ kartlarından çözülür (eğri/projeksiyon dahil)."""
    U = _scope(U, st)
    owned = set(st["teams"][me]["roster"])
    if not isinstance(ids, list) or len(ids) != STARTERS or len(set(ids)) != STARTERS or any(i not in owned for i in ids):
        raise FranchiseError(f"Pick {STARTERS} of your players", "bad_roster", ec="franchise.pick_starters", params={"starters": STARTERS})
    cs = _cards(U, st, ids)
    ls = M.lineup_strength(cs)
    return {"lineup": ids, "strength": {k: ls[k] for k in ("power", "affinity", "chem", "mult", "pillars")}, "pair_fit": M.pair_fit(cs)}


# ── Kalibrasyon ölçümü ───────────────────────────────────────────────────────────
def calibrate(U: Universe, n: int = 200, seed: str = "cal") -> dict:
    """Hızlı modelin SCALE'ini gerçek motora uydurur: rastgele takım çiftleri için güç farkı + gerçek motor kazananı → lojistik en-büyük-olabilirlik
    (SCALE taraması) + güç-farkı kutularında gözlenen kazanma oranı. Döner: {best_scale, nll, bins:[(diff_orta, n, gözlenen, model)]}."""
    st = new_run(U, seed)
    rows = []
    for k in range(n):
        a, b = rng(seed, "pair", k).sample(range(TEAMS), 2)
        ca, cb = _cards(U, st, st["teams"][a]["roster"]), _cards(U, st, st["teams"][b]["roster"])
        ra, rb = team_power(ca), team_power(cb)
        res = play_game(ca, cb, f"{seed}:{k}", mine=0, starters=[c["id"] for c in best_five(ca)], bench=[c["id"] for c in ca if c not in best_five(ca)])
        rows.append((ra - rb, res["winner"] == 0))
    def nll(s):
        return -sum(math.log(max(1e-9, p_win(d, 0, s) if w else 1 - p_win(d, 0, s))) for d, w in rows)
    scales = [x / 2 for x in range(2, 41)]
    best = min(scales, key=nll)
    rows.sort()
    bins = []
    for k in range(0, len(rows), max(1, len(rows) // 5)):
        ch = rows[k:k + max(1, len(rows) // 5)]
        d = sum(x[0] for x in ch) / len(ch)
        bins.append((round(d, 1), len(ch), round(sum(x[1] for x in ch) / len(ch), 3), round(p_win(d, 0, SCALE), 3)))
    return {"best_scale": best, "nll": round(nll(best), 1), "nll_const": round(nll(SCALE), 1), "bins": bins}


def calibrate_home(U: Universe, n: int = 400, seed: str = "calhome") -> dict:
    """HOME_EDGE'i gerçek motordaki HOME_MULT etkisine uydurur: aynı tohumlu çiftlerde A tarafına (ev sahibi) starter ×(1+HOME_MULT) verip/vermeden
    A'nın kazanma oranları → edge = SCALE·(logit(p_home) − logit(p_plain)). Döner {p_plain, p_home, edge, n}."""
    st = new_run(U, seed)
    w_plain = w_home = 0
    for k in range(n):
        a, b = rng(seed, "pair", k).sample(range(TEAMS), 2)
        ca, cb = _cards(U, st, st["teams"][a]["roster"]), _cards(U, st, st["teams"][b]["roster"])
        sa = [c["id"] for c in best_five(ca)]
        ba = [c["id"] for c in ca if c["id"] not in sa]
        home = [dict(c, off=FJ._clip(c["off"] * (1 + HOME_MULT)), dfn=FJ._clip(c["dfn"] * (1 + HOME_MULT))) if c["id"] in sa else c for c in ca]
        w_plain += play_game(ca, cb, f"{seed}:{k}", mine=0, starters=sa, bench=ba)["winner"] == 0
        w_home += play_game(home, cb, f"{seed}:{k}", mine=0, starters=sa, bench=ba)["winner"] == 0
    lg = lambda p: math.log(max(1e-3, min(1 - 1e-3, p)) / (1 - max(1e-3, min(1 - 1e-3, p))))
    pp, ph = w_plain / n, w_home / n
    return {"p_plain": round(pp, 3), "p_home": round(ph, 3), "edge": round(SCALE * (lg(ph) - lg(pp)), 2), "n": n}
