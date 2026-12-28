# -*- coding: utf-8 -*-
"""B3 — RAPM (Regularized Adjusted Plus-Minus), hücum (O) ve savunma (D) ayrı. SAF fonksiyonlar.

Gözlem: lineups.game_segments'in 5v5 dilimleri. Her dilim iki gözleme açılır (A hücum/B savunma ve tersi):
  y = hücum takımının 100 top başına sayısı, ağırlık = tahmini top sayısı, X = hücumdaki 5 oyuncu (O sütunu, +1) ve
  savunmadaki 5 oyuncu (D sütunu, +1; katsayı = savunmanın YEDİĞİ fazladan sayı → raporlarken işaret çevrilir).
Model: y = μ + Σ O_i + Σ d_j.  Ridge: μ cezasız, oyuncu katsayıları λ·||β − prior||² ile prior'a (geçen sezon RAPM'inin
c katı; yoksa 0) çekilir. λ ve c oyun-bazlı K-fold CV ile seçilir (aynı maç tek parçada).
Sonuç birimi: O = hücumda 100 top başına lig ortalamasının üstüne eklediği sayı; D = savunmada 100 top başına
ÖNLEDİĞİ sayı (= −d, pozitif iyi); RAPM = O + D. Ev sahası etkisi modellenmez (dilim ev/deplasman taşımıyor).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import sparse

LAMBDAS = (250.0, 500.0, 1000.0, 2000.0, 4000.0, 8000.0, 16000.0)
PRIOR_SCALES = (0.0, 0.5, 1.0)
K_FOLDS = 5
class FitBudgetExceeded(Exception):
    """fit sırasında süre sınırı aşıldı (derived.BudgetExceeded ile aynı rolde; derived çevirir)."""


OBS_COLS = ["game_id", "off_team", "def_team", "off_players", "def_players", "poss", "pts", "secs"]


def observations(segs: pd.DataFrame) -> pd.DataFrame:
    """lineups.game_segments çıktısı (maç başına ardışık [takım0, takım1] çiftleri) → hücum/savunma gözlemleri.
    Çifti doğrulanamayan (tek sayıda satır, aynı takım, farklı süre) maçlar atılır. Aynı (maç, hücum, savunma) toplanır."""
    if segs is None or segs.empty:
        return pd.DataFrame(columns=OBS_COLS)
    rows = []
    for gid, g in segs.groupby("game_id", sort=False):
        if len(g) % 2:
            continue
        a, b = g.iloc[0::2].reset_index(drop=True), g.iloc[1::2].reset_index(drop=True)
        ok = (a["team_id"].to_numpy() != b["team_id"].to_numpy()) & np.isclose(a["secs"].to_numpy(float), b["secs"].to_numpy(float))
        if not ok.all():
            continue
        for x, y in ((a, b), (b, a)):
            rows.append(pd.DataFrame({"game_id": gid, "off_team": x["team_id"], "def_team": y["team_id"],
                                      "off_players": x["players"], "def_players": y["players"],
                                      "poss": x["poss_for"].astype(float), "pts": x["pts_for"].astype(float),
                                      "secs": x["secs"].astype(float)}))
    if not rows:
        return pd.DataFrame(columns=OBS_COLS)
    o = pd.concat(rows, ignore_index=True)
    o = o[o["poss"] > 0]
    return o.groupby(["game_id", "off_team", "def_team", "off_players", "def_players"], as_index=False, sort=False)[
        ["poss", "pts", "secs"]].sum()[OBS_COLS]


def design(obs: pd.DataFrame, players: list[int]):
    """Seyrek X (n × (1+2N)): [1 | O sütunları | D sütunları]. Oyuncu sırası = players. Vektörel (satır başına Python döngüsü yok);
    her satırda hücum ve savunma kümesi aynı uzunlukta (5) değilse genel yola düşer."""
    n, N = len(obs), len(players)
    pl = np.asarray(players, dtype=np.int64)
    order = np.argsort(pl)
    off_l, def_l = list(obs["off_players"]), list(obs["def_players"])
    lens = {len(t) for t in off_l} | {len(t) for t in def_l}
    if n and len(lens) == 1:
        k = lens.pop()
        off = np.asarray(off_l, dtype=np.int64).reshape(n, k)
        dfn = np.asarray(def_l, dtype=np.int64).reshape(n, k)
        io = order[np.searchsorted(pl[order], off)]                    # oyuncu → sütun sırası
        idf = order[np.searchsorted(pl[order], dfn)]
        rows = np.concatenate([np.repeat(np.arange(n), k), np.repeat(np.arange(n), k), np.arange(n)])
        cols = np.concatenate([(1 + io).ravel(), (1 + N + idf).ravel(), np.zeros(n, dtype=np.int64)])
    else:
        idx = {int(p): i for i, p in enumerate(players)}
        r, c = [], []
        for kk, (off, dfn) in enumerate(zip(off_l, def_l)):
            for p in off:
                r.append(kk); c.append(1 + idx[int(p)])
            for p in dfn:
                r.append(kk); c.append(1 + N + idx[int(p)])
        r.extend(range(n)); c.extend([0] * n)
        rows, cols = np.asarray(r), np.asarray(c)
    return sparse.csr_matrix((np.ones(len(rows)), (rows, cols)), shape=(n, 1 + 2 * N))


def _normal(X, w, y):
    Xw = X.multiply(w[:, None]).tocsr()
    return (X.T @ Xw).toarray(), np.asarray(Xw.T @ y).ravel()


def _solve(A, b, lam: float, prior: np.ndarray):
    """(A + λ·P) β = b + λ·P·prior, P = oyuncu sütunlarında birim, intercept'te 0."""
    P = np.ones(A.shape[0]); P[0] = 0.0
    M = A + np.diag(lam * P)
    rhs = b + lam * P * prior
    return np.linalg.solve(M, rhs)


