# -*- coding: utf-8 -*-
"""A2b — Prospect örneklem-DIŞI backtest (EK RAPOR; prospect.py sabitlerini DEĞİŞTİRMEZ).

Soru: draft yılına kadar bilinen verilerle hesaplanan prospect_floor / ceiling / grade, draft sonrası ilk 3 NBA sezonunun
dakika-ağırlıklı BPM'ini ne kadar yordar? Floor ağırlıkları (W_OBPM/W_PTS/W_PROD/W_SOS) eğitim yıllarında aranıp
holdout yıllarında mevcut sabitlerle karşılaştırılır — kalibrasyon ile değerlendirme AYNI örneklemde yapılmaz.

Girdiler
  - data/draft__{yıl}.parquet           (src/fetch_draft.py; B-Ref draft listesi)
  - data/{sezon}__bref_advanced.parquet (src/fetch_bref.py; sezonluk gerçek BPM/MP)
  - NCAA oyuncu tablosu: Torvik getadvstats (src/fetch_ncaa.py; data/ncaa__torvik_raw__{yıl}.json cache'i). Torvik bulut
    geliştirme ortamından "Human Verification" (HTTP 405) ile kapalı; Railway'de çekilebilir → `load_prospects` ham veri
    yoksa açık bir hata verir, harness'in geri kalanı sentetik veriyle test edilir.

Çıktı (NBA sonucu): `nba_bpm3` = ilk 3 sezonun MP-ağırlıklı BPM'i. Hiç oynamayanlar/az oynayanlar için iki sürüm:
  - `y_all`: MP<MIN_MP olanlara REPLACEMENT_BPM (-3.0) verilir (hayatta kalma yanlılığı yok; asıl ölçüt)
  - `y_played`: yalnız MP≥MIN_MP olanlar (güçlü koşullu sürüm)
Kullanım:  python -m src.prospect_backtest [--from 2010] [--to 2021] [--split 2016] [--out docs/reports]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
for _p in (ROOT / "src", ROOT / "config"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

MIN_MP = 500.0            # 3 sezonda bu kadar dakika yoksa "oynamadı" sayılır
REPLACEMENT_BPM = -3.0    # oynamayan/çok az oynayan draftee sonucu (y_all)
NSEASONS = 3


def norm_name(s) -> str:
    """Aksan/noktalama/ek (Jr., III) temizlenmiş küçük harf ad — eşleşme anahtarı."""
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    s = re.sub(r"[.'’`,]", "", s.lower())
    s = re.sub(r"\b(jr|sr|ii|iii|iv)\b", "", s)
    return re.sub(r"\s+", " ", s.replace("-", " ")).strip()


def season_label(start_year: int) -> str:
    return f"{start_year}-{str(start_year + 1)[-2:]}"


def nba_outcome(draft: pd.DataFrame, bref: dict[str, pd.DataFrame], nseasons: int = NSEASONS) -> pd.DataFrame:
    """draft: tek draft yılı tablosu; bref: {sezon: advanced tablosu}. Her draftee için ilk `nseasons` sezonun MP-ağırlıklı BPM'i."""
    y = int(draft["DRAFT_YEAR"].iloc[0])
    rows = []
    frames = []
    for k in range(nseasons):
        s = season_label(y + k)
        b = bref.get(s)
        if b is None or b.empty:
            continue
        b = b[["PLAYER_NAME", "MP", "BPM"]].dropna(subset=["MP"]).copy()
        b["_k"] = norm_name_series(b["PLAYER_NAME"])
        frames.append(b)
    allb = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=["_k", "MP", "BPM"])
    for r in draft.itertuples():
        g = allb[allb["_k"] == norm_name(r.PLAYER_NAME)]
        g = g.dropna(subset=["BPM"])
        mp = float(g["MP"].sum())
        bpm = float((g["BPM"] * g["MP"]).sum() / mp) if mp > 0 else np.nan
        rows.append({"nba_mp3": mp, "nba_bpm3": bpm})
    o = pd.DataFrame(rows, index=draft.index)
    out = draft.copy()
    out["nba_mp3"], out["nba_bpm3"] = o["nba_mp3"], o["nba_bpm3"]
    out["y_played"] = np.where(out["nba_mp3"] >= MIN_MP, out["nba_bpm3"], np.nan)
    out["y_all"] = np.where(out["nba_mp3"] >= MIN_MP, out["nba_bpm3"], REPLACEMENT_BPM)
    return out


