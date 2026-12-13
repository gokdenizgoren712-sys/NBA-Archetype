# -*- coding: utf-8 -*-
"""stats.nba.com'dan tek sezon / tek maç çekme + ŞEMA DOĞRULAMA.

Kural: beklenen sütun düşerse hata (SchemaError) — sessiz boş dosya yok. Boş yanıt
(sütunlar tamam, satır yok) geçerlidir: o sezonda playoff yoktur, eski maçın olayı
yoktur. Ağ ve hız sınırı yönetimi burada DEĞİL, backfill.py'de (geri çekilme, soğuma).

Tüm çağrılar `client` üzerinden gider; testler sahte istemci verir, canlıya bağlı
test yoktur. Gerçek istemci (NbaClient) nba_api'yi tembel içe aktarır.

NOT: stats.nba.com bulut geliştirme ortamından zaman aşımı veriyor (2026-12-11
ölçüldü); gerçek çekim Railway'de (api/pbp_sync.py) ya da yerel makinede koşar.
"""
from __future__ import annotations

import pandas as pd

SEASON_TYPES = ("Regular Season", "Playoffs")

# Bu sütunlar yoksa şema değişmiştir → hata. Diğer sütunlar (FGM, REB…) varsa saklanır;
# eski sezonlarda eksik olabileceği için zorunlu değil (mutabakat eksik sütunu atlar).
REQUIRED_GAMELOG = {
    "player": {"SEASON_ID", "PLAYER_ID", "PLAYER_NAME", "TEAM_ID", "TEAM_ABBREVIATION",
               "GAME_ID", "GAME_DATE", "MATCHUP", "MIN", "PTS"},
    "team": {"SEASON_ID", "TEAM_ID", "TEAM_ABBREVIATION", "TEAM_NAME",
             "GAME_ID", "GAME_DATE", "MATCHUP", "MIN", "PTS"},
}
REQUIRED_PBP = {"gameId", "actionNumber", "clock", "period", "teamId", "personId", "actionType",
                "subType", "isFieldGoal", "scoreHome", "scoreAway", "pointsTotal", "description"}
KEEP_PBP = ["gameId", "actionNumber", "clock", "period", "teamId", "teamTricode", "personId",
            "playerName", "playerNameI", "xLegacy", "yLegacy", "shotDistance", "shotResult",
            "isFieldGoal", "scoreHome", "scoreAway", "pointsTotal", "location", "description",
            "actionType", "subType", "actionId", "shotValue"]
REQUIRED_ROTATION = {"GAME_ID", "TEAM_ID", "PERSON_ID", "IN_TIME_REAL", "OUT_TIME_REAL"}


class SchemaError(RuntimeError):
    """Endpoint beklenen sütunları döndürmedi (şema değişti). Yeniden denenmez."""


def _check(df: pd.DataFrame, required: set[str], what: str) -> None:
    if df is None:
        raise SchemaError(f"{what}: no data frame returned")
    missing = sorted(required - set(df.columns))
    # Sütunsuz tamamen boş çerçeve = endpoint o istek için hiçbir şey vermedi (geçerli boş)
    if missing and not (df.empty and len(df.columns) == 0):
        raise SchemaError(f"{what}: endpoint dropped columns {missing}")


class NbaClient:
    """nba_api üzerinden gerçek istekler. Her yöntem tek HTTP isteği."""

    def __init__(self, timeout: int = 60):
        self.timeout = timeout

    def gamelog(self, season: str, season_type: str, kind: str) -> pd.DataFrame:
        from nba_api.stats.endpoints import leaguegamelog
        return leaguegamelog.LeagueGameLog(
            season=season, season_type_all_star=season_type,
            player_or_team_abbreviation="P" if kind == "player" else "T",
            timeout=self.timeout).get_data_frames()[0]

    def playbyplay(self, game_id: str) -> pd.DataFrame:
        from nba_api.stats.endpoints import playbyplayv3
        return playbyplayv3.PlayByPlayV3(game_id=game_id, timeout=self.timeout).play_by_play.get_data_frame()

    def rotation(self, game_id: str) -> tuple[pd.DataFrame, pd.DataFrame]:
        from nba_api.stats.endpoints import gamerotation
        ep = gamerotation.GameRotation(game_id=game_id, timeout=self.timeout)
        return ep.away_team.get_data_frame(), ep.home_team.get_data_frame()


