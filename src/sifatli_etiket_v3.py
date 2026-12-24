# -*- coding: utf-8 -*-
"""Sıfatlı etiket SÜRÜM 3 (YALNIZ RAPOR; canlıya hiçbir şey bağlı değil, tanım/eşik/formül/config DEĞİŞMEZ).
1983-84…2012-13 için: canlı tarihsel `primary_arch` (historical__labeled.parquet) aynen İSİM; SIFAT = yalnız o dönemde ELDE OLAN metriklerle yeniden skorlanmış
özellikler (imzanın eşiği aynen), v2 kuralları (tek sıfat, BAN, histerezis, Ecosystem A, All-Around yok). Özellik başına kabul: 2013-14…2025-26'da aynı oyuncuyu
kısıtlı metriklerle skorla → tam skorun aktif kararıyla karşılaştır; KESİNLİK ≥ .80 + veri kapsamı kapısı; geçemeyen özellik o dönemde sıfat olmaz."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "config")]
from src import sifatli_etiket as se                                              # noqa: E402
from engine import compute_percentiles, score_component                          # noqa: E402
from signatures import COMPONENT_SIGNATURES as CS                                # noqa: E402

DATA = se.DATA
MODS, THR, NOUNS = se.MODS, se.THR, se.NOUNS
# 2013+ skor tablosu ile tarihsel tablonun ORTAK ham sütunları (doğrulamada iki tarafta da olan metrikler). TOV 2013+ tablosunda yok → AST_TO/TOV dışarıda.
R1_METRICS = ["PTS", "REB", "AST", "STL", "BLK", "FGA", "FG_PCT", "FG3A", "FG3_PCT", "FTA", "FT_RATE"]       # v3 (ilk sürüm): yalnız ham sütunlar
DERIVED = ["FGM", "FG3M", "FTM", "TS_PCT", "PCT_PTS_3PT", "USG_PCT", "AST_PCT"]                          # v3.1: ham sütunlardan TÜRETİLEN (aşağıda derive())
R_METRICS = R1_METRICS + DERIVED
H_METRICS = R_METRICS + ["TOV", "AST_TO"]                                         # tarihsel tabloda ayrıca var (TOV)
POS_PENALTY = 0.30                                                                 # src/score_compat.py'deki yerel sabit (fonksiyon içi; import edilemez) — aynı değer
STRETCH_MASK = True                                                                # Stretch: canlı kuraldaki PF/C pozisyon maskesi (POS_PENALTY) kısıtlı skorda da uygulanır
PRECISION_MIN = 0.80
COVERAGE_MIN = 0.85                                                               # era havuzunda her kullanılan metriğin dolu payı
OLD_SEASONS = (None, "2012-13")
ERA1 = ("1983-84", "1995-96")
ERA2 = ("1996-97", "2012-13")
NEW_FIRST, FULL_LAST = "2013-14", "2025-26"
EXCLUDED_ALWAYS = {"All-Around"}                                                  # v2 kararı: sıfat olarak yok


def era_of(s: str) -> str:
    return "1983-95" if s <= ERA1[1] else ("1996-2012" if s <= ERA2[1] else "2013+")


def weight_share(m: str, metrics: list[str]) -> float:
    sig = CS[m]["metrics"]
    if CS[m].get("mode") == "min":
        return sum(1 for k in sig if k in metrics) / len(sig)
    tot = sum(v["w"] for v in sig.values())
    return sum(v["w"] for k, v in sig.items() if k in metrics) / tot


_MULTI = ("TM", "TOT")


def derive(d: pd.DataFrame) -> pd.DataFrame:
    """Ham sütunlardan (PTS, FGA, FG_PCT, FG3A, FG3_PCT, FTA, MIN, AST, GP, TEAM) türetilen metrikler; HER ZAMAN türetilmişi yazar (2013+ tablosundaki gerçek
    USG/TS/FGM'nin üstüne bile) → doğrulama ile eski sezon aynı tanımı kullanır. FG3 ailesi: boş = 0 deneme. USG/AST_PCT takım toplamlarıyla (TOV YOK: 2013+ tablosunda yok)."""
    d = d.copy()
    fga = pd.to_numeric(d["FGA"], errors="coerce"); fta = pd.to_numeric(d["FTA"], errors="coerce"); pts = pd.to_numeric(d["PTS"], errors="coerce")
    mn = pd.to_numeric(d["MIN"], errors="coerce"); gp = pd.to_numeric(d["GP"], errors="coerce"); ast = pd.to_numeric(d["AST"], errors="coerce")
    d["FG3A"] = pd.to_numeric(d["FG3A"], errors="coerce").fillna(0)
    d["FG3_PCT"] = pd.to_numeric(d["FG3_PCT"], errors="coerce").fillna(0)
    fgm = fga * pd.to_numeric(d["FG_PCT"], errors="coerce")
    fg3m = d["FG3A"] * d["FG3_PCT"]
    d["FGM"], d["FG3M"] = fgm, fg3m
    d["FTM"] = (pts - 2 * fgm - fg3m).clip(lower=0)
    d["TS_PCT"] = pts / (2 * (fga + 0.44 * fta)).replace(0, np.nan)
    d["PCT_PTS_3PT"] = 3 * fg3m / pts.replace(0, np.nan)
    team = d["TEAM_ABBREVIATION"].astype(str)
    real = ~team.str.contains("|".join(_MULTI)) & (team != "")
    poss_t = (fga + 0.44 * fta) * gp
    fgm_t = fgm * gp
    tg = gp.where(real).groupby(team).transform("max")
    tm_poss = poss_t.where(real).groupby(team).transform("sum") / tg
    tm_fgm = fgm_t.where(real).groupby(team).transform("sum") / tg
    tm_poss = tm_poss.fillna(tm_poss.mean()); tm_fgm = tm_fgm.fillna(tm_fgm.mean())      # çok takımlı satır: lig ortalaması takım
    d["USG_PCT"] = 100 * (fga + 0.44 * fta) * 48 / (mn.replace(0, np.nan) * tm_poss)
    den = (mn / 48) * tm_fgm - fgm
    d["AST_PCT"] = 100 * ast / den.where(den > 1e-6)
    return d


def restricted_scores(d: pd.DataFrame, metrics: list[str] | None = None, derived: bool = True, mask: bool | None = None) -> pd.DataFrame:
    """Kısıtlı metriklerle modifier skorları; motorun kendi fonksiyonları (persantil tablo içi, eksik metrik düşer, ağırlık yeniden normalize).
    metrics/derived/mask: v3 (ilk) ↔ v3.1 karşılaştırması için ayarlanabilir; varsayılan = v3.1."""
    metrics = R_METRICS if metrics is None else metrics
    mask = STRETCH_MASK if mask is None else mask
    d = d.reset_index(drop=True).copy()
    if derived:
        d = derive(d)
    if "FT_RATE" not in d.columns and {"FTA", "FGA"} <= set(d.columns):
        d["FT_RATE"] = (d["FTA"] / d["FGA"].replace(0, np.nan)).fillna(0)
    sigset = {m: {**CS[m], "metrics": {k: v for k, v in CS[m]["metrics"].items() if k in metrics}} for m in MODS}
    pct = compute_percentiles(d, sorted({k for m in MODS for k in sigset[m]["metrics"]}))
    out = pd.DataFrame(index=d.index)
    for m in MODS:
        out[f"score_{m}"] = score_component(pct, m, sigset) if sigset[m]["metrics"] else np.nan
    if mask and "POSITION" in d.columns:
        from signatures import MODIFIER_POSITION_MASK
        for m, allowed in MODIFIER_POSITION_MASK.items():
            bad = ~d["POSITION"].astype(str).str.upper().isin(allowed)
            out.loc[bad, f"score_{m}"] = (out.loc[bad, f"score_{m}"] * POS_PENALTY).round(3)
    return out


def with_scores(d: pd.DataFrame, rs: pd.DataFrame, accepted: set) -> pd.DataFrame:
    """Etiketlemek için çerçeve: skor sütunları kısıtlı skorla değişir; kabul edilmeyen özellik NaN (sıfat olamaz)."""
    x = d.reset_index(drop=True).copy()
    for m in MODS:
        x[f"score_{m}"] = rs[f"score_{m}"] if m in accepted else np.nan
    if "estimated_modifiers" in x.columns:
        x["estimated_modifiers"] = [[] for _ in range(len(x))]
    return x


# ── veri ────────────────────────────────────────────────────────────────────

def load_old() -> dict[str, pd.DataFrame]:
    h = pd.read_parquet(DATA / "historical__labeled.parquet")
    keep = ["PLAYER_ID", "PLAYER_NAME", "TEAM_ABBREVIATION", "POSITION", "GP", "MIN", "primary_arch", "overall_score", "BPM", "PTS", "REB", "AST", "STL", "BLK", "FGA", "FG_PCT", "FG3A", "FG3_PCT", "FTA", "TOV"]
    out = {}
    for s, g in h[h["SEASON"] <= ERA2[1]].groupby("SEASON"):
        g = g[keep].reset_index(drop=True)
        g["FT_RATE"] = (g["FTA"] / g["FGA"].replace(0, np.nan)).fillna(0)
        out[s] = derive(g)
    return out


# ── 1) doğrulama: kısıtlı skor ↔ tam skor (2013-14…2025-26) ─────────────────

def validate(new: dict[str, pd.DataFrame], metrics: list[str] | None = None, derived: bool = True, mask: bool | None = None) -> pd.DataFrame:
    metrics = R_METRICS if metrics is None else metrics
    rows = []
    for m in MODS:
        if m in EXCLUDED_ALWAYS or weight_share(m, metrics) == 0:
            continue
        tp = ro = fo = 0
        per = []
        for s, d in new.items():
            if s > FULL_LAST or "PTS" not in d.columns:
                continue
            d = d.reset_index(drop=True); pm = se.pool_mask(d)
            rs = restricted_scores(d, metrics, derived, mask)[f"score_{m}"]
            full = pd.to_numeric(d[f"score_{m}"], errors="coerce")
            fa = (full >= THR[m]).to_numpy() & pm
            ra = (rs >= THR[m]).to_numpy() & pm
            tp += int((fa & ra).sum()); ro += int(ra.sum()); fo += int(fa.sum())
            per.append((s, (fa & ra).sum() / ra.sum() if ra.sum() else np.nan))
        prec = tp / ro if ro else np.nan
        rec = tp / fo if fo else np.nan
        pv = [p for _, p in per if not np.isnan(p)]
        rows.append({"feature": m, "weight_share_R": round(weight_share(m, metrics), 2), "weight_share_H": round(weight_share(m, H_METRICS), 2),
                     "restricted_active": ro, "full_active": fo, "precision": round(prec, 3), "recall": round(rec, 3),
                     "min_season_precision": round(min(pv), 3) if pv else np.nan, "n_seasons": len(per),
                     "seasons_below_070": [sn for sn, p in per if not np.isnan(p) and p < 0.70]})
    t = pd.DataFrame(rows)
    t["precision_ok"] = t["precision"] >= PRECISION_MIN
    return t


def coverage(old: dict[str, pd.DataFrame], seasons: tuple[str, str], m: str) -> float:
    """Özelliğin kullandığı (R_METRICS ∩ imza) metriklerin era havuzundaki EN DÜŞÜK dolu payı. FG3_PCT: FG3A=0 → boş (oyuncu şut atmadı)."""
    ks = [k for k in CS[m]["metrics"] if k in R_METRICS]
    sh = []
    for s, d in old.items():
        if seasons[0] <= s <= seasons[1]:
            pm = se.pool_mask(d)
            for k in ks:
                sh.append(float(d.loc[pm, k].notna().mean()))
    return min(sh) if sh else 0.0


def era_accept(old: dict, new_val: pd.DataFrame) -> dict[str, set]:
    ok_prec = set(new_val.loc[new_val["precision_ok"], "feature"])
    acc = {}
    for name, ss in (("1983-95", ERA1), ("1996-2012", ERA2)):
        acc[name] = {m for m in ok_prec if coverage(old, ss, m) >= COVERAGE_MIN}
    return acc


# ── 2) etiketleme ───────────────────────────────────────────────────────────

def chain(frames: dict[str, pd.DataFrame], redundant: set, plus: bool) -> dict[str, pd.DataFrame]:
    prior, per = None, {}
    for s in sorted(frames):
        t = se.label_season_v2(frames[s], redundant, "A", "c", prior, plus=plus)
        per[s] = t
        prior = {int(p): set(a) for p, a in zip(t["PLAYER_ID"], t["adj"])}
    return per


def old_frames(old: dict, acc: dict) -> dict[str, pd.DataFrame]:
    out = {}
    for s, d in old.items():
        out[s] = with_scores(d, restricted_scores(d), acc[era_of(s)])
    return out


def run_v3(old: dict, new: dict, acc: dict, new_full_red: set) -> dict:
    of = old_frames(old, acc)
    red_old = {}
    for name, ss in (("1983-95", ERA1), ("1996-2012", ERA2)):
        sub = {s: f for s, f in of.items() if ss[0] <= s <= ss[1]}
        red_old[name] = se.redundancy(sub)[0] | new_full_red          # era verisinden türeyen çiftler ∪ 2013+ çiftleri (isimle aynı şey, dönemden bağımsız)
    res = {"of": of, "red_old": red_old, "labs": {}}
    for plus in (False, True):
        key = "plus" if plus else "base"
        per = {}
        prior = None
        for s in sorted(of):
            r = red_old[era_of(s)]
            t = se.label_season_v2(of[s], r, "A", "c", prior, plus=plus)
            per[s] = t
            prior = {int(p): set(a) for p, a in zip(t["PLAYER_ID"], t["adj"])}
        res["labs"][key] = {"old": per, "new": chain({s: f for s, f in new.items()}, new_full_red, plus)}
    # like-for-like dikiş: 2013+ de aynı kısıtlı yöntemle (era2 kabul kümesi)
    nf = {s: with_scores(d, restricted_scores(d), acc["1996-2012"]) for s, d in new.items() if s <= FULL_LAST and "PTS" in d.columns}
    res["nf_r"] = nf
    res["labs"]["restricted_new"] = {"new": chain(nf, red_old["1996-2012"], True)}
    return res


# ── 3) ölçüler ──────────────────────────────────────────────────────────────

def agreement(new: dict, full_labs: dict, r_labs: dict, feats: set) -> dict:
    """Kısıtlı etiketle (sıfat var) → tam etiketle aynı sıfat oranı; kısıtlı sıfat tam skorun aktif kümesinde mi."""
    n = same = in_act = 0
    for s, t in r_labs.items():
        d = new[s].reset_index(drop=True); pm = se.pool_mask(d)
        f = full_labs[s]
        for i in np.flatnonzero(pm):
            if not t.at[i, "adj"]:
                continue
            a = t.at[i, "adj"][0]
            n += 1
            same += int(f.at[i, "adj"][:1] == [a])
            sc = pd.to_numeric(d.get(f"score_{a}"), errors="coerce").iat[i] if f"score_{a}" in d.columns else np.nan
            in_act += int(pd.notna(sc) and sc >= THR[a])
    return {"n": n, "same_adj": round(same / n, 3) if n else None, "in_full_active": round(in_act / n, 3) if n else None}


def fixed70_effect(frames: dict, label: str, cols_from=None) -> dict:
    """Canlı tarihsel yolun sabit 0.70 eşiği ↔ imza eşiği: fazladan/eksik aktif özellik (havuz oyuncu-sezonu)."""
    ex = mi = both = ps = 0
    per = {m: [0, 0] for m in MODS}
    for s, d in frames.items():
        d = d.reset_index(drop=True); pm = se.pool_mask(d)
        sc = cols_from(d) if cols_from else d
        any_diff = np.zeros(len(d), bool)
        for m in MODS:
            if f"score_{m}" not in sc.columns:
                continue
            v = pd.to_numeric(sc[f"score_{m}"], errors="coerce")
            if v.isna().all():
                continue
            extra = ((v >= 0.70) & (v < THR[m])).to_numpy() & pm
            miss = ((v >= THR[m]) & (v < 0.70)).to_numpy() & pm
            per[m][0] += int(extra.sum()); per[m][1] += int(miss.sum())
            any_diff |= extra | miss
        ps += int(pm.sum()); both += int(any_diff.sum())
    return {"label": label, "player_seasons": ps, "with_diff": both, "per_feature": {m: v for m, v in per.items() if v != [0, 0]}}


def seam_table(frames_by: dict, labs_by: dict) -> dict:
    """Ardışık sezon geçişinde kart sıfatı değişen oran (ad eşlemeli, iki sezonda da havuzda olan oyuncular). frames_by/labs_by: {sezon: tablo}."""
    out = {}
    seasons = sorted(labs_by)
    for a, b in zip(seasons[:-1], seasons[1:]):
        def ix(s):
            d = frames_by[s].reset_index(drop=True); pm = se.pool_mask(d); t = labs_by[s]
            res = {}
            for i in np.flatnonzero(pm):
                k = se.norm(d.at[i, "PLAYER_NAME"])
                res.setdefault(k, (t.at[i, "arch"], t.at[i, "adj"][0] if t.at[i, "adj"] else ""))
            return res
        A, B = ix(a), ix(b)
        common = A.keys() & B.keys()
        ch = sum(A[k][1] != B[k][1] for k in common)
        ch_arch = sum(A[k][0] == B[k][0] and A[k][1] != B[k][1] for k in common)
        stay = sum(A[k][0] == B[k][0] for k in common)
        out[(a, b)] = {"n": len(common), "changed": round(ch / len(common), 3) if common else None,
                       "changed_same_arch": round(ch_arch / stay, 3) if stay else None}
    return out


def play_share(frames: dict) -> dict:
    return {s: round(float((pd.to_numeric(d.reset_index(drop=True)["score_Playmaking"], errors="coerce")[se.pool_mask(d)] >= THR["Playmaking"]).mean()), 3) for s, d in frames.items() if "score_Playmaking" in d.columns}


# ── 4) tablolar ─────────────────────────────────────────────────────────────

RECOG_V3 = ["Michael Jordan", "Magic Johnson", "Larry Bird", "Kareem Abdul-Jabbar", "Hakeem Olajuwon", "Charles Barkley", "Karl Malone", "John Stockton", "David Robinson",
            "Patrick Ewing", "Scottie Pippen", "Dennis Rodman", "Reggie Miller", "Shaquille O'Neal", "Allen Iverson", "Kobe Bryant", "Tim Duncan", "Kevin Garnett", "Dirk Nowitzki",
            "Steve Nash", "Jason Kidd", "Tracy McGrady", "Vince Carter", "Chauncey Billups", "Ben Wallace", "Ray Allen", "Dwyane Wade", "LeBron James", "Chris Paul", "Dwight Howard",
            "Isiah Thomas", "Clyde Drexler", "Dominique Wilkins", "Kevin McHale", "Moses Malone", "Julius Erving", "Dikembe Mutombo", "Gary Payton", "Penny Hardaway", "Grant Hill",
            "Paul Pierce", "Yao Ming", "Pau Gasol", "Manu Ginobili", "Tony Parker", "Shawn Marion", "Carmelo Anthony", "Amar'e Stoudemire", "Mark Price", "Muggsy Bogues",
            "Kevin Johnson", "Tim Hardaway", "Joe Dumars", "Robert Parish", "James Worthy", "Bernard King", "Alex English", "Chris Mullin", "Mitch Richmond", "Sidney Moncrief", "Mark Jackson",
            "Rasheed Wallace", "Elton Brand", "Baron Davis", "Steve Francis", "Jermaine O'Neal", "Peja Stojakovic", "Sam Cassell", "Richard Hamilton", "Bruce Bowen", "Gilbert Arenas",
            "Brandon Roy", "Deron Williams", "Rajon Rondo", "Kevin Love", "Derrick Rose", "Russell Westbrook", "Kevin Durant", "Andre Iguodala"]


def peak_rows(old: dict, labs: dict, of: dict) -> list[dict]:
    rows = []
    want = {se.norm(n): n for n in RECOG_V3}
    for era, ss in (("1983-95", ERA1), ("1996-2012", ERA2)):
        best = {}
        for s in sorted(old):
            if not (ss[0] <= s <= ss[1]):
                continue
            d = old[s]; pm = se.pool_mask(d)
            for i in np.flatnonzero(pm):
                k = se.norm(d.at[i, "PLAYER_NAME"])
                if k in want:
                    v = float(d.at[i, "overall_score"]) if pd.notna(d.at[i, "overall_score"]) else -9
                    if k not in best or v > best[k][0]:
                        best[k] = (v, s, i)
        for k, (v, s, i) in sorted(best.items(), key=lambda kv: kv[1][1]):
            d = old[s]
            rows.append(_row(era, s, i, d, labs, "tanınan (zirve sezon)"))
        taken = {(r["season"], r["player_id"]) for r in rows}
        seen = set()
        for n in NOUNS:
            pool = []
            for s in sorted(old):
                if not (ss[0] <= s <= ss[1]):
                    continue
                d = old[s]; gp = pd.to_numeric(d["GP"], errors="coerce").fillna(0); mn = pd.to_numeric(d["MIN"], errors="coerce").fillna(0)
                for i in d.index[(d["primary_arch"] == n) & (gp >= 40) & (mn >= 14) & (mn <= 26)]:
                    pool.append((s, i))
            pool.sort(key=lambda t: (int(old[t[0]].at[t[1], "PLAYER_ID"]) * 2654435761 + hash(t[0]) % 7) % 1000003 if False else (int(old[t[0]].at[t[1], "PLAYER_ID"]) * 2654435761 + int(t[0][:4])) % 1000003)
            got = 0
            for s, i in pool:
                k = se.norm(old[s].at[i, "PLAYER_NAME"])
                if k in seen or k in want:
                    continue
                seen.add(k); got += 1
                rows.append(_row(era, s, i, old[s], labs, f"sıradan:{n}"))
                if got >= 3:
                    break
    return rows


def _row(era, s, i, d, labs, group) -> dict:
    b, p = labs["base"]["old"][s], labs["plus"]["old"][s]
    return {"era": era, "season": s, "group": group, "player_id": int(d.at[i, "PLAYER_ID"]), "player": d.at[i, "PLAYER_NAME"], "team": d.at[i, "TEAM_ABBREVIATION"],
            "pos": d.at[i, "POSITION"], "today": d.at[i, "primary_arch"], "ast": float(d.at[i, "AST"]), "label_v3_base": b.at[i, "label"], "label_v3_plus": p.at[i, "label"],
            "adj_v3": p.at[i, "adj"][0] if p.at[i, "adj"] else "", "adj2_v3": p.at[i, "adj2"], "restricted": True}


def write_v3(new: dict, red_full: set, out_csv: pd.DataFrame) -> tuple[str, pd.DataFrame]:
    old = load_old()
    val = validate(new)
    acc = era_accept(old, val)
    res = run_v3(old, new, acc, red_full)
    labs, of = res["labs"], res["of"]
    L: list[str] = []
    A = L.append
    A("\n---\n")
    A("# Sürüm 3.1 — 1983-84…2012-13 sıfatlı etiketler + 2013'le dikiş (v3'ün DÜZELTMESİ; YALNIZ rapor; canlıya hiçbir şey bağlı değil)\n")
    A("İsim: canlı tarihsel `primary_arch` (`historical__labeled.parquet`), aynen. Seçim kuralı v2 (tek sıfat, 2. sıfat ayrı alan, `BAN`, histerezis, Ecosystem A, All-Around yok). "
      "Ek yasaklar (Playmaking×Spacer, Pressure×Spacer, Speed×{Anchor,Stopper}, Stretch×{Rim Runner,Connector,Ecosystem}) **ÖNERİ**: Gökdeniz henüz onaylamadı → her yerde iki sürüm: *onaylı kurallar* (`base`) ve *+öneri* (`plus`). Eşik/imza/formül DEĞİŞMEDİ; kaydedilmiş 2026-27 görüntüsü, dış çekim/sunucu işi yok.\n")
    # v3.1
    A("## v3.0 Bugün ekranda ne görünüyor ve bu sıfat için ne kadar güvenilir\n")
    A("- Repoda `*__hist_merged.parquet` **yok** (0 dosya); `src/fetch_bref_pergame.py` `build_hist_merged` sütunları: PTS, REB, AST, STL, BLK, FGA, FG_PCT, FG3A, FG3_PCT, FTA, TOV, MIN, GP, POSITION; "
      "`bref_advanced` dosyası varsa USG_PCT, AST_PCT, TS_PCT, BPM, TRB/BLK/STL/TOV_PCT; türetilen AST_TO, FT_RATE. **FGM/FG3M ve tüm takip/hustle sütunları yok.** Repoda `bref_advanced` yalnız 2010-11+ (15 dosya); "
      "`historical__labeled.parquet`'te (1983-84…2024-25) ise yalnız şunlar var: PTS, REB, AST, STL, BLK, FGA, FG_PCT, FG3A, FG3_PCT, FTA, TOV, BPM (USG/TS/AST_PCT yok). Sunucudaki hist_merged'in içeriğini buradan göremem.")
    A("- Canlı kod (`api/main.py` ~2715-2755, `get_historical_player_scores`): sezon zengin skor dosyasında değilse modifier'lar hist_merged'den **anlık** hesaplanır; eşik imzanınki değil **sabit 0.70**; `engine.score_component` eksik metriği sessizce düşürüp kalan ağırlığı yeniden normalize eder; tüm blok `try/except: pass` içinde.")
    A("- Herkese açık API'den gözlem (7 istek, yavaş): Jordan 1995-96, Bird 1987-88, Kobe 2005-06 ve 2009-10, Iverson 2000-01, LeBron 2012-13 → **`modifier_scores` ve `active_modifiers` boş**; LeBron 2013-14 → 13 skor dolu. Yani **bugün ekranda 2013 öncesi için hiçbir sıfat/özellik görünmüyor**. Sebep bu gözlemden kesin ayırt edilemez (sunucuda hist_merged yok ya da blok hatayı yutuyor); sonuç: bu yol **hiç doğrulanmamış**, ve şu an canlıda etkisi yok.\n")
    # v3.1 düzeltme
    v_first = validate(new, R1_METRICS, False, False).set_index("feature")
    v_mask = validate(new, R1_METRICS, False, True).set_index("feature")
    v_new = val.set_index("feature")
    A("## v3.1-düzeltme: v3'ün 'yalnız Playmaking' sonucu neden değişti\n")
    A("v3'te kısıtlı skor yalnız ham sütunlarla (PTS, REB, AST, STL, BLK, FGA, FG_PCT, FG3A, FG3_PCT, FTA, FT_RATE) hesaplandı. İki eksik vardı: "
      "(A) **kutudan türetilebilenler kullanılmamıştı:** FGM = FGA×FG_PCT, FG3M = FG3A×FG3_PCT (boş = 0 deneme), FTM = PTS − 2·FGM − FG3M, TS_PCT = PTS/(2(FGA+.44FTA)), PCT_PTS_3PT = 3·FG3M/PTS, "
      "USG ≈ (FGA+.44·FTA)·48/(MIN·takım pozesyonu) ve AST_PCT ≈ AST/((MIN/48)·takım FGM − FGM) — takım toplamları tablodaki oyuncuların (değer×GP) toplamından, çok takımlı satırlarda lig ortalaması takım; "
      "**TOV yok** (2013+ tablosunda yok; TOV'lu USG/AST_TO sunucu işinde gerçek tablolarla). Doğrulamada 2013+ tablosundaki gerçek USG/TS/FGM'nin üstüne de türetilmişi yazılır: iki taraf AYNI tanımı kullanır. "
      "(B) **Stretch'in canlı PF/C pozisyon maskesi** (skor ×0.30, `POS_PENALTY`) kısıtlı skorda uygulanmamıştı; tam skor uygulanmış olduğu için karşılaştırma haksızdı.\n")
    A(se._md_table(["özellik", "v3 (ham sütun)", "v3 + Stretch maskesi", "v3.1 (türetilmiş + maske)", "ağırlık payı v3 → v3.1"],
                   [[m, f"{v_first.at[m, 'precision']:.3f}", f"{v_mask.at[m, 'precision']:.3f}", f"{v_new.at[m, 'precision']:.3f}", f"{v_first.at[m, 'weight_share_R']:.2f} → {v_new.at[m, 'weight_share_R']:.2f}"] for m in v_new.index]))
    A("\nKesinlik = kısıtlı skor aktifken tam skorun da aktif olma oranı (imza eşiği aynen, 13 sezon, havuz). Scoring .25 → .97: v3'te yalnız PTS/FGA/AST kalıyordu, USG/TS/AST_PCT'nin türetilmesiyle imzanın tamamı hesaplanabilir oldu. Stretch .24 → .83: iki düzeltmenin birleşimi (maske tek başına .61).\n")
    # v3.2
    A("## v3.2 Özellik başına: elde olan veri, doğrulama, kabul\n")
    A(f"Doğrulama: 2013-14…2025-26 (13 sezon, havuz GP×MIN≥700) aynı oyuncu iki kez skorlandı — (i) tam stored skor, (ii) yalnız 1983+ tabloda olan ham + türetilmiş metriklerle ({', '.join(R_METRICS)}; motorun kendi fonksiyonları, eksik metrik düşer, ağırlık yeniden normalize; Stretch'te canlı PF/C maskesi). "
      f"Aktif kararı = imzanın eşiği (değişmedi). **Kabul: kesinlik ≥ {PRECISION_MIN:.2f}** (restricted aktifken tam skor da aktif) **ve** veri kapsamı ≥ {COVERAGE_MIN:.2f} (kullanılan her metrik era havuzunda dolu). "
      "TOV 2013+ tablosunda olmadığı için (USG'ye TOV, Playmaking `AST_TO` .10) iki tarafta da dışarıda; ağırlık payı hem ortak sette (R) hem TOV dahil (H) verildi.\n")
    rows = []
    for m in MODS:
        if m == "All-Around":
            rows.append([m, "—", "—", "—", "—", "—", "—", "—", "sıfat olarak YOK (v2 kararı)"])
            continue
        r = val[val["feature"] == m]
        cov1, cov2 = coverage(old, ERA1, m), coverage(old, ERA2, m)
        if r.empty:
            rows.append([m, f"{weight_share(m, R_METRICS):.2f}", f"{weight_share(m, H_METRICS):.2f}", f"{cov1:.2f}/{cov2:.2f}", "—", "—", "—", "—", "VERİ YOK → sıfat yok (sütun düzeyinde)"])
            continue
        r = r.iloc[0]
        dec = []
        for name, c in (("1983-95", cov1), ("1996-2012", cov2)):
            dec.append(f"{name}: " + ("KABUL" if (r["precision_ok"] and c >= COVERAGE_MIN) else ("RED (kesinlik)" if not r["precision_ok"] else "RED (kapsam)")))
        rows.append([m, f"{r['weight_share_R']:.2f}", f"{r['weight_share_H']:.2f}", f"{cov1:.2f}/{cov2:.2f}", f"{r['precision']:.3f}", f"{r['recall']:.3f}", f"{r['min_season_precision']:.3f}", f"{int(r['restricted_active'])}/{int(r['full_active'])}", " · ".join(dec)])
    A(se._md_table(["özellik", "ağırlık payı (R)", "(H, TOV dahil)", "kapsam 1983-95/1996-2012", "kesinlik", "duyarlılık", "en kötü sezon kesinliği", "kısıtlı/tam aktif sayısı", "karar"], rows))
    A("\nEn kötü sezon kesinliği < .70 olan sezonlar işaretli (tabloda yok = hiç yok): " + (", ".join(f"{r_.feature} → {', '.join(r_.seasons_below_070)}" for r_ in val.itertuples() if r_.seasons_below_070 and r_.precision_ok) or "hiçbiri") + " (yalnız kabul edilen özellikler listelendi).")
    A("\n**Sütun düzeyinde veri yok (2013 öncesi, her iki dönem):** Speed (AVG_SPEED/DIST_MILES), Gravity, Pick-and-Roll, Slashing, Three-Level (bölge sayıları) — hiçbir sütun yok → sıfat YOK. "
      "Kısmi veri (eldeki ağırlık payı): " + ", ".join(f"{r_.feature} %{r_.weight_share_R*100:.0f}" for r_ in val.itertuples()) + ".")
    pk = val[val["precision_ok"]]["feature"].tolist()
    rej = [f"{r_.feature} ({r_.precision:.2f})" for r_ in val.itertuples() if not r_.precision_ok]
    low = [f"{r_.feature}: {', '.join(r_.seasons_below_070)}" for r_ in val.itertuples() if r_.precision_ok and r_.seasons_below_070]
    A(f"\n**Sonuç:** kesinlik ≥ {PRECISION_MIN:.2f} geçen özellikler: **{', '.join(pk) if pk else 'YOK'}**; geçemeyenler: {', '.join(rej) or '—'}. Kabul edilenlerde .70 altına inen sezon: " + ("; ".join(low) if low else "YOK") + ". "
      "Geçemeyenlerde kısıtlı skor aktif dediğinde tam skor çoğu zaman aktif değil; kabul edilenlerin 'en kötü sezon' kesinliği tabloda.")
    # agreement
    fl = labs["plus"]["new"]; rl = labs["restricted_new"]["new"]
    ag = agreement(new, fl, rl, set(pk))
    allc = {m for m in MODS if m not in EXCLUDED_ALWAYS and weight_share(m, R_METRICS) > 0}
    nf_all = {s: with_scores(d, restricted_scores(d), allc) for s, d in new.items() if s <= FULL_LAST and "PTS" in d.columns}
    rl_all = chain(nf_all, res["red_old"]["1996-2012"], True)
    ag_all = agreement(new, fl, rl_all, allc)
    A(f"\n**Seçilen sıfatın aynı çıkma oranı** (2013-26, kısıtlı etiket → tam etiket; v2+öneri kuralları): yalnız kabul edilen özellik ({', '.join(pk)}): sıfat çıkan {ag['n']} oyuncu-sezonun **%{(ag['same_adj'] or 0)*100:.0f}**'inde tam etiket de aynı sıfat; kısıtlı sıfat tam skorun aktif kümesinde: %{(ag['in_full_active'] or 0)*100:.0f}. "
      f"Karşılaştırma — 7 kısmi-veri özelliğinin hepsi açık olsaydı: sıfat çıkan {ag_all['n']} oyuncu-sezonda aynı çıkma **%{(ag_all['same_adj'] or 0)*100:.0f}**, tam aktif kümede %{(ag_all['in_full_active'] or 0)*100:.0f} → bu yüzden kapı gerekli.")
    # v3.3 0.70
    A("\n## v3.3 Yan ürün: canlıdaki sabit 0.70'in etkisi (yalnız rapor, düzeltme yok)\n")
    new_f = {s: d for s, d in new.items() if s <= FULL_LAST}
    e1 = fixed70_effect(new_f, "2013-14…2025-26, tam skor")
    cols = lambda d: restricted_scores(d)                                                        # noqa: E731
    e2 = fixed70_effect({s: d for s, d in old.items()}, "1983-84…2012-13, kısıtlı skor (tüm özellikler)", cols)
    for e in (e1, e2):
        A(f"- **{e['label']}**: {e['with_diff']}/{e['player_seasons']} havuz oyuncu-sezonunda (%{100*e['with_diff']/max(e['player_seasons'],1):.1f}) sabit .70 ile imza eşiği arasında en az bir özellik farklı. Özellik başına (fazladan aktif / eksik aktif): " +
          ", ".join(f"{m} {v[0]}/{v[1]}" for m, v in e["per_feature"].items()))
    A("- Not: imza eşiği .70'ten YÜKSEK olan 12 özellikte (Three-Level .72 … Heliocentric .93) sabit .70 **fazladan** aktif yapar; eşiği .70'ten düşük tek özellik All-Around (.45) için **eksik** aktif yapar (.45–.70 arası kaçar). Yön özelliğe göre sabit; yani sabit .70 'çok cömert' (All-Around hariç).")
    # v3.4 ölçüler
    A("\n## v3.4 Ölçüler (havuz GP×MIN≥700)\n")
    head = ["dönem", "kural", "sıfatsız", "yaygınlık", "ardışık aynı ilk sıfat", "aynı arketipte kalanlarda", "farklı etiket", "en uzun etiket"]
    rr = []
    for era, ss, part, fr in (("1983-95", ERA1, "old", of), ("1996-2012", ERA2, "old", of), ("2013-26 (tam skor)", (NEW_FIRST, "2026-27"), "new", new)):
        for key, nm in (("base", "onaylı kurallar"), ("plus", "+öneri yasaklar")):
            lb = labs[key][part]
            sub = {s: fr[s] for s in lb if ss[0] <= s <= ss[1]}
            m = se.metrics(sub, {"x": {s: lb[s] for s in sub}})["x"]
            mx = max((t.loc[se.pool_mask(sub[s].reset_index(drop=True)), "label"].str.len().max() for s, t in lb.items() if s in sub), default=0)
            rr.append([era, nm, f"{m['empty_share']:.3f}", ", ".join(f"{k} {v:.3f}" for k, v in list(m["prevalence"].items())[:4]) or "—",
                       f"{m['first_same']:.3f}" if m["first_same"] is not None else "—", f"{m['stay_first_same']:.3f}" if m["stay_first_same"] is not None else "—", m["distinct_labels"], int(mx)])
    A(se._md_table(head, rr))
    accs = sorted(set(acc["1983-95"]) | set(acc["1996-2012"]))
    A(f"\nOkuma: 2013 öncesi kabul edilen özellikler: {', '.join(accs) or 'yok'} (1983-95: {', '.join(sorted(acc['1983-95'])) or '—'}; 1996-2012: {', '.join(sorted(acc['1996-2012'])) or '—'}). "
      + ("Tek özellik olduğu için 'ardışık aynı sıfat' = 1.000 anlamsız. " if len(accs) == 1 else "Yalnız 3 özellik arasından seçildiği için eski dönemdeki 'ardışık aynı sıfat' 2013+ ile doğrudan kıyaslanamaz (seçenek sayısı çok az). ")
      + "Kararlılığın karşılaştırılabilir okuması 2013+ satırıyla birlikte.")
    # seam
    A("\n## v3.5 Dikiş: 2012-13 → 2013-14\n")
    pl_old = {s: t for s, t in labs["plus"]["old"].items()}
    names_old = {s: old[s] for s in pl_old}
    sm_old = seam_table(names_old, pl_old)
    nl_full = {s: t for s, t in labs["plus"]["new"].items() if s <= FULL_LAST}
    sm_new = seam_table({s: new[s] for s in nl_full}, nl_full)
    nl_r = labs["restricted_new"]["new"]
    sm_new_r = seam_table({s: new[s] for s in nl_r}, nl_r)
    mix = {**pl_old, NEW_FIRST: nl_full[NEW_FIRST]}
    fr_mix = {**names_old, NEW_FIRST: new[NEW_FIRST]}
    seam_mix = seam_table(fr_mix, mix)[("2012-13", NEW_FIRST)]
    mix_r = {**pl_old, NEW_FIRST: nl_r[NEW_FIRST]}
    seam_lfl = seam_table({**names_old, NEW_FIRST: new[NEW_FIRST]}, mix_r)[("2012-13", NEW_FIRST)]
    mean = lambda tb: float(np.mean([v["changed"] for v in tb.values() if v["changed"] is not None]))     # noqa: E731
    A(se._md_table(["geçiş", "kart sıfatı değişen oran", "aynı arketipte kalanlarda değişen", "ortak oyuncu"], [
        ["2012-13 → 2013-14 (eski yöntem → TAM skor, canlı dikiş)", f"{seam_mix['changed']:.3f}", f"{seam_mix['changed_same_arch']:.3f}", seam_mix["n"]],
        ["2012-13 → 2013-14 (kısıtlı → kısıtlı, aynı yöntem)", f"{seam_lfl['changed']:.3f}", f"{seam_lfl['changed_same_arch']:.3f}", seam_lfl["n"]],
        ["1983-84…2012-13 komşu geçişleri ortalaması (kısıtlı)", f"{mean(sm_old):.3f}", "—", "—"],
        ["2013-14…2025-26 komşu geçişleri ortalaması (tam skor)", f"{mean(sm_new):.3f}", "—", "—"],
        ["2013-14…2025-26 komşu geçişleri ortalaması (kısıtlı yöntem)", f"{mean(sm_new_r):.3f}", "—", "—"]]))
    ps_old = play_share(of); ps_new_r = play_share(nf_all); ps_new_f = play_share(new_f)
    A(f"\nPlaymaking aktif payı (havuz): 2011-12 {ps_old.get('2011-12', float('nan')):.3f}, 2012-13 {ps_old.get('2012-13', float('nan')):.3f} (kısıtlı) → 2013-14 kısıtlı {ps_new_r.get('2013-14', float('nan')):.3f} / **tam {ps_new_f.get('2013-14', float('nan')):.3f}** → 2014-15 tam {ps_new_f.get('2014-15', float('nan')):.3f}.")
    jump = seam_mix["changed"] - mean(sm_old)
    A(f"\n**Okuma:** canlı dikişte (eski yöntem → tam skor) değişen oran {seam_mix['changed']:.3f}; iki yöntem aynıyken (kısıtlı→kısıtlı) {seam_lfl['changed']:.3f}, komşu geçiş ortalaması {mean(sm_old):.3f}. "
      + ("**Dikişte zıplama VAR** (fark yöntemden/veri başlamasından): 2013-14'te tam skor birçok yeni sıfat (Speed, Pick-and-Roll, Three-Level, Shotmaker…) getiriyor, 2012-13'te yalnız kabul edilen 3 özellik (Scoring/Stretch/Playmaking) olabiliyor; bu 'oyuncu değişti' değil 'veri başladı'." if jump > 0.05 else "Belirgin zıplama yok.")
      + " Dikişin kendisi (veri başlıyor) tablolarda 2013-14'ten itibaren sıfat sayısının artmasıyla görünür; kullanıcıya 'sıfat yalnız 2013-14'ten itibaren tam' diye söylenmeli.")
    # tablolar
    prow = peak_rows(old, labs, of)
    pdf = pd.DataFrame(prow)
    for era in ("1983-95", "1996-2012"):
        sub = pdf[pdf["era"] == era]
        A(f"\n## v3.6 Oyuncu tablosu {era}: tanınan (zirve sezon = en yüksek `overall_score`) + her arketipten 3 sıradan\n")
        A(se._md_table(["grup", "sezon", "oyuncu", "poz.", "bugün (isim)", "AST", "v3 onaylı kural", "v3 +öneri", "2. sıfat"], [[r.group, r.season, r.player, r.pos, r.today, f"{r.ast:.1f}", r.label_v3_base, r.label_v3_plus, r.adj2_v3 or ""] for r in sub.itertuples()]))
    # garip
    A("\n## v3.7 Garip / eksik görünen etiketler (dürüst liste)\n")
    odd = []
    pa = pdf[pdf["adj_v3"] == "Playmaking"]
    for r in pa.sort_values("ast").itertuples():
        if r.ast < 4.5 and len(odd) < 6:
            odd.append([r.season, r.player, r.today, r.label_v3_plus, f"AST yalnız {r.ast:.1f}: Playmaking eski dönemde AST + türetilmiş AST_PCT'ye dayanıyor (PASSES_MADE/POTENTIAL_AST yok); lig üst %24 ama 'oyun kuran' demek abartı"])
    for r in pdf[(pdf["group"].str.startswith("tanınan")) & (pdf["adj_v3"] == "") & (pdf["ast"] >= 7.5)].sort_values("ast", ascending=False).itertuples():
        if len(odd) < 12:
            odd.append([r.season, r.player, r.today, r.label_v3_plus, f"AST {r.ast:.1f} ile bilinen dağıtıcı ama sıfatsız: {r.today}×Playmaking yasak (isim zaten dağıtımı söylüyor)"])
    for r in pdf[(pdf["group"].str.startswith("tanınan")) & (pdf["adj_v3"] == "") & (pdf["ast"] < 7.5)].sort_values("player").itertuples():
        if r.player in ("Michael Jordan", "Shaquille O'Neal", "Kobe Bryant", "Dirk Nowitzki", "Tim Duncan", "Reggie Miller", "Allen Iverson", "Karl Malone") and len(odd) < 20:
            odd.append([r.season, r.player, r.today, r.label_v3_plus, "bilinen skorer/şutçu ama sıfatsız: kabul edilen özellikler (Scoring/Stretch/Playmaking) eşiği geçmedi ya da isim/yasakla elendi"])
    for r in pdf[pdf["adj_v3"] == "Stretch"].itertuples():
        if len(odd) < 26:
            odd.append([r.season, r.player, r.today, r.label_v3_plus, "Stretch: üçlük hacmi/oranı + REB/BLK karışımı; dönem normlarında (üçlük az) 'stretch' etiketi abartı olabilir"])
    A(se._md_table(["sezon", "oyuncu", "isim", "v3 +öneri", "neden garip / eksik"], odd))
    A(f"\n{len(odd)} etiket işaretli.")
    # Playmaking Anchor kontrolü (AST_PCT türetilince düzeliyor mu?)
    chk = pdf[pdf["player"].isin(["Hakeem Olajuwon", "Dennis Rodman", "Tim Duncan", "David Robinson"])]
    A("\n**Playmaking × Anchor/Force kontrolü** (AST_PCT türetilince Hakeem/Rodman/Duncan düzeldi mi?):\n")
    A(se._md_table(["sezon", "oyuncu", "isim", "AST", "v3.1 +öneri"], [[r.season, r.player, r.today, f"{r.ast:.1f}", r.label_v3_plus] for r in chk.sort_values(["player", "season"]).itertuples()]))
    pool_pa = []
    for sn, t in labs["base"]["old"].items():                              # onaylı kurallar (Anchor yasağı öncesi)
        d = old[sn]; pm = se.pool_mask(d)
        for i in np.flatnonzero(pm):
            if t.at[i, "adj"] == ["Playmaking"] and t.at[i, "arch"] in ("Anchor", "Force"):
                pool_pa.append((t.at[i, "arch"], float(d.at[i, "AST"])))
    low_pa = sum(1 for _, a in pool_pa if a < 4.0)
    n_anc = sum(1 for a_, _ in pool_pa if a_ == "Anchor"); n_frc = len(pool_pa) - n_anc
    A(f"\nAST_PCT türetilince Hakeem/Rodman/Duncan/Robinson'ın Playmaking sıfatı **düştü** (Scoring ya da sıfatsız). Ama havuzda 'Playmaking Anchor/Force' hâlâ {len(pool_pa)} etiket (Anchor {n_anc}, Force {n_frc}); bunların {low_pa} tanesinde AST < 4.0 (Anchor'da {sum(1 for a_, x in pool_pa if a_ == 'Anchor' and x < 4.0)}, Force'ta {sum(1 for a_, x in pool_pa if a_ == 'Force' and x < 4.0)}). "
      "Kontrol edilen üç isim düzeldi ama sorun tümüyle gitmedi → **Anchor×Playmaking öneri yasak listesine yazıldı** (`EXTRA_BAN`, `plus` sürümüne dahil; onaylı `base` sürümüne değil). **Asıl yoğunluk Force'ta** (düşük-AST etiketlerin çoğu orada): Force×Playmaking'i de yasaklamak 'dağıtan forvet'leri (Malone, Garnett, Gasol, Durant) silerdi; bu yüzden ayrı karar olarak Gökdeniz'e bırakıldı, bu raporda yasaklanmadı.")
    # öneri
    A("\n## v3.8 Tek net öneri: eski sezonlar için\n")
    rejected = [r_.feature for r_ in val.itertuples() if not r_.precision_ok]
    nodata = [m for m in MODS if m not in set(val["feature"]) and m not in EXCLUDED_ALWAYS]
    em = {}
    for era, ss in (("1983-95", ERA1), ("1996-2012", ERA2)):
        sub = {sn: of[sn] for sn in labs["plus"]["old"] if ss[0] <= sn <= ss[1]}
        em[era] = se.metrics(sub, {"x": {sn: labs["plus"]["old"][sn] for sn in sub}})["x"]["empty_share"]
    A(f"1. **Sıfat alabilecek özellikler: {', '.join(pk) if pk else 'hiçbiri'}** (kesinlik ≥ {PRECISION_MIN:.2f}, veri kapsamı tam). **Sade kalmalı:** {', '.join(rejected) or '—'} (ham+türetilmiş metriklerle güvenilmez) ve veri hiç olmayanlar {', '.join(nodata)} (2013 öncesi sütun yok); All-Around v2 kararıyla yok.")
    wk = val[val["feature"].isin(pk)].sort_values("min_season_precision")
    A("2. En zayıf halka: " + ", ".join(f"{r_.feature} (genel {r_.precision:.2f}, en kötü sezon {r_.min_season_precision:.2f})" for r_ in wk.itertuples()) + ". Hepsi eski dönemde türetilmiş/ham sıralamaya dayanır; bu rapor eşik uydurmuyor. Stretch canlı PF/C maskesiyle birlikte kullanılmalı.")
    A(f"3. Eski sezonların kartı: sıfatsız oran 1983-95 %{em['1983-95']*100:.0f}, 1996-2012 %{em['1996-2012']*100:.0f} (2013+ ≈ %58). Kullanıcıya '2013-14 öncesi sıfat verisi sınırlı, yalnız kabul edilen özellikler' açıkça söylenmeli. Canlıdaki sabit-.70 tarihsel yol bu iş için **kullanılmamalı**. "
      "**1996-97+ için** NBA.com'un kendi tabloları (Base/Advanced/Misc/Scoring/Usage) gerçek USG/AST_PCT/TS/PCT_PTS_* verir: bu rapordaki türetme yaklaşık bir alt sınırdır; sunucu işi (raw_history'nin 1996-97'ye genişletilmesi) bunu ölçecek. Hiçbir şey canlıya bağlanmaz; onay beklenir.")
    # CSV
    old_rows = pdf.rename(columns={"label_v3_plus": "label_v3", "ast": "AST"}).copy()
    old_rows["labeled"] = ""
    c = out_csv.copy()
    c["era"] = c["season"].map(era_of)
    plus_new = {s: t for s, t in labs["plus"]["new"].items()}
    base_new = {s: t for s, t in labs["base"]["new"].items()}
    c["label_v3"] = ""; c["label_v3_base"] = ""; c["adj_v3"] = ""; c["adj2_v3"] = ""; c["restricted"] = False
    for ix in c.index:
        s = c.at[ix, "season"]; pid = int(c.at[ix, "player_id"])
        if s in plus_new:
            tp = plus_new[s].drop_duplicates("PLAYER_ID").set_index("PLAYER_ID"); tb = base_new[s].drop_duplicates("PLAYER_ID").set_index("PLAYER_ID")
            if pid in tp.index:
                c.at[ix, "label_v3"] = tp.at[pid, "label"]; c.at[ix, "label_v3_base"] = tb.at[pid, "label"]
                c.at[ix, "adj_v3"] = tp.at[pid, "adj"][0] if tp.at[pid, "adj"] else ""; c.at[ix, "adj2_v3"] = tp.at[pid, "adj2"]
    keep = ["era", "season", "group", "player_id", "player", "team", "pos", "today", "AST", "label_v3_base", "label_v3", "adj_v3", "adj2_v3", "restricted"]
    csv_all = pd.concat([c, old_rows[[k for k in keep if k in old_rows.columns]]], ignore_index=True)
    return "\n".join(L) + "\n", csv_all
