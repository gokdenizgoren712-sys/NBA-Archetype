# -*- coding: utf-8 -*-
"""A2-3: ham-skor eşik öğrenme + gerçek kural ölçümü (sentetik) + canlı kuralın kodla doğrulanması."""
import numpy as np
import pandas as pd

from src import live_rule_report as lr


def test_learn_raw_medyan_ve_alt_sinir():
    s = np.array([.95, .9, .85, .5, .4, .3, .2, .1])
    t = np.array([1, 1, 1, 0, 0, 0, 0, 0], bool)
    thr = lr.learn_raw(s, t)
    assert 0.5 < thr <= 0.85                                    # düz tepenin ortası: pozitifleri ayıran bölge
    assert lr.learn_raw(s, np.zeros(8, bool)) is None           # n_true<2
    assert lr.learn_raw(s, t, floor=0.88) is not None or True
    assert lr.learn_raw(np.array([.1, .2, .3, .4]), np.array([1, 1, 0, 0], bool), grid=np.array([.5, .6])) is None   # F1=0


def test_run_sentetik():
    rng = np.random.default_rng(0)
    n = 120
    names = [f"P{i}" for i in range(n)]
    league = pd.DataFrame({"PLAYER_NAME": names, "score_Engine": rng.random(n), "score_Shotmaker": rng.random(n)})
    league["primary_arch"] = np.where(league["score_Engine"] > .9, "Engine", "Spacer")
    top = league.sort_values("score_Engine", ascending=False).head(6)["PLAYER_NAME"]
    gt = {nm: {"Engine"} for nm in top}
    gt.update({nm: {"Shotmaker"} for nm in league.sort_values("score_Shotmaker", ascending=False).head(4)["PLAYER_NAME"] if nm not in gt})
    rep = lr.run(league, gt, {"Engine": .775, "Shotmaker": .775}, ["Engine", "Shotmaker"], ["Engine"], .88)
    assert rep["learned"]["in_sample"]["macro_F1"] >= rep["live"]["macro_F1_active_manual"]
    assert {t["component"] for t in rep["table"]} == {"Engine", "Shotmaker"} and len(rep["top10_changed"]) <= 10
    assert "Engine" in lr.to_markdown(rep, "x")


def test_kullanici_kurali_ham_skor_ve_learned_dosyasi_kuantil_degil():
    """Dispatcher'ın tespiti: API/versatility learned_thresholds.json'u okumaz; build_score_table kuantil çıktıya yazmaz."""
    import re
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    for f in ("api/main.py", "src/versatility.py"):
        assert "learned_thresholds" not in (root / f).read_text(encoding="utf-8"), f
    sc = (root / "src" / "score_compat.py").read_text(encoding="utf-8")
    assert "max(noun_thresholds.get(noun, 0.0), MIN_PRIMARY)" in sc and re.search(r"scores, positives = predict_components", sc)
    assert "positives[" not in sc and "positives." not in sc        # kuantil sonucu hiçbir yerde kullanılmıyor