def fit(obs: pd.DataFrame, prior_O: dict | None = None, prior_D: dict | None = None, lambdas=LAMBDAS,
        scales=PRIOR_SCALES, k: int = K_FOLDS, deadline: float | None = None, progress=None) -> dict:
    """λ ve prior ölçeği CV ile seçilir, sonra tüm veriyle son uyum. Dönen: players, O, D (önlenen), rapm, poss, lam,
    prior_scale, cv (λ×c MSE tablosu), null_mse, cv_mse, r2 (CV'de sabit-ortalama modeline göre)."""
    import time
    tmg = {"normal_ms": 0, "solve_ms": 0, "predict_ms": 0, "solves": 0}
    t_fit = time.time()
    if obs.empty:
        return {"players": [], "ok": False}
    players = sorted({int(p) for t in obs["off_players"] for p in t} | {int(p) for t in obs["def_players"] for p in t})
    N = len(players)
    X = design(obs, players)
    y = (obs["pts"].to_numpy(float) / obs["poss"].to_numpy(float)) * 100.0
    w = obs["poss"].to_numpy(float)
    # prior vektörü (d = −D: savunmada katsayı işareti ters)
    pO = np.array([float((prior_O or {}).get(p, 0.0)) for p in players])
    pD = np.array([-float((prior_D or {}).get(p, 0.0)) for p in players])
    base_prior = np.concatenate([[0.0], pO, pD])
    # oyun-bazlı fold'lar (kararlı: sıralı oyun listesi → döngüsel atama)
    ng = int(obs["game_id"].nunique())
    k = min(k, ng)
    if k < 2:                                                # CV yapılamayacak kadar az maç: orta λ, prior yok, R² yok
        A, b = _normal(X, w, y)
        beta = _solve(A, b, 2000.0, np.zeros(2 * N + 1))
        return _pack(beta, N, X, w, players, 2000.0, 0.0, {}, None, None, len(obs))
    games = {g: i % k for i, g in enumerate(sorted(obs["game_id"].unique()))}
    fold = obs["game_id"].map(games).to_numpy()
    parts = []
    t = time.time()
    for f in range(k):
        te = fold == f
        parts.append((te, *_normal(X[~te], w[~te], y[~te])))
    tmg["normal_ms"] = int((time.time() - t) * 1000)
    cv, null = {}, []
    for c in (scales if (prior_O or prior_D) else (0.0,)):
        prior = c * base_prior
        prior[0] = 0.0
        for lam in lambdas:
            if deadline is not None and time.time() > deadline:       # fit adımları arasında süre denetimi (kilidi uzun tutmasın)
                raise FitBudgetExceeded(f"fit: {len(cv)}/{len(scales if (prior_O or prior_D) else (0.0,)) * len(lambdas)} (c,λ) combos")
            se = sw = 0.0
            for te, A, b in parts:
                t = time.time()
                beta = _solve(A, b, lam, prior)
                tmg["solve_ms"] += int((time.time() - t) * 1000); tmg["solves"] += 1
                # prior intercept'e girmediği için μ cezasız çözümde zaten tahmin edilir
                t = time.time()
                pred = X[te] @ beta
                se += float((w[te] * (y[te] - pred) ** 2).sum()); sw += float(w[te].sum())
                tmg["predict_ms"] += int((time.time() - t) * 1000)
            cv[(c, lam)] = se / sw
            if progress:
                progress(len(cv), len(scales if (prior_O or prior_D) else (0.0,)) * len(lambdas))
    for te, A, b in parts:                                 # null: yalnız ağırlıklı ortalama (eğitim fold'larından)
        mu = float((w[~te] * y[~te]).sum() / w[~te].sum())
        null.append((float((w[te] * (y[te] - mu) ** 2).sum()), float(w[te].sum())))
    null_mse = sum(a for a, _ in null) / sum(b for _, b in null)
    (best_c, best_lam), best_mse = min(cv.items(), key=lambda kv: kv[1])
    A, b = _normal(X, w, y)
    prior = best_c * base_prior
    prior[0] = 0.0
    beta = _solve(A, b, best_lam, prior)
    tmg["total_ms"] = int((time.time() - t_fit) * 1000)
    out = _pack(beta, N, X, w, players, best_lam, best_c, cv, best_mse, null_mse, len(obs))
    out["timing"] = tmg
    return out


