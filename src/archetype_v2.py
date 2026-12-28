# -*- coding: utf-8 -*-
"""Arketip v2 (E1) — veriden türeyen KARIŞIM arketipleri (PROTOTİP; canlı primary_arch/score_* DEĞİŞMEZ).

Plan: docs/plans/arketip-v2.md. Oyuncu = %60 X + %25 Y … (sert küme değil). Girdi yalnız TARZ metrikleri (ne yapıyor); kalite
(TS%, rating, PIE, BPM, xPts, RAPM) bu modüle girmez. Metrikler sezon-içi havuz PERSANTİLİ → sezonlar arası taşınabilir.
Üç model aynı arayüzle: AA (arketipsel analiz, simplex), NMF (çift kodlu), GMM (yumuşak, diyagonal).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment

MIN_POOL_MIN = 700           # eğitim havuzu: sezon toplam dakikası (GP×MIN)
MIN_PLACE_MIN = 200          # yerleştirme için alt sınır


def _div(a, b):
    a = pd.to_numeric(a, errors="coerce"); b = pd.to_numeric(b, errors="coerce")
    return (a / b.where(b > 0)).astype(float)


# ── TARZ ÖZELLİKLERİ (kalite YOK) ────────────────────────────────────────────
# (ad, grup, fonksiyon). grup: off | def | both. Tüm sütunlar nba_api PerGame ölçeğinde (MIN = maç başı dakika).
STYLE = [
    ("usg",            "off",  lambda d: d["USG_PCT"]),
    ("fga_pm",         "off",  lambda d: _div(d["FGA"], d["MIN"])),
    ("p3_share",       "off",  lambda d: d["PCT_FGA_3PT"]),
    ("cs_share",       "off",  lambda d: _div(d["CATCH_SHOOT_FGA"], d["FGA"])),
    ("pu_share",       "off",  lambda d: _div(d["PULL_UP_FGA"], d["FGA"])),
    ("drive_share",    "off",  lambda d: _div(d["DRIVE_FGA"], d["FGA"])),
    ("drives_pm",      "off",  lambda d: _div(d["DRIVES"], d["MIN"])),
    ("drive_pass",     "off",  lambda d: d["DRIVE_PASSES_PCT"]),
    ("mid_pts",        "off",  lambda d: d["PCT_PTS_2PT_MR"]),
    ("paint_pts",      "off",  lambda d: d["PCT_PTS_PAINT"]),
    ("fb_pts",         "off",  lambda d: d["PCT_PTS_FB"]),
    ("ft_pts",         "off",  lambda d: d["PCT_PTS_FT"]),
    ("fta_rate",       "off",  lambda d: _div(d["FTA"], d["FGA"])),
    ("unast",          "off",  lambda d: d["PCT_UAST_FGM"]),
    ("ast_pct",        "off",  lambda d: d["AST_PCT"]),
    ("pot_ast_pm",     "off",  lambda d: _div(d["POTENTIAL_AST"], d["MIN"])),
    ("passes_pm",      "off",  lambda d: _div(d["PASSES_MADE"], d["MIN"])),
    ("touches_pm",     "off",  lambda d: _div(d["TOUCHES"], d["MIN"])),
    ("top_pm",         "off",  lambda d: _div(d["TIME_OF_POSS"], d["MIN"])),
    ("sec_touch",      "off",  lambda d: d["AVG_SEC_PER_TOUCH"]),
    ("drib_touch",     "off",  lambda d: d["AVG_DRIB_PER_TOUCH"]),
    ("paint_touch",    "off",  lambda d: _div(d["PAINT_TOUCHES"], d["TOUCHES"])),
    ("post_touch",     "off",  lambda d: _div(d["POST_TOUCHES"], d["TOUCHES"])),
    ("elbow_touch",    "off",  lambda d: _div(d["ELBOW_TOUCHES"], d["TOUCHES"])),
    ("screen_pm",      "off",  lambda d: _div(d["SCREEN_ASSISTS"], d["MIN"])),
    ("oreb_pct",       "off",  lambda d: d["OREB_PCT"]),
    ("speed_off",      "off",  lambda d: d["AVG_SPEED_OFF"]),
    ("dist_off_pm",    "off",  lambda d: _div(d["DIST_MILES_OFF"], d["MIN"])),
    ("dreb_pct",       "def",  lambda d: d["DREB_PCT"]),
    ("blk_pm",         "def",  lambda d: _div(d["BLK"], d["MIN"])),
    ("stl_pm",         "def",  lambda d: _div(d["STL"], d["MIN"])),
    ("defl_pm",        "def",  lambda d: _div(d["DEFLECTIONS"], d["MIN"])),
    ("contest_pm",     "def",  lambda d: _div(d["CONTESTED_SHOTS"], d["MIN"])),
    ("contest_rim",    "def",  lambda d: _div(d["CONTESTED_SHOTS_2PT"], d["CONTESTED_SHOTS"])),
    ("boxout_pm",      "def",  lambda d: _div(d["BOX_OUTS"], d["MIN"])),
    ("loose_def_pm",   "def",  lambda d: _div(d["DEF_LOOSE_BALLS_RECOVERED"], d["MIN"])),
    ("charges_pm",     "def",  lambda d: _div(d["CHARGES_DRAWN"], d["MIN"])),
    ("pf_pm",          "def",  lambda d: _div(d["PF"], d["MIN"])),
    ("speed_def",      "def",  lambda d: d["AVG_SPEED_DEF"]),
    ("dist_def_pm",    "def",  lambda d: _div(d["DIST_MILES_DEF"], d["MIN"])),
    ("height",         "both", lambda d: d["PLAYER_HEIGHT_INCHES"]),
    ("weight",         "both", lambda d: d["PLAYER_WEIGHT"]),
]
# Kalite / sonuç metrikleri: TARZA GİRMEZ (sızıntı kontrolü testte). Ayrı sütunda gösterilir.
QUALITY_COLS = ["TS_PCT", "EFG_PCT", "OFF_RATING", "DEF_RATING", "NET_RATING", "PIE", "BPM", "OBPM", "DBPM", "PLUS_MINUS",
                "FG_PCT", "FG3_PCT", "FT_PCT", "AST_TO", "TM_TOV_PCT"]
FEATURE_GROUPS = {"off": ["off", "both"], "def": ["def", "both"], "full": ["off", "def", "both"]}


def feature_names(group: str = "full") -> list[str]:
    return [n for n, g, _ in STYLE if g in FEATURE_GROUPS[group]]


def total_minutes(d: pd.DataFrame) -> pd.Series:
    return pd.to_numeric(d["MIN"], errors="coerce").fillna(0) * pd.to_numeric(d["GP"], errors="coerce").fillna(0)


def style_features(d: pd.DataFrame) -> pd.DataFrame:
    """Ham tarz değerleri (oyuncu × özellik). Eksik sütun → NaN (sezon/lig desteği: kapsamı raporla)."""
    out = {}
    for name, _, fn in STYLE:
        try:
            out[name] = pd.to_numeric(fn(d), errors="coerce").to_numpy(float)
        except KeyError:
            out[name] = np.full(len(d), np.nan)
    return pd.DataFrame(out, index=d.index)


def to_percentile(raw: pd.DataFrame, ref: pd.DataFrame) -> pd.DataFrame:
    """Her özelliği `ref` (sezon havuzu) dağılımına göre [0,1] persantile çevirir (ortalama sıra; eksik → ref medyanı)."""
    out = pd.DataFrame(index=raw.index, columns=raw.columns, dtype=float)
    for c in raw.columns:
        r = np.sort(ref[c].dropna().to_numpy(float))
        if len(r) == 0:
            out[c] = 0.5
            continue
        x = raw[c].to_numpy(float)
        lo = np.searchsorted(r, x, side="left"); hi = np.searchsorted(r, x, side="right")
        p = (lo + hi) / 2 / len(r)
        out[c] = np.where(np.isnan(x), 0.5, p)
    return out


def season_matrix(d: pd.DataFrame, group: str = "full", min_pool: int = MIN_POOL_MIN, min_place: int = MIN_PLACE_MIN):
    """(P_pool, P_place, ids_pool, ids_place, raw): sezon verisinden persantil matrisleri. Havuz = eğitim; place = yerleştirilecek."""
    d = d.reset_index(drop=True)
    raw = style_features(d)[feature_names(group)]
    tm = total_minutes(d)
    pool_mask = (tm >= min_pool).to_numpy()
    place_mask = (tm >= min_place).to_numpy()
    ref = raw[pool_mask]
    P = to_percentile(raw, ref)
    return P, pool_mask, place_mask


# ── simplex yardımcıları ─────────────────────────────────────────────────────

def proj_simplex(V: np.ndarray) -> np.ndarray:
    """Satır-satır simplex izdüşümü (toplam 1, ≥0)."""
    n, k = V.shape
    U = np.sort(V, axis=1)[:, ::-1]
    css = np.cumsum(U, axis=1) - 1
    ind = np.arange(1, k + 1)
    cond = U - css / ind > 0
    rho = cond.sum(axis=1)
    theta = css[np.arange(n), rho - 1] / rho
    return np.maximum(V - theta[:, None], 0)


def _solve_weights_simplex(X, Z, M=None, iters=400, A0=None):
    """min_A ||M∘(X − A Z)||² , A satırları simplex. İzdüşümlü gradyan."""
    n, K = X.shape[0], Z.shape[0]
    A = np.full((n, K), 1.0 / K) if A0 is None else A0.copy()
    Mw = np.ones_like(X) if M is None else M
    L = 2 * np.linalg.norm(Z, 2) ** 2 + 1e-9
    for _ in range(iters):
        R = Mw * (A @ Z - X)
        A = proj_simplex(A - (2 * R @ Z.T) / L)
    return A


# ── modeller ─────────────────────────────────────────────────────────────────

class _Base:
    name = "base"

    def profiles(self, X, W):
        """Model-bağımsız arketip profili: karışım ağırlıklı ortalama persantil (K×F)."""
        w = W.sum(0)[:, None] + 1e-12
        return (W.T @ X) / w


class AA(_Base):
    """Arketipsel analiz: arketip = veri noktalarının dışbükey karışımı; oyuncu = arketiplerin simplex karışımı."""
    name = "aa"

    def __init__(self, K, seed=0, n_init=4, iters=250):
        self.K, self.seed, self.n_init, self.iters = K, seed, n_init, iters

    def fit(self, X, M=None):
        rng = np.random.default_rng(self.seed)
        n = X.shape[0]
        Mw = np.ones_like(X) if M is None else M
        best = (np.inf, None)
        for _ in range(self.n_init):
            # furthest-sum başlangıcı (rastgele ilk nokta)
            idx = [int(rng.integers(n))]
            for _k in range(self.K - 1):
                d = np.min(((X[:, None, :] - X[idx][None]) ** 2).sum(-1), axis=1)
                idx.append(int(np.argmax(d + rng.random(n) * 1e-6)))
            B = np.full((self.K, n), 0.02 / max(n - self.K, 1)); B[np.arange(self.K), idx] = 0.98
            B = proj_simplex(B)
            A = np.full((n, self.K), 1.0 / self.K)
            for _it in range(self.iters):
                Z = B @ X
                A = _solve_weights_simplex(X, Z, M, iters=12, A0=A)
                R = Mw * (A @ Z - X)
                G = (2 * A.T @ R) @ X.T                                   # dL/dB (K×n)
                L = 2 * (np.linalg.norm(A, 2) ** 2) * (np.linalg.norm(X, 2) ** 2) + 1e-9
                B = proj_simplex(B - G / L)
            Z = B @ X
            A = _solve_weights_simplex(X, Z, M, iters=60, A0=A)
            err = float((Mw * (A @ Z - X)) .__pow__(2).sum())
            if err < best[0]:
                best = (err, Z)
        self.Z = best[1]
        return self

    def weights(self, X, M=None):
        return _solve_weights_simplex(X, self.Z, M)

    def recon(self, W):
        return W @ self.Z


class NMFMix(_Base):
    """NMF (çift kodlu: [p, 1−p] → düşük tarz de ifade edilebilir); karışım = satır-normalize W."""
    name = "nmf"

    def __init__(self, K, seed=0, n_init=4, iters=300):
        self.K, self.seed, self.n_init, self.iters = K, seed, n_init, iters

    @staticmethod
    def _dual(X):
        return np.hstack([X, 1 - X])

    def _mw(self, Xd, H, M, W0=None, iters=200):
        rng = np.random.default_rng(self.seed)
        n = Xd.shape[0]
        W = rng.random((n, self.K)) + 0.1 if W0 is None else W0
        Md = np.ones_like(Xd) if M is None else np.hstack([M, M])
        for _ in range(iters):
            W *= ((Md * Xd) @ H.T) / (((Md * (W @ H)) @ H.T) + 1e-9)
        return W

    def fit(self, X, M=None):
        rng = np.random.default_rng(self.seed)
        Xd = self._dual(X)
        Md = np.ones_like(Xd) if M is None else np.hstack([M, M])
        best = (np.inf, None)
        for _ in range(self.n_init):
            W = rng.random((Xd.shape[0], self.K)) + 0.1
            H = rng.random((self.K, Xd.shape[1])) + 0.1
            for _it in range(self.iters):
                H *= (W.T @ (Md * Xd)) / ((W.T @ (Md * (W @ H))) + 1e-9)
                W *= ((Md * Xd) @ H.T) / (((Md * (W @ H)) @ H.T) + 1e-9)
            err = float((Md * (W @ H - Xd)) ** 2).sum() if False else float(((Md * (W @ H - Xd)) ** 2).sum())
            if err < best[0]:
                best = (err, H)
        self.H = best[1]
        return self

    def weights(self, X, M=None):
        W = self._mw(self._dual(X), self.H, M)
        s = W.sum(1, keepdims=True)
        return W / (s + 1e-12)

    def recon(self, W):
        # normalize edilmiş W'yi ölçekle: yeniden kurmayı çift kodlu uzayda yap, sonra ilk F sütun
        Xd = W @ self.H
        F = Xd.shape[1] // 2
        return np.clip((Xd[:, :F] + (1 - Xd[:, F:])) / 2, 0, 1)

    # NMF'de normalize edilmiş karışım ölçek bilgisini kaybeder → recon için ölçek: en-küçük kareler (satır başına tek skaler)
    def recon_scaled(self, X, W, M=None):
        base = W @ self.H
        Md = np.ones_like(base) if M is None else np.hstack([M, M])
        Xd = self._dual(X)
        s = ((Md * base) * Xd).sum(1) / (((Md * base) ** 2).sum(1) + 1e-12)
        out = base * s[:, None]
        F = out.shape[1] // 2
        return np.clip((out[:, :F] + (1 - out[:, F:])) / 2, 0, 1)


class GMMMix(_Base):
    """Yumuşak GMM (diyagonal kov.): karışım = posterior sorumluluklar."""
    name = "gmm"

    def __init__(self, K, seed=0, n_init=4, iters=100):
        self.K, self.seed, self.n_init, self.iters = K, seed, n_init, iters

    def fit(self, X, M=None):
        from sklearn.mixture import GaussianMixture
        Xf = X.copy()
        if M is not None:
            Xf = np.where(M > 0, X, np.nanmean(np.where(M > 0, X, np.nan), axis=0))
        gm = GaussianMixture(self.K, covariance_type="diag", n_init=self.n_init, max_iter=self.iters, reg_covar=1e-3,
                             random_state=self.seed).fit(Xf)
        if M is not None:                                                # EM-imputasyon turu: maskeli hücreleri koşullu ortalamayla doldur
            self._set(gm)
            W = self.weights(X, M)
            Xf = np.where(M > 0, X, W @ self.mu)
            gm = GaussianMixture(self.K, covariance_type="diag", n_init=self.n_init, max_iter=self.iters, reg_covar=1e-3,
                                 random_state=self.seed).fit(Xf)
        self._set(gm)
        return self

    def _set(self, gm):
        self.mu, self.var, self.pi = gm.means_, gm.covariances_, gm.weights_
        self.Z = self.mu

    def weights(self, X, M=None):
        Mw = np.ones_like(X) if M is None else M
        ll = np.empty((X.shape[0], self.K))
        for k in range(self.K):
            lp = -0.5 * (((X - self.mu[k]) ** 2) / self.var[k] + np.log(2 * np.pi * self.var[k]))
            ll[:, k] = np.log(self.pi[k] + 1e-300) + (lp * Mw).sum(1)
        ll -= ll.max(1, keepdims=True)
        W = np.exp(ll)
        return W / W.sum(1, keepdims=True)

    def recon(self, W):
        return W @ self.mu


MODELS = {"aa": AA, "nmf": NMFMix, "gmm": GMMMix}


def _recon(model, X, W, M=None):
    return model.recon_scaled(X, W, M) if isinstance(model, NMFMix) else model.recon(W)


# ── K seçimi: tutulan-hücre hatası + bootstrap kararlılığı ──────────────────

def heldout_error(kind: str, X: np.ndarray, K: int, frac=0.1, reps=3, seed=0) -> tuple[float, float]:
    """Rastgele %frac hücre maskelenir; model kalan hücrelerden öğrenir ve maskeli hücreleri tahmin eder. (RMSE ort., SE)."""
    errs = []
    for r in range(reps):
        rng = np.random.default_rng(seed + 100 * r)
        hide = rng.random(X.shape) < frac
        M = (~hide).astype(float)
        m = MODELS[kind](K, seed=seed + r).fit(X, M)
        W = m.weights(X, M)
        Xh = _recon(m, X, W, M)
        errs.append(float(np.sqrt(((Xh - X)[hide] ** 2).mean())))
    return float(np.mean(errs)), float(np.std(errs, ddof=1) / np.sqrt(len(errs))) if len(errs) > 1 else 0.0


def match_archetypes(Pa: np.ndarray, Pb: np.ndarray):
    """Macar eşlemesi (mean-centered kosinüs). (perm, ort. kosinüs): Pb[perm[k]] ↔ Pa[k]."""
    A = Pa - Pa.mean(0); B = Pb - Pb.mean(0)
    A = A / (np.linalg.norm(A, axis=1, keepdims=True) + 1e-12); B = B / (np.linalg.norm(B, axis=1, keepdims=True) + 1e-12)
    S = A @ B.T
    r, c = linear_sum_assignment(-S)
    return c[np.argsort(r)], float(S[r, c].mean())


def bootstrap_stability(kind: str, X: np.ndarray, K: int, n_boot=12, seed=0, base=None) -> dict:
    """Satır bootstrap'iyle yeniden öğrenme; eşleşen arketip kosinüsü + oyuncu-karışım korelasyonu (her arketip sütunu)."""
    base = base or MODELS[kind](K, seed=seed).fit(X)
    Wb = base.weights(X); Pb = base.profiles(X, Wb)
    rng = np.random.default_rng(seed + 7)
    cos, wcor = [], []
    for b in range(n_boot):
        idx = rng.integers(0, X.shape[0], X.shape[0])
        m = MODELS[kind](K, seed=seed + 1 + b).fit(X[idx])
        W = m.weights(X)
        perm, c = match_archetypes(Pb, m.profiles(X, W))
        Wm = W[:, perm]
        cs = [np.corrcoef(Wb[:, k], Wm[:, k])[0, 1] if Wb[:, k].std() > 1e-9 and Wm[:, k].std() > 1e-9 else 0.0 for k in range(K)]
        cos.append(c); wcor.append(float(np.nanmean(cs)))
    return {"arch_cos": float(np.mean(cos)), "mix_corr": float(np.mean(wcor)), "mix_corr_sd": float(np.std(wcor))}


