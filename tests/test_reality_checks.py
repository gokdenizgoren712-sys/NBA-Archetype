# -*- coding: utf-8 -*-
import pandas as pd
from pathlib import Path
from src import reality_checks as rc

ROOT = Path(__file__).resolve().parent.parent


def test_committed_2025_26_rapor_uretir():
    d = pd.read_parquet(ROOT / "data" / "2025-26__player_scores.parquet")
    rows = rc.run_checks(d)
    assert len(rows) >= 15 and all(r["status"] in ("OK", "UYARI") for r in rows)
    assert "UYARI" in rc.to_markdown(rows, "x") or "OK" in rc.to_markdown(rows, "x")


def test_bozuk_veri_uyari_verir():
    d = pd.read_parquet(ROOT / "data" / "2025-26__player_scores.parquet").copy()
    d.loc[d.index[0], "score_Engine"] = 1.7          # aralık dışı
    d.loc[d.index[1], "PLAYER_ID"] = d.loc[d.index[2], "PLAYER_ID"]   # çift kimlik
    st = {r["check"]: r["status"] for r in rc.run_checks(d)}
    assert st["Skorlar [0,1] aralığında"] == "UYARI" and st["PLAYER_ID tekil"] == "UYARI"
