# -*- coding: utf-8 -*-
"""ADP kıyası: sezon öncesi draft maliyeti (Yahoo ADP) ↔ sezon başından bugüne gerçekleşen değer.

Sorulan soru: "Draftta ne ödendi, karşılığında ne alındı?" Üç sıra yan yana:
  ADP       : Yahoo sezon öncesi ortalama draft sırası (config/reference/yahoo_adp_{season}.tsv).
  STD_RANK  : sezon başından bugüne (season-to-date) gerçekleşen değer sırası — oynanan maç logları, aynı değerleme
              motoruyla (valuation.value_players) formatın kendi ölçüsüyle. Projeksiyon YOK, yalnız olan.
  ROS_RANK  : güncellenmiş projeksiyonun sırası (sezon öncesi ön bilgi + oynanan maçlar, inseason.py) — "bundan sonra".

Gerçekleşen tablo projeksiyon şeklinde kurulur (maç başı ortalama + maçtan maça sapma), böylece kategori/puan/High Score
değerlemesi hiç değişmeden çalışır. `basis="total"` oynanan maçı sayar: PROJ_GP = oynama oranı × 82 (sakatlık cezası),
`per_game` saymaz (yalnız üretim). Az maçlı oyuncu per_game'de gürültü üretir → min_gp kapısı.

Karar (verdict) göreli: log2((ADP+K)/(sıra+K)). K yumuşatma, tepe sıralarda 3 basamaklık farkın 30 basamak gibi
görünmesini önler (ADP 6 → 14 "yolunda", ADP 50 → 80 ve 100 → 150 "hayal kırıklığı"). Eşikler sezgisel, backtest edilmedi.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.fantasy import reference as ref
from src.fantasy.projections import _fill_missing_sd
from src.fantasy.valuation import value_players

TEAM_GAMES = 82
SMOOTH_K = 15.0           # log-oran yumuşatması (sıra birimi); 10 iken ADP 6 → 14 bile "bust" sayılıyordu
VERDICT_EDGE = 0.5        # |log2 oran| ≥ 0.5 → belirgin (≈ %41 sıra farkı, K ile)
SIGNAL_EDGE = 0.5         # STD ↔ ROS ayrışması aynı ölçekte
MIN_GP_SHARE = 0.25       # per_game sırası için: takım maçının en az %25'i
MIN_GP_FLOOR = 5
UNDRAFTED_TOP = 150       # ADP'siz / derin ADP'li ama ilk 150'de → "waiver gem"
SD_MIN_GAMES = 10

MEAN_COLS = ["PTS", "REB", "OREB", "DREB", "AST", "STL", "BLK", "TOV", "FG3M", "FG3A",
             "FGA", "FGM", "FTA", "FTM", "PF", "DD2", "TD3"]
SD_COLS = ["PTS", "REB", "AST", "STL", "BLK", "TOV", "FG3M", "FG_IMP", "FT_IMP"]


def log_edge(adp, rank, k: float = SMOOTH_K):
    """+ → oyuncu draft maliyetinin üstünde (sıra ADP'den iyi)."""
    return np.log2((np.asarray(adp, float) + k) / (np.asarray(rank, float) + k))


def team_games_played(cur: pd.DataFrame) -> pd.Series:
    return cur.groupby("TEAM_ABBREVIATION")["GAME_ID"].nunique()


def season_to_date(cur: pd.DataFrame, proj: pd.DataFrame) -> pd.DataFrame:
    """Maç loglarından projeksiyon şeklinde gerçekleşen tablo. `proj` yalnız kimlik/şekil için:
    isim, uygun pozisyonlar, arketip, maç puanı dağılımı (Q_*). Yalnız sahaya çıkanlar."""
    played = cur[cur["MIN"] > 0].sort_values("GAME_DATE").copy()
    if played.empty:
        return pd.DataFrame()
    fg_lg = played["FGM"].sum() / max(played["FGA"].sum(), 1)
    ft_lg = played["FTM"].sum() / max(played["FTA"].sum(), 1)
    played["FG_IMP"] = played["FGM"] - fg_lg * played["FGA"]
    played["FT_IMP"] = played["FTM"] - ft_lg * played["FTA"]
    for c in ("DD2", "TD3"):
        if c not in played.columns:
            played[c] = 0
    g = played.groupby("PLAYER_ID")
    out = g[MEAN_COLS + ["MIN"]].mean().astype(float)
    out["GP"] = g.size().astype(float)
    sd = g[SD_COLS].std(ddof=0).add_prefix("SD_")
    sd[out["GP"] < SD_MIN_GAMES] = np.nan            # az maçta sapma ölçülemez → lig varyasyon katsayısı
    out = out.join(sd)
    out["TEAM"] = g["TEAM_ABBREVIATION"].last()
    out["NAME_LOG"] = g["PLAYER_NAME"].last() if "PLAYER_NAME" in played.columns else ""
    out = out.reset_index()

    tg = team_games_played(played)
    out["TEAM_GP"] = out["TEAM"].map(tg).astype(float).fillna(out["GP"])
    out["TEAM_GP"] = np.maximum(out["TEAM_GP"], out["GP"])      # takas: yeni takımın maçı eskisinden az olabilir
    out["PROJ_MPG"] = out.pop("MIN")
    out["PROJ_GP"] = (out["GP"] / out["TEAM_GP"]).clip(0, 1) * TEAM_GAMES
    out["FG%"] = (out["FGM"] / out["FGA"].replace(0, np.nan)).fillna(fg_lg)
    out["FT%"] = (out["FTM"] / out["FTA"].replace(0, np.nan)).fillna(ft_lg)
    _fill_missing_sd(out)

    keep = [c for c in ("PLAYER_ID", "PLAYER_NAME", "ELIGIBLE", "ARCHETYPE", "Q_POINTS", "Q_HIGH_SCORE", "AGE")
            if c in proj.columns]
    meta = proj[keep].drop_duplicates("PLAYER_ID")
    out = out.merge(meta, on="PLAYER_ID", how="left")
    if "PLAYER_NAME" not in out.columns:
        out["PLAYER_NAME"] = out["NAME_LOG"]
    out["PLAYER_NAME"] = out["PLAYER_NAME"].fillna(out["NAME_LOG"])
    out = out.drop(columns=["NAME_LOG"])
    for qc in ("Q_POINTS", "Q_HIGH_SCORE"):          # projeksiyonda olmayan (sonradan imzalanan) oyuncu: medyan şekil
        if qc in out.columns:
            have = out[qc].map(lambda q: isinstance(q, (list, np.ndarray)) and len(q) > 0)
            if have.any():
                med = list(np.median(np.stack(out.loc[have, qc].map(np.asarray).to_list()), axis=0))
                out.loc[~have, qc] = pd.Series([med] * int((~have).sum()), index=out.index[~have], dtype=object)
    if "ELIGIBLE" in out.columns:
        out["ELIGIBLE"] = out["ELIGIBLE"].fillna("")      # projeksiyondaki gibi virgüllü metin ("PG,SG")
    return out


def _std_ranks(std: pd.DataFrame, fmt: dict, team_weeks: pd.DataFrame, basis: str, min_gp: int) -> pd.DataFrame:
    """Gerçekleşen tablodan sıra. per_game'de min_gp altı oyuncular havuza girmez (sırasız)."""
    pool = std if basis == "total" else std[std["GP"] >= min_gp]
    if pool.empty:
        return pd.DataFrame(columns=["PLAYER_ID", "VALUE", "RANK"])
    # LAST_GP boş: value_players'ın iliştirdiği "piyasa ADP"si burada kullanılmıyor, yalnız hata vermesin.
    pool = pool.drop(columns=[c for c in ("SEASON",) if c in pool.columns]).assign(LAST_GP=np.nan)
    v = value_players(pool, fmt, team_weeks, basis=basis)
    return v[["PLAYER_ID", "VALUE", "RANK"]]


def _adp_table(season: str) -> pd.DataFrame | None:
    d = ref.load_adp(season)
    if d is None:
        return None
    d = d[d["adp"].notna()].sort_values("adp").drop_duplicates("key")
    return d[["key", "name", "adp", "pct_drafted", "reliable", "tag"]]


def _verdict(adp, rank, gp, undrafted_cut: float) -> str:
    if pd.isna(adp) or adp > undrafted_cut:
        return "undrafted" if not pd.isna(rank) and rank <= UNDRAFTED_TOP else "none"
    if not gp:
        return "bust"                                # draft edildi, hiç oynamadı (sakat / kadro dışı)
    if pd.isna(rank):
        return "small_sample"                        # per_game kapısının altında
    e = float(log_edge(adp, rank))
    return "steal" if e >= VERDICT_EDGE else "bust" if e <= -VERDICT_EDGE else "on_track"


def _signal(verdict: str, std_rank, ros_rank) -> str | None:
    """Şimdiki üretim ile ileriye dönük projeksiyon ayrışıyorsa: aşırı iyi gidip modelin geri çekilmesini beklediği oyuncu
    "sell_high", kötü gidip modelin toparlanmasını beklediği "buy_low"."""
    if pd.isna(std_rank) or pd.isna(ros_rank):
        return None
    e = float(log_edge(ros_rank, std_rank))       # + → şimdiki sıra projeksiyondan iyi (aşırı performans)
    if verdict in ("steal", "undrafted", "on_track") and e >= SIGNAL_EDGE:
        return "sell_high"
    if verdict in ("bust", "on_track") and e <= -SIGNAL_EDGE:
        return "buy_low"
    return None


def _cause(verdict: str, r_total, r_pg, gp_share) -> str | None:
    """Hayal kırıklığının kaynağı: maç kaçırmak mı, üretim mi? (per_game sırası ADP'ye yakınsa sorun maç sayısı)."""
    if verdict != "bust":
        return None
    if gp_share is not None and gp_share < 0.75 and (pd.isna(r_pg) or r_pg < r_total * 0.7):
        return "availability"
    return "production"


def compare(cur: pd.DataFrame, proj_valued: pd.DataFrame, proj: pd.DataFrame, fmt: dict, team_weeks: pd.DataFrame,
            season: str, basis: str = "total", min_gp: int | None = None) -> dict:
    """Ana giriş. proj_valued: yayındaki (sezon içi güncellenmiş) projeksiyonun aynı formattaki değerlemesi (ROS sırası).
    Dönüş: {"rows": DataFrame, "team_games": medyan takım maçı, "min_gp": kullanılan kapı}."""
    std = season_to_date(cur, proj)
    if std.empty:
        return {"rows": pd.DataFrame(), "team_games": 0, "min_gp": 0}
    team_med = float(std["TEAM_GP"].median())
    gate = int(min_gp) if min_gp is not None else int(max(MIN_GP_FLOOR, round(MIN_GP_SHARE * team_med)))

    tot = _std_ranks(std, fmt, team_weeks, "total", gate).rename(columns={"VALUE": "STD_VALUE", "RANK": "STD_RANK_TOTAL"})
    pg = _std_ranks(std, fmt, team_weeks, "per_game", gate).rename(columns={"VALUE": "STD_VALUE_PG", "RANK": "STD_RANK_PG"})
    rows = std.merge(tot, on="PLAYER_ID", how="left").merge(pg, on="PLAYER_ID", how="left")
    rows["STD_RANK"] = rows["STD_RANK_TOTAL"] if basis == "total" else rows["STD_RANK_PG"]
    ros = proj_valued.set_index("PLAYER_ID")
    rows["ROS_RANK"] = rows["PLAYER_ID"].map(ros["RANK"])
    rows["ROS_VALUE"] = rows["PLAYER_ID"].map(ros["VALUE"])      # paket takasları değerleri toplar (trade_ideas)

    # ADP: isimle (projede ortak kimlik yok). Draft edilip hiç oynamayanlar da listede kalmalı (sakat yıldızlar).
    adp = _adp_table(season)
    rows["key"] = rows["PLAYER_NAME"].map(ref.norm_name)
    if adp is not None:
        rows = rows.merge(adp.drop(columns=["name"]), on="key", how="left")
        missing = adp[~adp["key"].isin(rows["key"])].copy()
        if len(missing):
            pmeta = proj.assign(key=proj["PLAYER_NAME"].map(ref.norm_name)).drop_duplicates("key").set_index("key")
            add = pd.DataFrame({
                "key": missing["key"].to_numpy(), "PLAYER_NAME": missing["name"].to_numpy(),
                "adp": missing["adp"].to_numpy(), "pct_drafted": missing["pct_drafted"].to_numpy(),
                "reliable": missing["reliable"].to_numpy(), "tag": missing["tag"].to_numpy(),
                "GP": 0.0,
            })
            for c in ("PLAYER_ID", "TEAM", "ELIGIBLE", "ARCHETYPE"):
                src = {"TEAM": "TEAM"}.get(c, c)
                if src in pmeta.columns:
                    add[c] = add["key"].map(pmeta[src])
            add["ROS_RANK"] = add["PLAYER_ID"].map(ros["RANK"]) if "PLAYER_ID" in add else np.nan
            add["ROS_VALUE"] = add["PLAYER_ID"].map(ros["VALUE"]) if "PLAYER_ID" in add else np.nan
            rows = pd.concat([rows, add], ignore_index=True)
    else:
        for c in ("adp", "pct_drafted", "reliable", "tag"):
            rows[c] = np.nan
    rows["TEAM_GP"] = rows["TEAM_GP"].fillna(team_med)
    if "TEAM" in rows.columns:
        tg = std.drop_duplicates("TEAM").set_index("TEAM")["TEAM_GP"]
        rows["TEAM_GP"] = rows["TEAM"].map(tg).fillna(rows["TEAM_GP"])
    rows.loc[rows["GP"] == 0, "STD_RANK"] = np.nan

    n_teams = int(fmt.get("teams", 12))
    rounds = len(fmt["roster"]["starters"]) + fmt["roster"].get("bench", 0)
    undrafted_cut = float(n_teams * rounds)          # standart draft derinliği (12 × 13 = 156)
    rows["GP_SHARE"] = (rows["GP"] / rows["TEAM_GP"].replace(0, np.nan)).clip(0, 1)
    rows["VERDICT"] = [_verdict(a, r, g, undrafted_cut) for a, r, g in zip(rows["adp"], rows["STD_RANK"], rows["GP"])]
    rows["EDGE"] = np.where(rows["adp"].notna() & rows["STD_RANK"].notna(), log_edge(rows["adp"], rows["STD_RANK"]), np.nan)
    rows["SIGNAL"] = [_signal(v, s, r) for v, s, r in zip(rows["VERDICT"], rows["STD_RANK"], rows["ROS_RANK"])]
    rows["CAUSE"] = [("availability" if v == "bust" else None) if pd.isna(t) else _cause(v, t, p, None if pd.isna(s) else float(s))
                     for v, t, p, s in zip(rows["VERDICT"], rows["STD_RANK_TOTAL"], rows["STD_RANK_PG"], rows["GP_SHARE"])]
    rows = rows[rows["VERDICT"] != "none"].reset_index(drop=True)
    return {"rows": rows, "team_games": team_med, "min_gp": gate, "undrafted_cut": undrafted_cut}