def sweep(X: np.ndarray, kinds=("aa", "nmf", "gmm"), ks=range(2, 11), n_boot=10, reps=3, seed=0) -> pd.DataFrame:
    rows = []
    for kind in kinds:
        for K in ks:
            err, se = heldout_error(kind, X, K, reps=reps, seed=seed)
            st = bootstrap_stability(kind, X, K, n_boot=n_boot, seed=seed)
            rows.append({"model": kind, "K": K, "heldout_rmse": round(err, 4), "heldout_se": round(se, 4),
                         "arch_cos": round(st["arch_cos"], 3), "mix_corr": round(st["mix_corr"], 3)})
    return pd.DataFrame(rows)


def select_k(df: pd.DataFrame, tau: float = 0.80) -> dict:
    """Model başına K: karışım-kararlılığı ≥ tau olan K'ler arasında hatası en düşüğün 1-SE içindeki EN KÜÇÜK K.
    Hiçbiri tau'yu geçmezse en kararlı K. Döner {model: K}."""
    out = {}
    for kind, g in df.groupby("model"):
        ok = g[g["mix_corr"] >= tau]
        if ok.empty:
            out[kind] = int(g.sort_values("mix_corr", ascending=False).iloc[0]["K"]); continue
        best = ok.sort_values("heldout_rmse").iloc[0]
        cand = ok[ok["heldout_rmse"] <= best["heldout_rmse"] + best["heldout_se"]]
        out[kind] = int(cand["K"].min())
    return out


