# -*- coding: utf-8 -*-
"""Arketip v2 (E1) — sentetik veride geri kazanım, kararlılık, çok sezon sabitliği, tamlama kuralları, kalite sızıntısı yok."""
import numpy as np
import pandas as pd
import pytest

from src import archetype_v2 as av

COLS = ["USG_PCT", "PCT_FGA_3PT", "PCT_PTS_PAINT", "AST_PCT", "DREB_PCT", "PLAYER_HEIGHT_INCHES", "PCT_PTS_2PT_MR", "PCT_PTS_FB"]


def synth_X(n=240, K=3, F=12, seed=0, noise=0.03):
    rng = np.random.default_rng(seed)
    Z = rng.random((K, F)) * 0.9 + 0.05
    Z[np.arange(K), np.arange(K)] = 0.97                         # her arketipin belirgin bir özelliği
    Wt = rng.dirichlet(np.ones(K) * 0.4, n)
    X = np.clip(Wt @ Z + rng.normal(0, noise, (n, F)), 0, 1)
    return X, Wt


def season_df(Wt, Z8, seed, n=None):
    rng = np.random.default_rng(seed)
    base = Wt @ Z8
    d = pd.DataFrame({c: base[:, j] + rng.normal(0, 0.02, len(Wt)) for j, c in enumerate(COLS)})
    d["PLAYER_ID"] = np.arange(len(Wt)); d["PLAYER_NAME"] = [f"P{i}" for i in range(len(Wt))]
    d["MIN"] = 25.0; d["GP"] = 60
    d["PLAYER_HEIGHT_INCHES"] = 70 + 15 * d["PLAYER_HEIGHT_INCHES"]
    return d


def test_proj_simplex():
    V = np.random.default_rng(0).normal(size=(50, 6))
    P = av.proj_simplex(V)
    assert np.allclose(P.sum(1), 1) and (P >= -1e-12).all()
    assert np.allclose(av.proj_simplex(np.eye(4)), np.eye(4))


@pytest.mark.parametrize("kind", ["aa", "nmf", "gmm"])
def test_gercek_karisimi_geri_kazanir(kind):
    X, Wt = synth_X()
    m = av.MODELS[kind](3, seed=1, n_init=3).fit(X)
    W = m.weights(X)
    assert np.allclose(W.sum(1), 1, atol=1e-6)
    C = np.corrcoef(W.T, Wt.T)[:3, 3:]                           # öğrenilen × gerçek arketip
    assert C.max(axis=0).min() > 0.75                            # her gerçek arketip bir öğrenilen sütunla güçlü eşleşir


def test_tutulan_hucre_hatasi_dogru_k_de_dusuk():
    X, _ = synth_X(seed=2)
    e2 = av.heldout_error("aa", X, 2, reps=2)[0]
    e3 = av.heldout_error("aa", X, 3, reps=2)[0]
    assert e3 < e2                                               # gerçek K=3: K=2 yeniden kurmayı bozar


def test_kararlilik_ve_select_k():
    X, _ = synth_X(seed=3)
    st = av.bootstrap_stability("aa", X, 3, n_boot=4)
    assert st["mix_corr"] > 0.8 and st["arch_cos"] > 0.8
    df = pd.DataFrame([{"model": "aa", "K": k, "heldout_rmse": e, "heldout_se": 0.01, "arch_cos": .9, "mix_corr": c}
                       for k, e, c in [(2, .30, .95), (3, .20, .93), (4, .195, .90), (5, .19, .6), (6, .189, .5)]])
    assert av.select_k(df, tau=0.8) == {"aa": 3}                 # 4 ve 3 1-SE içinde, en küçük = 3; 5-6 kararsız
    assert av.select_k(df.assign(mix_corr=0.1), tau=0.8) == {"aa": 2}   # hiçbiri eşiği geçmezse en kararlı


def test_match_archetypes_permutasyonu_bulur():
    P = np.random.default_rng(0).random((5, 9))
    perm_true = np.array([3, 0, 4, 1, 2])
    perm, c = av.match_archetypes(P, P[perm_true] + 1e-6)
    assert (P[perm_true][perm] == P).all() or np.allclose(P[perm_true][perm], P, atol=1e-5)
    assert c > 0.99


