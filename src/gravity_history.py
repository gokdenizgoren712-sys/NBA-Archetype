"""Geçmiş sezonların NBA.com GravityLeaders tablosunu tek tek çeker ve özetler (yalnız VERİ TOPLAMA).

Neden: canlı score_Gravity, oyuncu o sezon GravityLeaders listesine girmediyse (GP<~58) nötr 0.50
kullanıyor. "En yakın geçmiş sezon değeri" ile doldurmak ancak ölçülürse karar verilebilir: hangi
sezonlarda veri var, kaç oyuncu, en düşük GP kaç. stats.nba.com bulut geliştirme ortamından kapalı,
Railway'den açık → bu modül sunucuda api/gravity_history_sync.py tarafından çalıştırılır.

PUANLARA DOKUNMAZ: yalnız `{out}/gravity_history/{sezon}__gravity.parquet` + `_summary.json` yazar.
Sıfır satır (sezonda veri yok) ile hata (istek patladı) ayrı yazılır; yalnız hata olan sezon yeniden denenir.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

FIRST_SEASON = 2013                      # optik takip dönemi (2013-14)
SUMMARY = "_summary.json"


def seasons_before(current: str) -> list[str]:
    """2013-14 .. `current`'tan ÖNCEKİ sezon (güncel sezon zaten canlı yolda)."""
    end = int(current[:4])
    return [f"{y}-{str(y + 1)[-2:]}" for y in range(FIRST_SEASON, end)]


def _fetch_one(season: str):
    from nba_api.stats.endpoints import gravityleaders
    return gravityleaders.GravityLeaders(season=season, season_type_all_star="Regular Season", timeout=60).get_data_frames()[0]


def _load_summary(folder: Path) -> dict:
    p = folder / SUMMARY
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:                    # noqa: BLE001
        return {}


def _row_info(df) -> dict:
    cols = list(df.columns)
    gp = next((c for c in cols if c.upper() in ("GP", "G", "GAMES_PLAYED")), None)
    info = {"rows": int(len(df)), "columns": cols}
    if gp is not None and len(df):
        info["min_gp"] = int(df[gp].min())
    return info