def _pack(beta, N, X, w, players, lam, c, cv, cv_mse, null_mse, n_obs) -> dict:
    O, d = beta[1:1 + N], beta[1 + N:]
    D = -d
    # oyuncu başına top: hücum (O sütunu) ve savunma (D sütunu) için toplam top
    poss_off = np.asarray(X[:, 1:1 + N].multiply(w[:, None]).sum(axis=0)).ravel()
    poss_def = np.asarray(X[:, 1 + N:].multiply(w[:, None]).sum(axis=0)).ravel()
    return {"ok": True, "players": players, "O": O, "D": D, "rapm": O + D, "poss_off": poss_off, "poss_def": poss_def,
            "intercept": float(beta[0]), "lam": float(lam), "prior_scale": float(c),
            "cv": {f"{a}|{b}": round(v, 4) for (a, b), v in cv.items()},
            "cv_mse": None if cv_mse is None else round(cv_mse, 4), "null_mse": None if null_mse is None else round(null_mse, 4),
            "r2": None if cv_mse is None else round(1.0 - cv_mse / null_mse, 5), "n_obs": int(n_obs)}


def player_team(obs: pd.DataFrame) -> dict[int, int]:
    """Oyuncu → en çok hücum topu oynadığı takım."""
    cnt: dict[tuple, float] = {}
    for tm, pl, p in zip(obs["off_team"], obs["off_players"], obs["poss"]):
        for x in pl:
            cnt[(int(x), int(tm))] = cnt.get((int(x), int(tm)), 0.0) + float(p)
    best: dict[int, tuple] = {}
    for (pid, tm), v in cnt.items():
        if pid not in best or v > best[pid][1]:
            best[pid] = (tm, v)
    return {p: t for p, (t, _) in best.items()}


def to_frame(res: dict, obs: pd.DataFrame, season: str, names: dict | None = None, teams: dict | None = None) -> pd.DataFrame:
    if not res.get("ok"):
        return pd.DataFrame(columns=["season", "person_id", "name", "team", "poss_off", "poss_def", "O", "D", "RAPM", "rank"])
    pt = player_team(obs)
    df = pd.DataFrame({"season": season, "person_id": res["players"], "poss_off": res["poss_off"].round(1),
                       "poss_def": res["poss_def"].round(1), "O": res["O"].round(3), "D": res["D"].round(3),
                       "RAPM": res["rapm"].round(3)})
    df["name"] = df["person_id"].map(names or {})
    df["team"] = df["person_id"].map(pt).map(teams or {})
    df["rank"] = df["RAPM"].rank(ascending=False, method="min").astype(int)
    return df.sort_values("RAPM", ascending=False).reset_index(drop=True)