def choose_model(df: pd.DataFrame, picks: dict) -> str:
    """Seçilen K'lerde en düşük tutulan-hücre hatası (eşitlikte AA: arketipler gerçek 'saf' oyunculardan kurulu)."""
    best, bk = None, None
    for kind, K in picks.items():
        r = df[(df.model == kind) & (df.K == K)].iloc[0]
        key = (r["heldout_rmse"] - (0.0005 if kind == "aa" else 0.0))
        if best is None or key < best:
            best, bk = key, kind
    return bk


# ── Sabit arketip uzayı (çok sezon): bir kez öğren, sonra yerleştir ───────────

@dataclass
class ArchetypeSpace:
    kind: str
    K: int
    group: str = "full"
    seed: int = 0
    model: object = None
    features: list = field(default_factory=list)

    def fit(self, frames: dict[str, pd.DataFrame]):
        """frames: {sezon: ham sezon tablosu}. Her sezon KENDİ havuzuna göre persantil → havuzlanmış eğitim."""
        Xs = []
        for s, d in frames.items():
            P, pm, _ = season_matrix(d, self.group)
            Xs.append(P[pm].to_numpy(float))
        X = np.vstack(Xs)
        self.features = feature_names(self.group)
        self.model = MODELS[self.kind](self.K, seed=self.seed).fit(X)
        return self

    def place(self, d: pd.DataFrame, min_place: int = MIN_PLACE_MIN):
        """Dondurulmuş arketiplere yerleştirme. Döner (W[n×K] DataFrame, P persantil, yerleştirilen maske). Havuz dışı → NaN."""
        d = d.reset_index(drop=True)
        P, pm, place_mask = season_matrix(d, self.group, min_place=min_place)
        W = np.full((len(d), self.K), np.nan)
        W[place_mask] = self.model.weights(P.to_numpy(float)[place_mask])
        return pd.DataFrame(W, columns=[f"A{k+1}" for k in range(self.K)]), P, place_mask