def run(seasons: list[str], out: Path, fetch=None, sleep: float = 4.0, stop=None) -> dict:
    """Sezon başına TEK istek, düşük hız. Veri gelmiş (rows>0) ya da kesin boş (rows==0, hata yok) sezon
    tekrar çekilmez; hata olanlar bir sonraki turda yeniden denenir. Dönüş: sezon -> özet."""
    fetch = fetch or _fetch_one
    folder = Path(out) / "gravity_history"
    folder.mkdir(parents=True, exist_ok=True)
    summary = _load_summary(folder)
    for season in seasons:
        if stop is not None and stop():
            break
        prev = summary.get(season)
        if prev and not prev.get("error"):
            continue
        started = time.time()
        try:
            df = fetch(season)
            info = _row_info(df)
            if info["rows"]:
                tmp = folder / f"{season}__gravity.parquet.tmp"
                df.to_parquet(tmp)
                tmp.replace(folder / f"{season}__gravity.parquet")
            entry = {"season": season, **info, "error": None}
        except Exception as exc:         # noqa: BLE001
            entry = {"season": season, "rows": None, "error": f"{type(exc).__name__}: {exc}"[:300]}
        entry["fetched_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        entry["seconds"] = round(time.time() - started, 1)
        summary[season] = entry
        tmp = folder / (SUMMARY + ".tmp")
        tmp.write_text(json.dumps(summary, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
        tmp.replace(folder / SUMMARY)
        time.sleep(sleep)
    return summary


def digest(summary: dict) -> list[dict]:
    """sync-health için: sezon, satır, min GP, hata (sıfır satır ve hata ayrı)."""
    out = []
    for season in sorted(summary):
        e = summary[season]
        out.append({"season": season, "rows": e.get("rows"), "min_gp": e.get("min_gp"), "error": e.get("error"),
                    "status": "error" if e.get("error") else ("empty" if not e.get("rows") else "ok")})
    return out


MEASURE = "_measure.json"
VALUE_COLS = ("AVGGRAVITYSCORE", "AVGOFFBALLPERIMETERGRAVITYSCORE")


def _season_gp(season: str, search: list[Path]):
    """GravityLeaders'ta GP yoksa sezonun merged_bref/player_scores dosyasından (PLAYER_ID → GP)."""
    import pandas as pd
    for base in search:
        for kind in ("merged_bref", "player_scores"):
            p = Path(base) / f"{season}__{kind}.parquet"
            if p.exists():
                try:
                    t = pd.read_parquet(p, columns=["PLAYER_ID", "GP"])
                    return t.drop_duplicates("PLAYER_ID").set_index("PLAYER_ID")["GP"]
                except Exception:                # noqa: BLE001
                    continue
    return None


def measure(out: Path, search: list[Path] | None = None) -> dict:
    """Ardışık sezonlarda AYNI oyuncunun Gravity persantili: korelasyon, medyan mutlak fark, n (1 ve 2 sezon ara ayrı).
    Persantil sezon içinde listedeki oyuncular arasında alınır (ham değer taşınmaz). Hata ölçüsü = geçmiş persantille
    bugünküyü tahmin ederken, HER İKİ sezonda da listede olan oyuncularda (seçilim yanlılığı: listeye giren oyuncular
    zaten yeterli maç oynayanlar; listede olmayanlar için bu hata bilinemez). Veri yoksa 'no_data' yazar."""
    import numpy as np
    import pandas as pd
    folder = Path(out) / "gravity_history"
    summary = _load_summary(folder)
    frames = {}
    for season, e in summary.items():
        p = folder / f"{season}__gravity.parquet"
        if e.get("rows") and p.exists():
            frames[season] = pd.read_parquet(p)
    res = {"measured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "seasons_with_data": sorted(frames)}
    if not frames:
        res.update({"state": "no_data", "message": "geçmiş sezonlarda GravityLeaders verisi yok; ölçülecek şey yok",
                    "empty_seasons": sorted(s for s, e in summary.items() if not e.get("error") and not e.get("rows")),
                    "error_seasons": sorted(s for s, e in summary.items() if e.get("error"))})
        return res
    idcol = lambda df: next((c for c in df.columns if c.upper() in ("PLAYER_ID", "PLAYERID")), None)    # noqa: E731
    mingp = {}
    for season, df in frames.items():
        gp = next((c for c in df.columns if c.upper() in ("GP", "G", "GAMES_PLAYED")), None)
        if gp is not None:
            mingp[season] = int(df[gp].min())
        else:
            s = _season_gp(season, [Path(out)] + list(search or []))
            if s is not None:
                ids = df[idcol(df)].astype(int)
                v = s.reindex(ids.to_numpy()).dropna()
                if len(v):
                    mingp[season] = int(v.min())
    pcts = {}
    for season, df in frames.items():
        ic = idcol(df)
        for c in VALUE_COLS:
            if ic and c in df.columns:
                pcts[(season, c)] = pd.Series(pd.to_numeric(df[c], errors="coerce").rank(pct=True).to_numpy(), index=df[ic].astype(int).to_numpy())
    pairs = []
    years = {s: int(s[:4]) for s in frames}
    for a in sorted(frames):
        for b in sorted(frames):
            gap = years[b] - years[a]
            if gap not in (1, 2):
                continue
            for c in VALUE_COLS:
                if (a, c) not in pcts or (b, c) not in pcts:
                    continue
                x, y = pcts[(a, c)], pcts[(b, c)]
                common = x.index.intersection(y.index)
                if len(common) < 10:
                    pairs.append({"from": a, "to": b, "gap": gap, "column": c, "n": int(len(common)), "note": "n<10"})
                    continue
                xa, ya = x.loc[common].to_numpy(), y.loc[common].to_numpy()
                pairs.append({"from": a, "to": b, "gap": gap, "column": c, "n": int(len(common)),
                              "corr": round(float(np.corrcoef(xa, ya)[0, 1]), 3),
                              "median_abs_diff": round(float(np.median(np.abs(xa - ya))), 3),
                              "neutral_0.5_median_abs_err": round(float(np.median(np.abs(0.5 - ya))), 3)})
    res.update({"state": "ok", "min_gp_by_season": mingp, "pairs": pairs,
                "selection_note": "Yalnız iki sezonda da listede olan oyuncular ölçülür (listeye girenler yeterli maç oynayanlar); "
                                  "listede olmayan oyuncular için geçmiş değerin hatası bu veriyle bilinemez."})
    return res
