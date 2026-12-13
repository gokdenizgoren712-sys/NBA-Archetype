# -*- coding: utf-8 -*-
"""Big Games kart üretici (G0a): skor tablosundan oyuncu-sezon kartı.

İlke: HİÇBİR değer elle yazılmaz — statüler, nadirlik ve maaş sezon-içi persantilden, uyum öneli
`config.roles.AFFINITY_MATRIX`'ten gelir. Elle yazılan tek şey ölçek sabitleridir (aşağıda, tek yerde).

Kaynak:
  • Modern  : `{sezon}__player_scores.parquet` (OBPM/DBPM + 13 modifier var). Güncel sezon dosyası volume'dan
              (api/season_data) çözülür.
  • Tarihsel: `historical__labeled.parquet` (OBPM/DBPM ve modifier YOK, 1983-84..). Modern dosyası olmayan sezonlarda.
              Bu kartlarda HÜC/SAV tek BPM'den türetilir ve `estimated=True`, rozet yok.
Havuz: sezon-göreli — GP >= POOL_GP_FRAC × o sezonun max GP'si (sabit GP eşiği yok). Persantiller bu havuz içinde.
"""

from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.roles import AFFINITY_MATRIX  # noqa: E402
from config.signatures import COMPONENT_SIGNATURES  # noqa: E402

# ── Ölçek sabitleri (tek yer) ───────────────────────────────────────────────────
POOL_GP_FRAC = 0.30                     # havuz: GP >= 0.30 × sezon max GP
HIST_FILE = "historical__labeled.parquet"
SALARY_REF_SEASON = "2025-26"           # maaş eğrisi bu sezonun overall dağılımına kalibre (dönemler arası tutarlı)
BADGE_FALLBACK_PCT = 0.85               # modifier eşiği signatures'ta yoksa sezon-içi pct bu değer
UNRATED_PCT_CAP = 0.79                  # overall_score'u olmayan oyuncu (örneklem az) en çok "rotation" üst sınırı

# Nadirlik: (ad, overall persantil alt sınırı, statü tavanı, rozet limiti). Büyükten küçüğe sıralı.
RARITIES = (
    ("legend", 0.99, 99, 2),
    ("star", 0.95, 96, 2),
    ("starter", 0.80, 92, 2),
    ("rotation", 0.50, 86, 1),
    ("bench", 0.0, 78, 0),
)
RARITY_NAMES = tuple(r[0] for r in RARITIES)

NOUNS = ["Engine", "Ecosystem", "Hub", "Connector", "Creator", "Anchor",
         "Spacer", "Finisher", "Force", "Initiator", "Stopper", "Rim Runner"]
OFF_NOUNS = ["Engine", "Initiator", "Creator", "Hub", "Finisher", "Rim Runner", "Spacer", "Force", "Ecosystem"]
DEF_NOUNS = ["Anchor", "Stopper", "Connector"]
CLASS_GROUPS = {
    "carrier": ("Engine", "Initiator", "Creator", "Hub"),
    "finisher": ("Finisher", "Rim Runner", "Spacer", "Force"),
    "defense": ("Anchor", "Stopper", "Connector"),
    "system": ("Ecosystem",),
}
_GROUP_OF = {n: g for g, ns in CLASS_GROUPS.items() for n in ns}
MODIFIERS = [k for k, v in COMPONENT_SIGNATURES.items() if v.get("type") == "modifier"]
_POSITIONS = ("PG", "SG", "SF", "PF", "C")
# Pozisyonu boş tarihsel satırlar için son çare (yalnız etiket; kart değerini etkilemez).
_POS_FALLBACK = {"Engine": "PG", "Initiator": "PG", "Creator": "SG", "Hub": "SF", "Spacer": "SG", "Finisher": "SF",
                 "Force": "PF", "Ecosystem": "SF", "Connector": "SF", "Stopper": "SF", "Anchor": "C", "Rim Runner": "C"}