# ── Arketip tanımı: ayırt edici metrikler, saf oyuncular, en yakın noun ──────

def describe(W: np.ndarray, P: pd.DataFrame, names: list[str], top=6, low=3, n_pure=10) -> list[dict]:
    """Arketip başına: ağırlıklı profil, ayırt edici yüksek/düşük metrikler (diğer arketiplere göre z), en saf oyuncular."""
    X = P.to_numpy(float)
    K = W.shape[1]
    prof = (W.T @ X) / (W.sum(0)[:, None] + 1e-12)                       # K×F ağırlıklı ortalama persantil
    mu, sd = prof.mean(0), prof.std(0) + 1e-9
    out = []
    for k in range(K):
        z = (prof[k] - mu) / sd
        hi = np.argsort(-z)[:top]; lo = np.argsort(z)[:low]
        order = np.argsort(-W[:, k])[:n_pure]
        out.append({"k": k + 1, "share": float(W[:, k].mean()),
                    "high": [(P.columns[i], round(float(prof[k][i]), 2), round(float(z[i]), 2)) for i in hi],
                    "low": [(P.columns[i], round(float(prof[k][i]), 2), round(float(z[i]), 2)) for i in lo],
                    "pure": [(names[i], round(float(W[i, k]), 2)) for i in order]})
    return out