def test_kalite_metrikleri_tarza_girmez():
    seen = set()

    class Spy(dict):
        def __getitem__(self, k):
            seen.add(k)
            return pd.Series([1.0, 2.0])

    for _, _, fn in av.STYLE:
        fn(Spy())
    assert not (seen & set(av.QUALITY_COLS)), seen & set(av.QUALITY_COLS)
    assert len(av.feature_names("full")) == len(av.STYLE) and "dreb_pct" not in av.feature_names("off") and "usg" not in av.feature_names("def")


def test_cok_sezon_sabit_arketip_ve_yerlestirme():
    K, rng = 3, np.random.default_rng(5)
    Z8 = rng.random((K, 8)) * 0.8 + 0.1
    Z8[np.arange(K), np.arange(K)] = 0.95
    W1 = rng.dirichlet(np.ones(K) * .4, 200); W2 = rng.dirichlet(np.ones(K) * .4, 200)
    frames = {"2023-24": season_df(W1, Z8, 1), "2024-25": season_df(W2, Z8, 2)}
    sp = av.ArchetypeSpace("aa", K, "full", seed=0).fit(frames)
    Z_before = sp.model.Z.copy()
    # sonraki sezon: AYNI oyuncular biraz farklı gürültüyle → aynı karışım; arketip matrisi DEĞİŞMEMELİ
    nxt = season_df(W1, Z8, 9)
    Wa, _, ma = sp.place(frames["2023-24"]); Wb, _, mb = sp.place(nxt)
    assert np.allclose(sp.model.Z, Z_before)                      # dondurulmuş
    a, b = Wa.to_numpy()[ma], Wb.to_numpy()[mb]
    cos = (a * b).sum(1) / (np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1))
    assert cos.mean() > 0.95 and (a.argmax(1) == b.argmax(1)).mean() > 0.9
    # düşük dakikalı oyuncu yerleştirilmez (NaN)
    low = nxt.copy(); low.loc[0, "MIN"] = 1.0
    Wl, _, ml = sp.place(low)
    assert not ml[0] and np.isnan(Wl.iloc[0]).all()


def test_tamlama_kurallari():
    K, n = 2, 60
    rng = np.random.default_rng(0)
    W = np.zeros((n, K)); W[:, 0] = 1.0                           # herkes grup 0'da
    W[0] = [0.6, 0.4]                                              # melez
    W[1] = [0.9, 0.1]
    comp = pd.DataFrame({"Gravity": rng.normal(0.4, 0.05, n), "Pressure": rng.normal(0.4, 0.05, n),
                         "Stretch": np.full(n, 0.85) + rng.normal(0, 0.01, n),          # grubun TANIMI (ortalama > 0.70) → sıfat olamaz
                         "Heliocentric": rng.normal(0.4, 0.05, n)})
    comp.loc[1, "Gravity"] = 0.95                                  # belirgin sapma
    comp.loc[1, "Pressure"] = 0.93
    comp.loc[1, "Heliocentric"] = 0.92                             # 3 aday → en fazla 2
    comp.loc[1, "Stretch"] = 0.99
    lab = av.make_labels(W, comp, {1: "Engine", 2: "Hub"})
    assert lab[2]["adjectives"] == [] and lab[2]["label"] == "Engine"      # sapma yok → yalın isim
    assert len(lab[1]["adjectives"]) == 2 and "Stretch" not in lab[1]["adjectives"]
    assert lab[1]["label"].endswith("Engine") and lab[1]["second"] is None
    assert lab[0]["second"] == "Hub" and lab[0]["label"].endswith("Engine/Hub")


def test_sifat_bilesikleri_eksik_sutunla_calisir():
    d = pd.DataFrame({"MIN": [30.0] * 50, "GP": [60] * 50})
    raw = av.style_features(d)                                     # hiç sütun yok → hepsi NaN
    comp = av.proposal_composites(raw, d, np.ones(50, bool))
    assert set(comp.columns) == set(av.PROPOSED_ADJ) and len(comp) == 50


