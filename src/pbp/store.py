# -*- coding: utf-8 -*-
"""PBP katmanının diskteki hali: dosya yolları, ilerleme tablosu, parça dosyaları.

Düzen (hepsi `pbp_dir()` altında, yani Railway'de volume'da):
  {sezon}__gamelog_player.parquet   tablo A  (oyuncu × maç, normal sezon + playoff)
  {sezon}__gamelog_team.parquet     tablo B  (takım × maç)
  {sezon}__pbp.parquet              tablo C  (oyun olayları)
  {sezon}__rotation.parquet         tablo D  (kim ne zaman sahada)
  _parts/…                          bitmemiş sezonun parça dosyaları (tamamlanınca birleşir)
  _backfill.sqlite                  ilerleme: pbp_backfill (maç × tablo) + pbp_seasons
  _progress.json                    sync-health'in okuduğu özet (SQL gerektirmez)
  _paused                           varsa işçi durur (admin /pause)

Neden parça dosyası: parquet'e satır eklenmez; her maçta sezon dosyasını baştan
yazmak O(n²) olurdu. Maçlar ~100'lük gruplar halinde parça olarak yazılır, sezon
bitince (ya da tur sonunda) tek dosyada birleşir. Parça yazıldıktan SONRA ilerleme
tablosu güncellenir: arada çökerse maçlar yeniden çekilir, birleştirme aynı maçın
eski satırlarını atar (maç başına en son kaynak kazanır).
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]

GAMELOG_FIRST_SEASON = "1946-47"
PBP_FIRST_SEASON = "1996-97"          # playbyplayv3 + gamerotation güvenilir başlangıç

TABLES = ("gamelog_player", "gamelog_team", "pbp", "rotation")
# Parça/birleştirme anahtarı: bir maç tek kaynaktan gelir
GAME_COL = {"pbp": "gameId", "rotation": "GAME_ID",
            "gamelog_player": "GAME_ID", "gamelog_team": "GAME_ID"}

# Bir maç × tablo bu durumlardan birindeyse tekrar çekilmez
TERMINAL = ("done", "empty", "mismatch")


def pbp_dir() -> Path:
    """PBP_DIR (açık) → yoksa repo/data/pbp. Sunucuda api/pbp_sync.py dizini
    season_data.SEASON_DIR/"pbp" olarak AÇIKÇA verir."""
    env = os.environ.get("PBP_DIR")
    return Path(env) if env else ROOT / "data" / "pbp"


# ── Sezon aritmetiği ────────────────────────────────────────────────────────

_SEASON_RE = re.compile(r"^(\d{4})-(\d{2})$")


def season_start(season: str) -> int:
    m = _SEASON_RE.match(season)
    if not m:
        raise ValueError(f"bad season {season!r} (expected like 2026-27)")
    return int(m.group(1))


def season_label(start: int) -> str:
    return f"{start}-{str(start + 1)[-2:]}"


def seasons_desc(newest: str, oldest: str) -> list[str]:
    """newest → oldest (dahil). Güncel sezondan geriye gitmek planın kuralı."""
    hi, lo = season_start(newest), season_start(oldest)
    return [season_label(y) for y in range(hi, lo - 1, -1)] if hi >= lo else []


def latest_season(now: datetime | None = None) -> str:
    """Takvime göre en yeni sezon. Temmuz-Eylül'de biten sezon (yeni sezon Ekim'de)."""
    now = now or datetime.now(timezone.utc)
    start = now.year if now.month >= 10 else now.year - 1
    return season_label(start)


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _atomic_write_parquet(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    df.to_parquet(tmp, index=False, compression="zstd")
    os.replace(tmp, path)


def _compact(df: pd.DataFrame, table: str) -> pd.DataFrame:
    """Disk için: düşük çeşitlilikli metin sütunları kategori."""
    if table != "pbp":
        return df
    out = df.copy()
    for c in ("actionType", "subType", "teamTricode", "shotResult", "location", "playerNameI"):
        if c in out.columns:
            out[c] = out[c].astype("category")
    return out


class Store:
    def __init__(self, root: Path | str | None = None):
        self.root = Path(root) if root else pbp_dir()
        self.root.mkdir(parents=True, exist_ok=True)
        self.db_path = self.root / "_backfill.sqlite"
        with self._conn() as c:
            c.executescript("""
                CREATE TABLE IF NOT EXISTS pbp_backfill (
                    game_id    TEXT NOT NULL,      -- maç kimliği; gamelog için "S:{sezon}:{tür}"
                    tbl        TEXT NOT NULL,
                    season     TEXT NOT NULL,
                    status     TEXT NOT NULL,      -- done|empty|mismatch|error|failed|schema_error
                    attempts   INTEGER NOT NULL DEFAULT 0,
                    error      TEXT NOT NULL DEFAULT '',
                    note       TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (game_id, tbl)
                );
                CREATE INDEX IF NOT EXISTS idx_pbp_backfill_season ON pbp_backfill(season, tbl, status);
                CREATE TABLE IF NOT EXISTS pbp_seasons (
                    season     TEXT PRIMARY KEY,
                    games      INTEGER NOT NULL,
                    updated_at TEXT NOT NULL
                );
            """)

    # ── SQLite ──────────────────────────────────────────────────────────────

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA busy_timeout = 30000")
        return conn

    def status_map(self, season: str, table: str) -> dict[str, sqlite3.Row]:
        with self._conn() as c:
            rows = c.execute("SELECT game_id,status,attempts FROM pbp_backfill WHERE season=? AND tbl=?",
                             (season, table)).fetchall()
        return {r["game_id"]: r for r in rows}

    def mark_many(self, season: str, table: str, items: list[dict]) -> None:
        """items: {game_id, status, error?, note?, attempt?}. attempt=True deneme sayısını artırır."""
        if not items:
            return
        now = _now_iso()
        with self._conn() as c:
            for it in items:
                c.execute(
                    """INSERT INTO pbp_backfill(game_id,tbl,season,status,attempts,error,note,updated_at)
                       VALUES(?,?,?,?,?,?,?,?)
                       ON CONFLICT(game_id,tbl) DO UPDATE SET
                         status=excluded.status,
                         attempts=pbp_backfill.attempts + ?,
                         error=excluded.error, note=excluded.note, updated_at=excluded.updated_at""",
                    (str(it["game_id"]), table, season, it["status"], 1 if it.get("attempt") else 0,
                     (it.get("error") or "")[:500], (it.get("note") or "")[:300], now,
                     1 if it.get("attempt") else 0))

    def set_season_games(self, season: str, games: int) -> None:
        with self._conn() as c:
            c.execute("""INSERT INTO pbp_seasons(season,games,updated_at) VALUES(?,?,?)
                         ON CONFLICT(season) DO UPDATE SET games=excluded.games, updated_at=excluded.updated_at""",
                      (season, int(games), _now_iso()))

    def season_games(self) -> dict[str, int]:
        with self._conn() as c:
            return {r["season"]: r["games"] for r in c.execute("SELECT season,games FROM pbp_seasons")}

    def counts(self) -> dict:
        """{tbl: {status: n}} — sync-health ve limit için."""
        out: dict[str, dict[str, int]] = {}
        with self._conn() as c:
            for r in c.execute("SELECT tbl,status,COUNT(*) n FROM pbp_backfill GROUP BY tbl,status"):
                out.setdefault(r["tbl"], {})[r["status"]] = r["n"]
        return out

    def season_counts(self) -> dict:
        """{season: {tbl: terminal_count}} (yalnız pbp/rotation)."""
        out: dict[str, dict[str, int]] = {}
        marks = ",".join("?" * len(TERMINAL))
        with self._conn() as c:
            for r in c.execute(f"""SELECT season,tbl,COUNT(*) n FROM pbp_backfill
                                   WHERE tbl IN ('pbp','rotation') AND status IN ({marks})
                                   GROUP BY season,tbl""", TERMINAL):
                out.setdefault(r["season"], {})[r["tbl"]] = r["n"]
        return out

    def fetched_games(self) -> int:
        """Veri çekilmiş (terminal) maç sayısı: pbp ya da rotation'dan en az biri tamam.
        Worker'ın PBP_BACKFILL_LIMIT'i bunu sayar → yeniden başlatma limiti sıfırlamaz."""
        marks = ",".join("?" * len(TERMINAL))
        with self._conn() as c:
            return c.execute(f"""SELECT COUNT(DISTINCT game_id) FROM pbp_backfill
                                 WHERE tbl IN ('pbp','rotation') AND status IN ({marks})""", TERMINAL).fetchone()[0]

    def last_error(self) -> dict | None:
        with self._conn() as c:
            r = c.execute("""SELECT game_id,tbl,season,status,error,updated_at FROM pbp_backfill
                             WHERE error != '' ORDER BY updated_at DESC LIMIT 1""").fetchone()
        return dict(r) if r else None

    # ── Parquet ─────────────────────────────────────────────────────────────

    def final_path(self, season: str, table: str) -> Path:
        return self.root / f"{season}__{table}.parquet"

    def _parts(self, season: str, table: str) -> list[Path]:
        d = self.root / "_parts"
        return sorted(d.glob(f"{season}__{table}__*.parquet")) if d.exists() else []

    def write_table(self, season: str, table: str, df: pd.DataFrame) -> Path:
        """Tek parça tabloyu (gamelog) sezon dosyasına yazar."""
        p = self.final_path(season, table)
        _atomic_write_parquet(_compact(df, table), p)
        return p

    def write_part(self, season: str, table: str, df: pd.DataFrame) -> Path:
        p = self.root / "_parts" / f"{season}__{table}__{time.time_ns()}.parquet"
        _atomic_write_parquet(_compact(df, table), p)
        return p

    def has_parts(self, season: str, table: str) -> bool:
        return bool(self._parts(season, table))

    def read_table(self, season: str, table: str) -> pd.DataFrame:
        """Sezon dosyası + (varsa) bekleyen parçalar; maç başına en son kaynak kazanır."""
        srcs = ([self.final_path(season, table)] if self.final_path(season, table).exists() else []) \
            + self._parts(season, table)
        if not srcs:
            return pd.DataFrame()
        if len(srcs) == 1:
            return pd.read_parquet(srcs[0])
        frames = []
        for i, p in enumerate(srcs):
            f = pd.read_parquet(p)
            f["_src"] = i
            frames.append(f)
        df = pd.concat(frames, ignore_index=True)
        g = GAME_COL[table]
        latest = df.groupby(g)["_src"].transform("max")
        return df[df["_src"] == latest].drop(columns="_src").reset_index(drop=True)

    def consolidate(self, season: str, table: str) -> bool:
        """Parçaları sezon dosyasında birleştirir. Parça yoksa False."""
        parts = self._parts(season, table)
        if not parts:
            return False
        df = self.read_table(season, table)
        _atomic_write_parquet(_compact(df, table), self.final_path(season, table))
        for p in parts:
            p.unlink(missing_ok=True)
        return True

    # ── İlerleme özeti + duraklatma ─────────────────────────────────────────

    @property
    def progress_path(self) -> Path:
        return self.root / "_progress.json"

    def write_progress(self, data: dict) -> None:
        tmp = self.progress_path.with_name("._progress.json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.progress_path)

    def read_progress(self) -> dict:
        try:
            return json.loads(self.progress_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    @property
    def paused_path(self) -> Path:
        return self.root / "_paused"

    def set_paused(self, paused: bool) -> None:
        if paused:
            self.paused_path.write_text(_now_iso(), encoding="utf-8")
        else:
            self.paused_path.unlink(missing_ok=True)

    def is_paused(self) -> bool:
        return self.paused_path.exists()


def dir_size(path: Path) -> int:
    total = 0
    if not path.exists():
        return 0
    for p in path.rglob("*"):
        try:
            if p.is_file():
                total += p.stat().st_size
        except OSError:
            pass
    return total