def nearest_nouns(W: np.ndarray, score_df: pd.DataFrame, nouns: list[str], min_corr: float = 0.35) -> dict:
    """Her arketip ↔ mevcut noun: karışım sütunu ile score_<noun> korelasyonu. Macar atamasıyla bire-bir isim; eşik altı → 'yeni'."""
    S = np.array([[np.corrcoef(W[:, k], score_df[f"score_{n}"].to_numpy(float))[0, 1] if W[:, k].std() > 1e-9 else 0.0
                   for n in nouns] for k in range(W.shape[1])])
    S = np.nan_to_num(S)
    K, N = S.shape
    r, c = linear_sum_assignment(-S)
    assign = {int(k): (nouns[j] if S[k, j] >= min_corr else "yeni") for k, j in zip(r, c)}
    res = {}
    for k in range(K):
        top2 = np.argsort(-S[k])[:2]
        res[k + 1] = {"assigned": assign.get(k, "yeni"), "nearest": [(nouns[j], round(float(S[k, j]), 2)) for j in top2]}
    return res


# ── SIFAT + İSİM tamlaması ───────────────────────────────────────────────────

# sıfat = (özellik, işaret) bileşenleri + opsiyonel ham sütunlar (eksik olabilir; mevcutların ortalaması)
# 3. tur (Gökdeniz düzeltmesi): sıfatlar CANLI özelliklerdir (config/signatures.py MODIFIER_TAGS); puan = canlı motorun
# score_<modifier> değeri (build_score_table çıktısı, pozisyon maskesi ve 'min' modu dahil) — burada TANIM KOPYALANMAZ.
# Bu puanlar tarz modeline GİRMEZ (STYLE'da yok; testle kilitli).
import sys as _sys                                                                     # noqa: E402
from pathlib import Path as _Path                                                      # noqa: E402
_cfg = str(_Path(__file__).resolve().parent.parent / "config")
if _cfg not in _sys.path:
    _sys.path.insert(0, _cfg)