def archetype_slug(arch: str | None) -> str | None:
    """Ön yüzdeki /archetypes/<slug>.png ile aynı kural (PlayerCard.jsx ARCH_SLUG): küçük harf, boşluk → tire."""
    return arch.lower().replace(" ", "-") if arch in NOUNS else None


# ── Saf yardımcılar ──────────────────────────────────────────────────────────────

def pct(s: pd.Series) -> pd.Series:
    """Havuz-içi persantil 0..1 (ortalama sıra; en düşük 0, en yüksek 1). NaN → NaN."""
    n = int(s.notna().sum())
    if n <= 1:
        return s.where(s.isna(), 0.5)
    return (s.rank(method="average") - 1) / (n - 1)


def stat_of(p: float, cap: int) -> int:
    """Persantil → 1..99 statü, nadirlik tavanına kırpılmış."""
    return int(min(cap, 1 + round(98 * float(np.clip(p, 0.0, 1.0)))))


def rarity_of(p: float) -> tuple:
    for r in RARITIES:
        if p >= r[1]:
            return r
    return RARITIES[-1]


def cost_of_overall(o: float) -> int:
    """salary.js `costOf`'un aynı eğrisi (Python'a taşındı). `applyTeamPricing` taşınmadı."""
    if not o or o <= 0.28:
        return 4
    t = min(1.0, (o - 0.28) / 0.52)
    return max(4, int(round(30 * t ** 1.7)))


@lru_cache(maxsize=1)
def _salary_ref() -> np.ndarray:
    """Maaş kalibrasyonu: referans sezonun (sabit) havuzdaki overall dağılımı, sıralı."""
    try:
        df = _read_modern(SALARY_REF_SEASON)
    except Exception:
        df = None
    if df is not None:
        df = df[df["GP"] >= POOL_GP_FRAC * df["GP"].max()]   # kartlarla aynı havuz
    if df is None or df["overall_score"].notna().sum() < 10:
        return np.array([0.28, 0.45, 0.8])   # veri yoksa (temiz kurulum) eğri uçlarını kapsayan nötr referans
    return np.sort(df["overall_score"].dropna().to_numpy(dtype=float))


# Düello/Roguelike maaş çapaları (overall persantili → maaş). salary.js costOf eğrisi 2025-26'da kartların ~%60'ını
# taban maaşa (4) yığıyor; deste maaş tavanı altında Efsane kartları kalan 9 slotu "bedava" iyi kartlarla
# doldurabiliyordu (G0c: sinerji-kör Efsane destesi uyumlu Rotasyon destesini %99 yeniyordu, hedef ≤%65).
# Uçlar costOf ile aynı (4..30); aralar nadirlik bantlarını fiyatlar. Denge testi (-m balance) ölçer.
SALARY_OVR_W = 0.5          # maaş = bu ağırlıkla overall pct + kalanı oyun-içi değer pct
SALARY_VAL_OFF_W = 0.5      # oyun-içi değer = bu ağırlıkla HÜC pct + kalanı SAV pct
SALARY_ANCHORS = ((0.0, 4.0), (0.50, 6.0), (0.80, 11.0), (0.95, 19.0), (0.99, 27.0), (1.0, 30.0))


def salary_for(overall_pct: float) -> int:
    """overall persantili → maaş (SALARY_ANCHORS doğrusal ara değer). Persantilde monoton, dönemden bağımsız."""
    xs, ys = zip(*SALARY_ANCHORS)
    return int(round(float(np.interp(float(np.clip(overall_pct, 0.0, 1.0)), xs, ys))))