def norm_name_series(s: pd.Series) -> pd.Series:
    return s.map(norm_name)


def match_prospects(draft: pd.DataFrame, prospects: pd.DataFrame) -> pd.DataFrame:
    """Draftee → NCAA satırı: normalize ad. Aynı ad birden fazlaysa takım(üniversite) adı kısmi eşleşmesi, yoksa en yüksek MPG/GP.
    Eşleşmeyen draftee'ler (yurtdışı/lise/Torvik'te yok) dışarıda kalır — kapsam raporda sayılır."""
    p = prospects.copy()
    p["_k"] = norm_name_series(p["PLAYER_NAME"])
    out = []
    for r in draft.itertuples():
        c = p[p["_k"] == norm_name(r.PLAYER_NAME)]
        if len(c) > 1 and r.COLLEGE:
            col = norm_name(r.COLLEGE).split(" ")[0]
            cc = c[c["TEAM_ABBREVIATION"].map(norm_name).str.contains(col, regex=False)]
            c = cc if len(cc) else c
        if len(c) > 1:
            c = c.sort_values("GP", ascending=False).head(1)
        if len(c) == 1:
            row = c.iloc[0].to_dict()
            row.update({k: getattr(r, k) for k in ("DRAFT_YEAR", "PICK", "COLLEGE", "y_all", "y_played", "nba_mp3", "nba_bpm3")})
            out.append(row)
    return pd.DataFrame(out)


def pct_features(pool: pd.DataFrame) -> pd.DataFrame:
    """prospect.py ile AYNI persantil mantığı (yıl havuzu içinde rank(pct), eksikse 0.5)."""
    def _p(col):
        if col in pool.columns and pool[col].notna().any():
            return pool[col].rank(pct=True).fillna(0.5)
        return pd.Series(0.5, index=pool.index)
    out = pool.copy()
    out["p_obpm"], out["p_pts"], out["p_sos"] = _p("OBPM"), _p("PTS"), _p("CONF_ADJEM")
    return out


def floor_from(df: pd.DataFrame, w_obpm=0.5, w_pts=0.5, w_prod=0.6, w_sos=0.4) -> pd.Series:
    prod = w_obpm * df["p_obpm"] + w_pts * df["p_pts"]
    return ((w_prod * prod + w_sos * df["p_sos"]).clip(0, 1) * 100)


def spearman(a, b) -> float:
    a, b = pd.Series(a).rank(), pd.Series(b).rank()
    m = a.notna() & b.notna()
    if m.sum() < 8:
        return float("nan")
    return float(np.corrcoef(a[m], b[m])[0, 1])


def partial_spearman(x, y, ctrl) -> float:
    """x ile y'nin ctrl (ör. draft sırası) etkisi çıkarıldıktan sonraki Spearman'ı (rank-residual)."""
    d = pd.DataFrame({"x": x, "y": y, "c": ctrl}).dropna().rank()
    if len(d) < 8:
        return float("nan")
    def res(v):
        A = np.c_[np.ones(len(d)), d["c"]]
        return v - A @ np.linalg.lstsq(A, v, rcond=None)[0]
    return float(np.corrcoef(res(d["x"].to_numpy()), res(d["y"].to_numpy()))[0, 1])


def evaluate(df: pd.DataFrame, ycol: str = "y_all") -> dict:
    """Mevcut sabitlerle prospect alanlarının NBA sonucuna Spearman'ı; draft sırası (pick) referansı + pick'ten bağımsız katkı."""
    res = {"n": int(len(df))}
    for c in ("prospect_floor", "prospect_ceiling", "prospect_grade"):
        if c in df.columns:
            res[c] = round(spearman(df[c], df[ycol]), 3)
    res["pick (−)"] = round(spearman(-df["PICK"], df[ycol]), 3)
    if "prospect_grade" in df.columns:
        res["grade | pick"] = round(partial_spearman(df["prospect_grade"], df[ycol], df["PICK"]), 3)
    return res