from signatures import COMPONENT_SIGNATURES as _CS, MODIFIER_TAGS as LIVE_MODIFIERS   # noqa: E402
LIVE_ACTIVE_THR = {m: float(_CS[m]["percentile_threshold"]) for m in LIVE_MODIFIERS}

# Canlıda OLMAYAN öneri sıfatları (ayrı bölümde raporlanır, ana tabloya girmez): bizim tarz özelliklerinden.
PROPOSED_ADJ = {
    "Screener":        {"feat": ["screen_pm"], "opt": []},
    "Point-of-Attack": {"feat": ["stl_pm", "defl_pm", "charges_pm"], "opt": []},
    "Rim Protecting":  {"feat": ["blk_pm", "contest_rim", "contest_pm"], "opt": []},
    "Hustle":          {"feat": ["loose_def_pm", "boxout_pm"], "opt": []},
}
ADJ_MIN_Z = 1.0              # grup içi sapma eşiği (z)
ADJ_MAX_GROUP_MEAN = 0.70    # grubun ortalama persantili bundan yüksekse bu özellik grubun TANIMIDIR → sıfat olamaz
HYBRID_MIN = 0.30            # 2. arketip ağırlığı
ADJ_MIN_PCT = 0.75           # ESKİ global taban (2. tur); varsayılan artık sıfat başına canlı eşik — yalnız karşılaştırma için
ADJ_MIN_FREQ = 0.60          # bootstrap/sezon kararlılığı: bu sıklığın altında sıfat verilmez