def test_lineup_validation_sentetik_sinyali_yakalar():
    from src import archetype_v2_report as rp
    rng = np.random.default_rng(0)
    n, K = 60, 3
    W = rng.dirichlet(np.ones(K) * .5, n)
    ids = np.arange(n) + 1000
    prim = np.array(["A", "B", "C"])[W.argmax(1)]
    old = rng.random((n, 12))
    rows = []
    for t in range(10):
        for _ in range(25):
            pl = rng.choice(n, 5, replace=False)
            net = 6 * W[pl, 0].sum() - 4 * W[pl, 1].sum() + rng.normal(0, 1.5)       # NET karışımın birinci bileşenine bağlı
            rows.append({"GROUP_ID": "-" + "-".join(str(ids[p]) for p in pl) + "-", "TEAM_ID": t, "NET_RATING": net, "MIN": 120.0})
    r = rp.lineup_validation(pd.DataFrame(rows), ids, W, prim, old, n_rep=2)
    r2 = r["oos_weighted_R2"]
    assert r["n"] == 250 and r2["karışım (soft, K)"][0] > 0.5 > r2["bugünkü score_* toplamı (12)"][0]


def test_rapor_markdown_ve_gecis_listesi():
    from src import archetype_v2_report as rp
    tl = rp.transition_list()
    assert tl and all(f.endswith((".py", ".js", ".jsx")) and "archetype_v2" not in f for f, _ in tl)


def test_persantil_tabani_ve_veri_yok():
    n = 60
    rng = np.random.default_rng(1)
    W = np.zeros((n, 1)); W[:, 0] = 1.0
    comp = pd.DataFrame({"Slashing": rng.normal(0.45, 0.04, n), "Gravity": rng.normal(0.4, 0.04, n)})
    comp.loc[0, "Slashing"] = 0.70                                  # grup içi z büyük ama lig persantili 0.70 < taban 0.75
    comp.loc[1, "Slashing"] = 0.90
    comp.loc[2, "Gravity"] = np.nan                                 # NBA.com niteliği yok → veri yok
    lab = av.make_labels(W, comp, {1: "Engine"}, min_pct=0.75, active_thr=None)
    assert lab[0]["adjectives"] == [] and lab[1]["adjectives"] == ["Slashing"]
    assert av.make_labels(W, comp, {1: "Engine"}, min_pct=0.0, active_thr=None)[0]["adjectives"] == ["Slashing"]
    assert lab[2]["missing"] == ["Gravity"] and lab[3]["missing"] == []


def test_canli_siffat_kaynagi_ve_ek_kurallar():
    from signatures import MODIFIER_TAGS
    assert list(av.LIVE_MODIFIERS) == list(MODIFIER_TAGS) and "3-and-D" in av.LIVE_MODIFIERS
    assert set(av.PROPOSED_ADJ).isdisjoint(av.LIVE_MODIFIERS)                 # öneriler canlı listede yok
    assert not any(t[0].startswith("score_") for t in av.STYLE)                    # canlı puanlar tarz modeline girmez
    live = pd.DataFrame({"PLAYER_ID": [1, 2], **{f"score_{m}": [0.5, 0.9] for m in av.LIVE_MODIFIERS}})
    d = pd.DataFrame({"PLAYER_ID": [1, 2], "AVGGRAVITYSCORE": [np.nan, 1.0]})
    c = av.live_modifier_scores(d, live)
    assert list(c.columns) == list(av.LIVE_MODIFIERS) and np.isnan(c.loc[0, "Gravity"]) and c.loc[1, "Gravity"] == 0.9


def test_aktif_esik_varyanti():
    n = 60
    rng = np.random.default_rng(2)
    W = np.ones((n, 1))
    comp = pd.DataFrame({"Gravity": rng.normal(0.4, 0.03, n)})
    comp.loc[0, "Gravity"] = 0.80                                    # z büyük, taban 0.75 geçer, canlı eşik 0.86'yı geçmez
    base = av.make_labels(W, comp, {1: "Engine"}, min_pct=0.75, active_thr=None)      # eski kural: global taban
    act = av.make_labels(W, comp, {1: "Engine"}, active_thr={"Gravity": 0.86})
    dflt = av.make_labels(W, comp, {1: "Engine"})                                      # varsayılan = sıfat başına canlı eşik
    assert base[0]["adjectives"] == ["Gravity"] and act[0]["adjectives"] == [] and dflt[0]["adjectives"] == []
