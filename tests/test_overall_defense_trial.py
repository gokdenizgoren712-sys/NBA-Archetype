# -*- coding: utf-8 -*-
"""Genel puana savunma denemesi (yalnız rapor): sızıntısız ileri zincir, RAPM'siz oyuncu nötr, canlı dosyalara dokunmaz."""
import subprocess

import numpy as np
import pandas as pd
import pytest

from src import overall_defense_trial as t
from src import rapm_forecast as rf


@pytest.fixture(scope="module")
def data():
    rapm = pd.read_csv(rf.RAPM_CSV)
    scores = rf.load_scores([f"{y}-{(y + 1) % 100:02d}" for y in range(2013, 2026)])
    return rapm, scores


def test_missing_last_rapm_is_neutral_and_c_leaves_overall_unchanged(data):
    rapm, scores = data
    sc = t.season_tables(rapm, scores)
    miss = sc[~sc["has_rapm"]]
    assert len(miss) > 0 and (miss["zC"] == 0).all()
    df = sc[sc["overall_score"].notna()].assign(zA=0.0)
    sd = df.groupby("season")["overall_score"].std().to_dict()
    new = t.combine(df, "C", 0.8, sd)
    assert np.allclose(new[~df["has_rapm"]], df.loc[~df["has_rapm"], "overall_score"])         # RAPM'i olmayanın puanı DEĞİŞMEZ
    assert np.allclose(t.combine(df, "A", 0.0, sd), df["overall_score"])                       # w=0 → taban


def test_forward_chain_uses_only_earlier_targets_and_loso_signal(data):
    rapm, scores = data
    cols = [c for c in scores.columns if c.startswith("score_") and c != "score_playoff_comp"]
    s2 = scores.copy(); s2[cols] = s2[cols].fillna(0.0)
    sc = t.season_tables(rapm, s2); sc = sc[sc["overall_score"].notna()].reset_index(drop=True)
    pairs = rf.build_pairs(rapm, s2).dropna(subset=cols + ["D"]).reset_index(drop=True)
    a = t.build_signals(sc, pairs, cols, sorted(sc["season"].unique()), "2022-23")
    # 2022-23 hedefinin özellik sezonu 2021-22: sinyal o sezonu GÖRMEDEN öğrenilmiş modelden; sonraki sezonlar (hedef > test) hesaplanmaz
    assert a.loc[a["season"] == "2021-22", "rawA"].notna().all() and a.loc[a["season"] == "2023-24", "rawA"].isna().all()
    # hedef sezonu değişince (gelecek sezonu pairs'ten çıkar) test sezonu sinyali DEĞİŞMEMELİ → gelecek sızıntısı yok
    b = t.build_signals(sc, pairs[pairs["season"] <= "2022-23"].reset_index(drop=True), cols, sorted(sc["season"].unique()), "2022-23")
    x = a.loc[a["season"] == "2021-22", "rawA"].to_numpy(); y = b.loc[b["season"] == "2021-22", "rawA"].to_numpy()
    assert np.allclose(x, y)


def test_evaluate_and_report_contents_and_no_live_change(data):
    rapm, scores = data
    ev = t.evaluate(rapm, scores)
    assert set(ev["pooled"]) == {"base", *t.OPTIONS} and ev["n_pooled"] > 1000
    assert ev["pooled"]["AB"]["D"] > ev["pooled"]["base"]["D"]                                # savunma yordaması artıyor
    for T, row in ev["per_test_season"].items():
        assert T >= t.TEST_FROM and row["n_train"] > 200
    fin = t.final_table(rapm, scores, "AB")
    assert fin["w"] in t.GRID and len(fin["table"]) > 300
    md = t.to_markdown({**{"recommended": "AB", "w": fin["w"], "evaluation": ev, "share_without_last_rapm": 0.2, "n_players_2025_26": len(fin["table"]),
                           "train_r2_total": fin["train_r2_total"], "by_position": [{"pos": "C", "n": 1, "mean_delta": 0.0, "mean_zA": 0.0, "mean_zB": 0.0}, {"pos": "SG", "n": 1, "mean_delta": 0.0, "mean_zA": 0.0, "mean_zB": 0.0}],
                           "top30_by_position": {"old": {}, "new": {}}},
                        **{k: [] for k in ("risers", "fallers")},
                        "top30_old": [{"rank_old": i, "PLAYER_NAME": "x", "TEAM_ABBREVIATION": "T", "pos": "C", "overall_score": 0.5} for i in range(30)],
                        "top30_new": [{"rank_new": i, "PLAYER_NAME": "x", "TEAM_ABBREVIATION": "T", "pos": "C", "new": 0.5} for i in range(30)]})
    assert "Tek önerim ve kısıtları" in md and "SIZINTI" in md
    diff = subprocess.run(["git", "diff", "--name-only", "HEAD", "--", "config", "src/score_compat.py", "src/engine.py"], capture_output=True, text=True, cwd=rf.ROOT).stdout.strip()
    assert diff == ""                                                                        # canlı formül dosyalarına dokunulmadı
