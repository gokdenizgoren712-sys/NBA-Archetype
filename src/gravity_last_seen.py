"""Gravity: oyuncunun listede GÖRÜLEN son değerini biriktirir (şimdilik yalnız biriktirme, puana BAĞLI DEĞİL).

NBA.com GravityLeaders yalnız yeterli maçı olan oyuncuları listeliyor; oyuncu listeden düşünce (ör. sakatlık,
maç sayısı) değeri kaybolur ve canlı score_Gravity nötr 0.50'ye döner. Güncel sezon senkronu (src/build_season.py)
listeyi her gün zaten çekiyor; her tur görülen her oyuncunun son değerini (tarih, GP, sezon, sezon-içi persantil)
`{out}/gravity_last_seen.parquet` dosyasında (volume) tutar. Oyuncu listeden düşse de satırı kalır.
Kural: aynı oyuncu için YENİ sezon / daha yeni görülme eski satırı değiştirir; eski sezondan gelen veri yenisini ezmez.
"""
from __future__ import annotations

import os
from datetime import date
from pathlib import Path

import pandas as pd

FILE = "gravity_last_seen.parquet"
VALUE_COLS = ("AVGGRAVITYSCORE", "AVGOFFBALLPERIMETERGRAVITYSCORE")


def accumulate(merged: pd.DataFrame, season: str, out: Path, today: date | None = None) -> dict:
    """merged: fetch_full_season çıktısı (PLAYER_ID, PLAYER_NAME, GP, Gravity sütunları). Dönüş: özet (sayılar)."""
    cols = [c for c in VALUE_COLS if c in merged.columns]
    if not cols or "PLAYER_ID" not in merged.columns:
        return {"listed": 0, "stored": 0, "note": "no gravity columns"}
    seen = merged[merged[cols[0]].notna()].drop_duplicates("PLAYER_ID").copy()
    if seen.empty:
        return {"listed": 0, "stored": 0, "note": "gravity list empty"}
    on = (today or date.today()).isoformat()
    new = pd.DataFrame({"PLAYER_ID": seen["PLAYER_ID"].astype(int).to_numpy(),
                        "PLAYER_NAME": seen.get("PLAYER_NAME", pd.Series("", index=seen.index)).to_numpy(),
                        "SEASON": season, "SEEN_ON": on,
                        "GP": pd.to_numeric(seen.get("GP"), errors="coerce").to_numpy()})
    for c in cols:
        v = pd.to_numeric(seen[c], errors="coerce")
        new[c] = v.to_numpy()
        new[c + "_PCT"] = v.rank(pct=True).to_numpy()            # sezon-içi persantil (listedeki oyuncular arasında)
    new["LIST_N"] = int(len(seen))
    path = Path(out) / FILE
    if path.exists():
        prior = pd.read_parquet(path)
        newer = set(prior.loc[prior["SEASON"] > season, "PLAYER_ID"])      # daha YENİ sezondan görülmüş oyuncu ezilmez
        new = new[~new["PLAYER_ID"].isin(newer)]
        allrows = pd.concat([prior[~prior["PLAYER_ID"].isin(new["PLAYER_ID"])], new], ignore_index=True)
    else:
        allrows = new
    Path(out).mkdir(parents=True, exist_ok=True)
    tmp = Path(out) / (FILE + ".tmp")
    allrows.to_parquet(tmp)
    os.replace(tmp, path)
    return {"listed": int(len(seen)), "stored": int(len(allrows)), "dropped_but_kept": int(len(allrows) - len(seen))}