def proposal_composites(raw_full: pd.DataFrame, d: pd.DataFrame, ref_mask: np.ndarray) -> pd.DataFrame:
    """ÖNERİ sıfatları (PROPOSED_ADJ; canlıda yok) için bileşik persantiller (oyuncu × sıfat)."""
    feats = raw_full.copy()
    sh = np.vstack([feats["p3_share"].fillna(0.33), feats["mid_pts"].fillna(0.2), feats["paint_pts"].fillna(0.4)]).T
    sh = sh / (sh.sum(1, keepdims=True) + 1e-9)
    feats["_balance"] = -(sh * np.log(sh + 1e-9)).sum(1)
    cols = {}
    for adj, spec in PROPOSED_ADJ.items():
        parts = []
        for f in spec["feat"]:
            parts.append(to_percentile(feats[[f]], feats[ref_mask][[f]])[f].to_numpy(float))
        for oc in spec["opt"]:
            if oc in d.columns:
                x = pd.to_numeric(d[oc], errors="coerce").to_numpy(float)
                ref = pd.Series(x[ref_mask]).dropna().to_numpy(float)
                if len(ref) >= 30:
                    r = np.sort(ref)
                    p = (np.searchsorted(r, x, "left") + np.searchsorted(r, x, "right")) / 2 / len(r)
                    parts.append(np.where(np.isnan(x), np.nan, p))
        if parts:
            with np.errstate(all="ignore"):
                cols[adj] = np.nanmean(np.vstack(parts), axis=0) if len(parts) > 1 else parts[0]
        else:
            cols[adj] = np.full(len(d), np.nan)
    return pd.DataFrame(cols, index=d.index)


def live_modifier_scores(d: pd.DataFrame, live: pd.DataFrame) -> pd.DataFrame:
    """Canlı motorun score_<modifier> değerleri (tek kaynak), d satırlarına PLAYER_ID ile hizalı.
    Gravity: canlı skor veri yoksa nötr 0.50 doldurur → burada NaN (VERİ YOK) yapılır."""
    lv = live.drop_duplicates("PLAYER_ID").set_index("PLAYER_ID")
    out = lv.reindex(d["PLAYER_ID"].astype(int).to_numpy())[[f"score_{m}" for m in LIVE_MODIFIERS]]
    out.columns = list(LIVE_MODIFIERS)
    out.index = d.index
    if "AVGGRAVITYSCORE" in d.columns:
        out.loc[d["AVGGRAVITYSCORE"].isna(), "Gravity"] = np.nan
    return out