# ── Tablo A + B: maç kaydı (sezon × tür başına 1 istek) ──────────────────────

def fetch_gamelog(client, season: str, season_type: str, kind: str) -> pd.DataFrame:
    """kind: "player" (tablo A) | "team" (tablo B). SEASON ve SEASON_TYPE sütunları eklenir."""
    raw = client.gamelog(season, season_type, kind)
    _check(raw, REQUIRED_GAMELOG[kind], f"gamelog[{kind}] {season} {season_type}")
    if raw.empty:                       # o sezonda bu tür yok (playoff yapılmadı / henüz başlamadı)
        return pd.DataFrame()
    df = raw.copy()
    df["GAME_ID"] = df["GAME_ID"].astype(str).str.zfill(10)
    df["GAME_DATE"] = pd.to_datetime(df["GAME_DATE"]).dt.date.astype(str)
    df["SEASON"] = season
    df["SEASON_TYPE"] = season_type
    return df.reset_index(drop=True)


# ── Tablo C: oyun olayları ───────────────────────────────────────────────────

def fetch_pbp(client, game_id: str) -> pd.DataFrame:
    """Tek maçın olayları. Olay yoksa boş çerçeve (durum 'empty')."""
    raw = client.playbyplay(game_id)
    _check(raw, REQUIRED_PBP, f"playbyplayv3 {game_id}")
    if raw.empty:
        return raw
    df = raw[[c for c in KEEP_PBP if c in raw.columns]].copy()
    # Süzmeden önceki gerçek şema (mismatch teşhisi: endpoint ne döndürüyor?). attrs diske yazılmaz.
    df.attrs["raw_columns"] = [str(c) for c in raw.columns]
    df.attrs["raw_dtypes"] = {str(c): str(t) for c, t in raw.dtypes.items()}
    df["gameId"] = df["gameId"].astype(str).str.zfill(10)
    for c in ("actionNumber", "period", "teamId", "personId", "isFieldGoal"):
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0).astype("int64")
    if "shotValue" in df.columns:                       # 2/3 (2026-12-12 eklendi: pointsTotal şüpheli çıkarsa yedek türetme)
        df["shotValue"] = pd.to_numeric(df["shotValue"], errors="coerce").fillna(0).astype("int64")
    for c in ("scoreHome", "scoreAway", "pointsTotal"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df.reset_index(drop=True)


# ── Tablo D: rotasyon ────────────────────────────────────────────────────────

def fetch_rotation(client, game_id: str) -> pd.DataFrame:
    """İki takımın giriş/çıkış satırları tek tabloda (SIDE: away|home).
    IN/OUT_TIME_REAL = maç başından beri onda-bir saniye."""
    away, home = client.rotation(game_id)
    _check(away, REQUIRED_ROTATION, f"gamerotation[away] {game_id}")
    _check(home, REQUIRED_ROTATION, f"gamerotation[home] {game_id}")
    frames = []
    for side, f in (("away", away), ("home", home)):
        if f is None or f.empty:
            continue
        g = f.copy()
        g["SIDE"] = side
        frames.append(g)
    if not frames:
        return pd.DataFrame(columns=sorted(REQUIRED_ROTATION) + ["SIDE"])
    df = pd.concat(frames, ignore_index=True)
    df["GAME_ID"] = df["GAME_ID"].astype(str).str.zfill(10)
    for c in ("TEAM_ID", "PERSON_ID"):
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0).astype("int64")
    for c in ("IN_TIME_REAL", "OUT_TIME_REAL"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df