def _chem_raw(row_scores: dict) -> float:
    """En iyi 3 noun (skor-ağırlıklı): her birinin AFFINITY_MATRIX satırındaki en yüksek 3 değerin ortalaması."""
    top = sorted(NOUNS, key=lambda n: -row_scores[n])[:3]
    w = np.array([max(row_scores[n], 1e-6) for n in top])
    v = np.array([np.sort(AFFINITY_MATRIX.loc[n].to_numpy(dtype=float))[-3:].mean() for n in top])
    return float((w * v).sum() / w.sum())


# ── Tarihsel OBPM/DBPM ayrımı ───────────────────────────────────────────────────
# historical__labeled yalnız BPM taşır; HÜC ve SAV ikisi de BPM'den gelince statüler %85 korelasyonlu oluyordu
# (modern %28–39) → tarihsel "iki yönlü" kartlar destelerde dengeyi bozuyordu (G0c). Çözüm: OBPM'i modern sezonlardan
# öğrenilen doğrusal modelle tahmin et (BPM + 36 dakikalık kutu istatistikleri; R²≈0.94), DBPM = BPM − OBPM.
_OBPM_FEATS = ("PTS", "AST", "REB", "STL", "BLK", "FGA", "FG3A", "FTA")


def _obpm_X(df: pd.DataFrame) -> np.ndarray:
    m = pd.to_numeric(df["MIN"], errors="coerce").clip(lower=1).fillna(1)
    cols = [pd.to_numeric(df["BPM"], errors="coerce").fillna(0)]
    cols += [pd.to_numeric(df.get(c, 0), errors="coerce").fillna(0) / m * 36 for c in _OBPM_FEATS]
    cols += [pd.to_numeric(df.get("FG_PCT", 0.45), errors="coerce").fillna(0.45), np.ones(len(df))]
    return np.column_stack(cols)


@lru_cache(maxsize=1)
def _obpm_coef() -> np.ndarray | None:
    """Modern sezonlardan (OBPM/DBPM gerçek) OBPM ~ BPM + kutu istatistikleri en küçük kareler katsayıları."""
    from api import season_data
    frames = []
    for s in season_data.scored_seasons():
        try:
            d = _read_modern(s)
        except Exception:
            d = None
        if d is not None and {"OBPM", "BPM", "MIN"} <= set(d.columns):
            frames.append(d)
    if not frames:
        return None
    d = pd.concat(frames)
    d = d[d["OBPM"].notna() & d["BPM"].notna() & (pd.to_numeric(d["MIN"], errors="coerce") > 5)]
    if len(d) < 200:
        return None
    coef, *_ = np.linalg.lstsq(_obpm_X(d), d["OBPM"].to_numpy(dtype=float), rcond=None)
    return coef