def weight_search(train: pd.DataFrame, test: pd.DataFrame, ycol: str = "y_all") -> dict:
    """Eğitim yıllarında floor ağırlıklarını ızgarada ara (Spearman-max), holdout'ta mevcut sabitlerle kıyasla."""
    grid = []
    for w_prod, w_obpm in product((0.3, 0.45, 0.6, 0.75, 0.9), (0.0, 0.25, 0.5, 0.75, 1.0)):
        w_sos = 1 - w_prod
        r = spearman(floor_from(train, w_obpm, 1 - w_obpm, w_prod, w_sos), train[ycol])
        grid.append((r, w_prod, w_obpm))
    grid.sort(reverse=True)
    best = grid[0]
    cur = {"w_prod": 0.6, "w_obpm": 0.5}
    out = {"train_n": int(len(train)), "test_n": int(len(test)),
           "current": {**cur, "train": round(spearman(floor_from(train), train[ycol]), 3), "test": round(spearman(floor_from(test), test[ycol]), 3)},
           "best_train": {"w_prod": best[1], "w_obpm": best[2], "w_sos": round(1 - best[1], 2),
                          "train": round(best[0], 3),
                          "test": round(spearman(floor_from(test, best[2], 1 - best[2], best[1], 1 - best[1]), test[ycol]), 3)},
           "top5_train": [{"w_prod": g[1], "w_obpm": g[2], "r": round(g[0], 3)} for g in grid[:5]]}
    out["holdout_gain"] = round(out["best_train"]["test"] - out["current"]["test"], 3)
    return out


def load_prospects(year: int) -> pd.DataFrame:
    """Torvik ham cache'inden NCAA tablosu + prospect alanları. Ham veri yoksa açık hata (ağa çıkılmaz)."""
    raw = DATA / f"ncaa__torvik_raw__{year}.json"
    if not raw.exists():
        raise FileNotFoundError(f"{raw.name} yok: Torvik bu ortamdan kapalı; Railway/yerelde `python src/fetch_ncaa.py --season {year-1}-{str(year)[-2:]}` ile çekin")
    import fetch_ncaa
    from prospect import add_prospect_fields
    df = fetch_ncaa.fetch_ncaa(season_label(year - 1))
    return add_prospect_fields(df)


def run(y0: int, y1: int, split: int) -> dict:
    ds, ps, missing = [], [], []
    bref = {season_label(y): pd.read_parquet(DATA / f"{season_label(y)}__bref_advanced.parquet")
            for y in range(y0, y1 + NSEASONS) if (DATA / f"{season_label(y)}__bref_advanced.parquet").exists()}
    cover = {}
    for y in range(y0, y1 + 1):
        d = pd.read_parquet(DATA / f"draft__{y}.parquet")
        d = nba_outcome(d, bref)
        try:
            pr = pct_features(load_prospects(y))
        except FileNotFoundError as e:
            missing.append(y)
            continue
        m = match_prospects(d[d["COLLEGE"] != ""], pr)
        cover[y] = {"drafted_college": int((d["COLLEGE"] != "").sum()), "matched": int(len(m))}
        ps.append(m)
    if not ps:
        return {"status": "blocked", "reason": "Torvik ham verisi yok", "missing_years": missing}
    df = pd.concat(ps, ignore_index=True)
    tr, te = df[df["DRAFT_YEAR"] <= split], df[df["DRAFT_YEAR"] > split]
    return {"status": "ok", "years": [y0, y1], "split": split, "missing_years": missing, "coverage": cover,
            "overall_all": evaluate(df, "y_all"), "overall_played": evaluate(df, "y_played"),
            "holdout_all": evaluate(te, "y_all"), "train_all": evaluate(tr, "y_all"),
            "floor_weights": weight_search(tr, te, "y_all")}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="y0", type=int, default=2010)
    ap.add_argument("--to", dest="y1", type=int, default=2021)
    ap.add_argument("--split", type=int, default=2016)
    ap.add_argument("--out", default=str(ROOT / "docs" / "reports"))
    a = ap.parse_args(argv)
    rep = run(a.y0, a.y1, a.split)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    (out / "a2b-prospect-backtest.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps(rep, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