def make_labels(W: np.ndarray, comp: pd.DataFrame, noun_of: dict[int, str], max_adj: int = 2, min_pct: float | None = None, active_thr: dict | None | str = "live",
                rank: str = "z", freq: dict | None = None, prior: list | None = None, hybrid_margin: float | None = None) -> list[dict]:
    """Oyuncu başına tamlama: İSİM = baskın arketip, SIFAT = grup-içi belirgin sapma (lig geneline göre DEĞİL),
    grubun tanımı olan özellik sıfat olamaz, 2. arketip > %30 → melez, en fazla `max_adj` sıfat.
    ADAY kümesi (tanım + canlı eşikler + z≥ADJ_MIN_Z) her `rank` seçiminde AYNI; yalnız hangi `max_adj` adayın hangi sırayla yazıldığı değişir:
    rank="z" (varsayılan, bugünkü kural) | "pct" (oyuncunun kendi yüzdeliği) | "rarity" (z × (1−yaygınlık), freq={sıfat: aday payı}) |
    "hyst" (z + 0.5 · geçen sezon aday/etiketiydiyse; prior=[oyuncu başına küme]) |
    "combo" (kendi yüzdeliği + 0.05 · geçen sezon etiketiydiyse; All-Around yalnız başka aday yoksa).
    hybrid_margin: verilirse ilk iki grup payı farkı bundan KÜÇÜKSE (belirsiz) 2. pay HYBRID_MIN'in altında olsa da iki adlı melez yazılır."""
    n, K = W.shape
    dom = np.argmax(W, axis=1)
    C = comp.to_numpy(float)
    # grup-içi ağırlıklı ortalama/sapma: her arketip için, ağırlık = karışım sütunu (yalnız baskın olanlar değil; yumuşak)
    gm = np.zeros((K, C.shape[1])); gs = np.zeros((K, C.shape[1]))
    for k in range(K):
        w = np.where(np.isnan(W[:, k]), 0, W[:, k])
        for j in range(C.shape[1]):
            ok = ~np.isnan(C[:, j])
            ww = w * ok
            if ww.sum() < 3:
                gm[k, j], gs[k, j] = np.nan, np.nan
                continue
            m = (ww * np.nan_to_num(C[:, j])).sum() / ww.sum()
            v = (ww * (np.nan_to_num(C[:, j]) - m) ** 2).sum() / ww.sum()
            gm[k, j], gs[k, j] = m, np.sqrt(v) + 1e-6
    labels = []
    adjs = list(comp.columns)
    # VARSAYILAN (3. tur kararı): global taban YOK; her sıfat KENDİ canlı percentile_threshold'unu geçmeli → sıfat ⊆ kartta görünen özellikler.
    # min_pct verilirse (eski kural / duyarlılık) global taban uygulanır; active_thr=None → canlı eşik şartı kapalı.
    floor = 0.0 if min_pct is None else min_pct
    if isinstance(active_thr, str):
        active_thr = LIVE_ACTIVE_THR if active_thr == "live" else None
    for i in range(n):
        if np.isnan(W[i]).any():
            labels.append({"label": None, "noun": None, "adjectives": [], "detail": [], "missing": [], "second_w": None, "second": None})
            continue
        k = int(dom[i])
        cand = []
        for j, a in enumerate(adjs):
            x = C[i, j]
            if np.isnan(x) or np.isnan(gm[k, j]) or gm[k, j] > ADJ_MAX_GROUP_MEAN or x < floor:
                continue
            if active_thr is not None and x < active_thr.get(a, 0.0):      # canlıda 'aktif' değilse kartta görünmez
                continue
            z = (x - gm[k, j]) / gs[k, j]
            if z >= ADJ_MIN_Z:
                if rank == "pct":
                    key = float(x)
                elif rank == "rarity":
                    key = z * (1.0 - float((freq or {}).get(a, 0.0)))
                elif rank == "hyst":
                    key = z + (0.5 if prior is not None and a in prior[i] else 0.0)
                elif rank == "combo":
                    key = float(x) + (0.05 if prior is not None and a in prior[i] else 0.0)
                else:
                    key = z
                cand.append((key, a, float(x), z))
        if rank == "combo":
            others = [c for c in cand if c[1] != "All-Around"]
            if others:
                cand = others                                  # All-Around yalnız başka aday yoksa
        cand.sort(reverse=True)
        adj = [a for _, a, _, _ in cand[:max_adj]]
        missing = [a for j, a in enumerate(adjs) if np.isnan(C[i, j])]            # veri yok (≠ "belirgin sapma yok")
        detail = [{"adj": a, "z": round(float(z), 2), "pct": round(x, 2)} for _, a, x, z in cand[:max_adj]]
        order = np.argsort(-W[i])
        second = int(order[1]) if K > 1 and (W[i, order[1]] >= HYBRID_MIN or (hybrid_margin is not None and W[i, order[0]] - W[i, order[1]] < hybrid_margin)) else None
        noun = noun_of.get(k + 1, f"A{k+1}")
        base = noun if second is None else f"{noun}/{noun_of.get(second + 1, f'A{second+1}')}"
        labels.append({"label": " ".join(adj + [base]), "noun": noun, "adjectives": adj, "detail": detail, "missing": missing,
                       "second_w": None if second is None else round(float(W[i, second]), 2),
                       "second": None if second is None else noun_of.get(second + 1, f"A{second+1}")})
    return labels