def split_bpm(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Tarihsel satırlar için (OBPM, DBPM) tahmini. Model yoksa (temiz kurulum) ikisi de BPM."""
    bpm = pd.to_numeric(df.get("BPM"), errors="coerce")
    coef = _obpm_coef()
    if coef is None or bpm.isna().all() or "MIN" not in df:
        return bpm, bpm
    ob = pd.Series(_obpm_X(df) @ coef, index=df.index).where(bpm.notna())
    return ob, bpm - ob


# ── Okuma ────────────────────────────────────────────────────────────────────────

def _read_modern(season: str) -> pd.DataFrame | None:
    from api import season_data
    p = season_data.season_file(season, "player_scores")
    return pd.read_parquet(p) if p.exists() else None


def _read_hist(season: str) -> pd.DataFrame | None:
    from api import season_data
    p = season_data.path(HIST_FILE)
    if not p.exists():
        return None
    h = pd.read_parquet(p)
    h = h[h["SEASON"] == season]
    return h if len(h) else None


def _src_path(season: str) -> Path | None:
    from api import season_data
    p = season_data.season_file(season, "player_scores")
    if p.exists():
        return p
    h = season_data.path(HIST_FILE)
    return h if h.exists() else None


def seasons_available() -> list[str]:
    """Kart üretilebilen sezonlar, en yeniden eskiye (modern ∪ tarihsel)."""
    from api import season_data
    out = set(season_data.scored_seasons())
    hp = season_data.path(HIST_FILE)
    if hp.exists():
        out |= set(pd.read_parquet(hp, columns=["SEASON"])["SEASON"].dropna().unique())
    return sorted(out, reverse=True)


# ── Üretim ───────────────────────────────────────────────────────────────────────

def make_cards(df: pd.DataFrame, season: str, historical: bool) -> list[dict]:
    """Ham sezon tablosu → kart listesi (saf fonksiyon; testler sentetik tabloyla çağırır)."""
    df = df.copy()
    if historical:
        # Takas edilen oyuncu aynı sezonda birden çok satır: en çok maç oynadığı satır kalır.
        df = df.sort_values("GP", ascending=False).drop_duplicates("PLAYER_ID")
        for n in NOUNS:  # tarihsel dosyada score_ sütunu persantil benzeri 0..1
            if f"score_{n}" not in df:
                df[f"score_{n}"] = np.nan
    df = df[df["GP"] >= POOL_GP_FRAC * df["GP"].max()].reset_index(drop=True)
    if df.empty:
        return []
    for n in NOUNS:
        df[f"score_{n}"] = pd.to_numeric(df[f"score_{n}"], errors="coerce").fillna(0.0)

    nouns_m = df[[f"score_{n}" for n in NOUNS]]
    off_noun = df[[f"score_{n}" for n in OFF_NOUNS]].apply(lambda r: np.sort(r.to_numpy())[-2:].mean(), axis=1)
    def_noun = df[[f"score_{n}" for n in DEF_NOUNS]].max(axis=1)
    chem_raw = nouns_m.apply(lambda r: _chem_raw({n: r[f"score_{n}"] for n in NOUNS}), axis=1)

    if historical:
        obpm, dbpm = split_bpm(df)
    else:
        obpm = pd.to_numeric(df["OBPM"], errors="coerce")
        dbpm = pd.to_numeric(df["DBPM"], errors="coerce")
        bpm = pd.to_numeric(df.get("BPM", (obpm + dbpm)), errors="coerce")

    p_off_n, p_def_n, p_chem = pct(off_noun), pct(def_noun), pct(chem_raw)
    p_obpm, p_dbpm = pct(obpm), pct(dbpm)
    # BPM'i olmayan (ör. 1983-89) satırda yalnız noun terimi kullanılır.
    p_off = (0.5 * p_obpm + 0.5 * p_off_n).where(p_obpm.notna(), p_off_n)
    p_def = (0.5 * p_dbpm + 0.5 * p_def_n).where(p_dbpm.notna(), p_def_n)

    # Nadirlik girdisi: overall_score persantili. Örneklemi az olduğu için overall'ı olmayan oyuncuya
    # BPM+noun bileşiğinin quantile eşlemesi verilir ve en çok UNRATED_PCT_CAP'e kırpılır (legend/star olamaz).
    ovr = pd.to_numeric(df["overall_score"], errors="coerce")
    known = np.sort(ovr.dropna().to_numpy(dtype=float))
    comp = pct((p_off + p_def) / 2)
    if len(known) >= 5:
        proxy = pd.Series(np.quantile(known, comp.fillna(0.0).clip(0, 1)), index=df.index)
        ovr_f = ovr.where(ovr.notna(), np.minimum(proxy, np.quantile(known, UNRATED_PCT_CAP)))
    else:
        ovr_f = comp  # örneklem çok küçük: bileşik persantili kullan
    p_ovr = pct(ovr_f)

    # Maaş girdisi: overall persantili ile oyun-içi değerin (HÜC+SAV) persantili harmanı. Salt overall'dan fiyatlanınca
    # bazı arketipler (ör. Initiator) oyunda değerinin üstünde, bazıları altında fiyatlanıyor ve sınıf dengesi
    # kayıyordu (G0c). Nadirlik yine yalnız overall'dan.
    p_val = pct(SALARY_VAL_OFF_W * p_off.fillna(0) + (1 - SALARY_VAL_OFF_W) * p_def.fillna(0))
    p_sal = SALARY_OVR_W * p_ovr + (1 - SALARY_OVR_W) * p_val

    mod_cols = [m for m in MODIFIERS if f"score_{m}" in df] if not historical else []
    mod_pct = {m: pct(pd.to_numeric(df[f"score_{m}"], errors="coerce")) for m in mod_cols}

    cards = []
    for i, r in df.iterrows():
        rar = rarity_of(float(p_ovr[i]))
        rname, _, cap, nbadge = rar
        arch = r.get("primary_arch")
        if not isinstance(arch, str) or arch not in NOUNS:
            arch = max(NOUNS, key=lambda n: r[f"score_{n}"])
        pos = r.get("POSITION")
        pos = pos if pos in _POSITIONS else _POS_FALLBACK.get(arch, "SF")

        badges = []
        for m in mod_cols:
            s = pd.to_numeric(r.get(f"score_{m}"), errors="coerce")
            if pd.isna(s):
                continue
            thr = COMPONENT_SIGNATURES[m].get("percentile_threshold")
            active = s >= thr if thr is not None else mod_pct[m][i] >= BADGE_FALLBACK_PCT
            if active:
                badges.append({"name": m, "power": stat_of(mod_pct[m][i], 99)})
        badges = sorted(badges, key=lambda b: -b["power"])[:nbadge]

        age = r.get("AGE")
        cards.append({
            "id": f"{int(r['PLAYER_ID'])}:{season}",
            "player_id": int(r["PLAYER_ID"]),
            # Ham skorlar 0..1 (NaN → 0): 12 noun + (modern) modifier'lar; maç motoru `score_<X>` anahtarına çevirir.
            "scores": {k: round(float(np.nan_to_num(pd.to_numeric(r.get(f"score_{k}"), errors="coerce"))), 4)
                       for k in NOUNS + mod_cols},
            "name": r["PLAYER_NAME"],
            "season": season,
            "age": None if age is None or pd.isna(age) else int(round(float(age))),
            "position": pos,
            "team": r.get("TEAM_ABBREVIATION") or None,   # yalnız kısaltma; oyun arayüzünde gösterilmez
            "primary_arch": arch,
            "class_group": _GROUP_OF[arch],
            "image": archetype_slug(arch),
            "off": stat_of(p_off[i], cap),
            "dfn": stat_of(p_def[i], cap),
            "chem": stat_of(p_chem[i], cap),
            "rarity": rname,
            "overall_pct": round(float(p_ovr[i]), 4),
            "badges": badges,
            "salary": salary_for(float(p_sal[i])),
            "estimated": bool(historical),
        })
    cards.sort(key=lambda c: (-c["overall_pct"], c["name"]))
    return cards


@lru_cache(maxsize=64)
def _build(season: str, stamp: float) -> tuple:
    mod = _read_modern(season)
    if mod is not None:
        return tuple(make_cards(mod, season, historical=False))
    hist = _read_hist(season)
    return tuple(make_cards(hist, season, historical=True)) if hist is not None else ()


def build_cards(season: str) -> list[dict]:
    """Sezonun kart listesi (overall persantiline göre azalan). Bilinmeyen sezon → []. Dosya değişince önbellek yenilenir."""
    p = _src_path(season)
    stamp = p.stat().st_mtime if p else 0.0
    return [{**c, "badges": [dict(b) for b in c["badges"]]} for c in _build(season, stamp)]


def card_by_id(card_id: str) -> dict | None:
    """`{PLAYER_ID}:{sezon}` → kart ya da None."""
    pid, _, season = (card_id or "").partition(":")
    if not pid or not season:
        return None
    return next((c for c in build_cards(season) if c["id"] == card_id), None)
