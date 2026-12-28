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

import numpy as np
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
GAME_TABLES = ("pbp", "rotation")
MAX_DETAILS = 20                      # ayrıntı (validate.Check.detail) en çok bu kadar mismatch satırına yazılır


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


ZSTD_LEVEL = 9                        # 3→9: yazma biraz yavaşlar (parça başına <1 sn), dosya ~%3-4 küçülür

# Olay tablosunda diske YAZILMAYAN sütunlar: başka sütunlardan/tablolardan birebir türer.
#   teamTricode  ← teamId + gamelog_team.TEAM_ABBREVIATION
#   playerName / playerNameI ← personId + gamelog_player.PLAYER_NAME
# (description, x/yLegacy, shotDistance… türetilemez → KALIR; asist/blok/çalma yalnız description'da.)
PBP_DERIVED_COLUMNS = ("teamTricode", "playerName", "playerNameI")
_PBP_INT_TYPES = {"period": "int8", "isFieldGoal": "int8", "shotValue": "int8", "actionNumber": "int16",
                  "actionId": "int32", "teamId": "int32", "personId": "int32"}
_PBP_NULLABLE_INT16 = ("xLegacy", "yLegacy", "scoreHome", "scoreAway", "pointsTotal", "shotDistance")
_PBP_CATEGORY = ("gameId", "clock", "actionType", "subType", "shotResult", "location")


def _atomic_write_parquet(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    df.to_parquet(tmp, index=False, compression="zstd", compression_level=ZSTD_LEVEL)
    os.replace(tmp, path)


def _try_cast(s: pd.Series, dtype: str) -> pd.Series:
    """Sayısal küçültme; değer sığmazsa/kesirliyse DOKUNMADAN geri döner (veri kaybetmez).
    numpy astype taşmada hata VERMEZ, sessizce sarar → aralık açıkça denetlenir."""
    try:
        num = pd.to_numeric(s, errors="coerce")
        vals = num.dropna()
        if (vals % 1 != 0).any():
            return s
        target = dtype.lower()
        info = np.iinfo(target)
        if len(vals) and (vals.min() < info.min or vals.max() > info.max):
            return s
        if dtype == "Int16":
            return num.round().astype("Int16")
        if num.isna().any():
            return s
        return num.astype(target)
    except (OverflowError, TypeError, ValueError):
        return s


def _compact(df: pd.DataFrame, table: str) -> pd.DataFrame:
    """Disk için: türetilebilir sütunları at, sayıları küçült, düşük çeşitlilikli metni kategori yap.
    Bilgi kaybı YOK (atılanlar türetilebilir, küçültme yalnızca sığıyorsa). Eski biçimli
    (adlı, float) parçalarla karışık gelse de aynı çıktıyı verir."""
    if table != "pbp":
        return df
    out = df.drop(columns=[c for c in PBP_DERIVED_COLUMNS if c in df.columns])
    for c, t in _PBP_INT_TYPES.items():
        if c in out.columns:
            out[c] = _try_cast(out[c], t)
    for c in _PBP_NULLABLE_INT16:
        if c in out.columns:
            out[c] = _try_cast(out[c], "Int16")
    for c in _PBP_CATEGORY:
        if c in out.columns:
            out[c] = out[c].astype(str).astype("category")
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
            # 2026-12-12: mismatch teşhisi için ayrıntı sütunu (var olan volume'daki dosyaya eklenir)
            cols = {r["name"] for r in c.execute("PRAGMA table_info(pbp_backfill)")}
            if "detail" not in cols:
                c.execute("ALTER TABLE pbp_backfill ADD COLUMN detail TEXT NOT NULL DEFAULT ''")

    # ── SQLite ──────────────────────────────────────────────────────────────

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA busy_timeout = 30000")
        return conn

    def status_map(self, season: str, table: str) -> dict[str, sqlite3.Row]:
        with self._conn() as c:
            rows = c.execute("SELECT game_id,status,attempts,error FROM pbp_backfill WHERE season=? AND tbl=?",
                             (season, table)).fetchall()
        return {r["game_id"]: r for r in rows}

    def mark_many(self, season: str, table: str, items: list[dict]) -> None:
        """items: {game_id, status, error?, note?, detail?, attempt?}. attempt=True deneme sayısını artırır.
        detail: mismatch ayrıntısı (JSON metni); verilmezse boşa çekilir (durum değişti → eski ayrıntı geçersiz)."""
        if not items:
            return
        now = _now_iso()
        with self._conn() as c:
            for it in items:
                c.execute(
                    """INSERT INTO pbp_backfill(game_id,tbl,season,status,attempts,error,note,detail,updated_at)
                       VALUES(?,?,?,?,?,?,?,?,?)
                       ON CONFLICT(game_id,tbl) DO UPDATE SET
                         status=excluded.status,
                         attempts=pbp_backfill.attempts + ?,
                         error=excluded.error, note=excluded.note, detail=excluded.detail,
                         updated_at=excluded.updated_at""",
                    (str(it["game_id"]), table, season, it["status"], 1 if it.get("attempt") else 0,
                     (it.get("error") or "")[:500], (it.get("note") or "")[:300],
                     it.get("detail") or "", now, 1 if it.get("attempt") else 0))

    def detail_count(self) -> int:
        with self._conn() as c:
            return c.execute("SELECT COUNT(*) FROM pbp_backfill WHERE detail != ''").fetchone()[0]

    def games_with_detail(self, table: str) -> set[str]:
        """Ayrıntısı dolu maçlar (revalidate bunların ayrıntısını yeni kuralla yeniler, bütçeye saymaz)."""
        with self._conn() as c:
            return {r["game_id"] for r in c.execute(
                "SELECT game_id FROM pbp_backfill WHERE tbl=? AND detail != ''", (table,)).fetchall()}

    def detail_budget(self) -> int:
        """Yazılabilecek yeni mismatch ayrıntısı sayısı (MAX_DETAILS − dolu olanlar)."""
        return max(MAX_DETAILS - self.detail_count(), 0)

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
        Worker'ın PBP_BACKFILL_LIMIT'i bunu sayar → yeniden başlatma limiti sıfırlamaz.
        requeue() ile yeniden çekilmesi istenen maç (error='requeued') sayılmaz: yoksa diğer
        tablosu 'done' olduğu için limit dolu görünür ve yeniden çekim hiç başlamazdı."""
        marks = ",".join("?" * len(TERMINAL))
        with self._conn() as c:
            return c.execute(f"""SELECT COUNT(DISTINCT game_id) FROM pbp_backfill
                                 WHERE tbl IN ('pbp','rotation') AND status IN ({marks})
                                   AND game_id NOT IN (SELECT game_id FROM pbp_backfill
                                                       WHERE status='error' AND error='requeued')""",
                             TERMINAL).fetchone()[0]

    def last_error(self) -> dict | None:
        with self._conn() as c:
            r = c.execute("""SELECT game_id,tbl,season,status,error,updated_at FROM pbp_backfill
                             WHERE error != '' ORDER BY updated_at DESC LIMIT 1""").fetchone()
        return dict(r) if r else None

    def verification_counts(self) -> dict:
        """{tbl: {verified, mismatch, unverified, empty, error, failed}} — yalnız pbp/rotation.

        verified   = kutu skoruyla gerçekten karşılaştırılıp tutan maç ('done' ve note != 'unverified')
        unverified = karşılaştırılamadı (kutu skoru yok) → 'done' sayılır ama hiçbir şey kanıtlamaz
        mismatch_pct hesabının paydası verified+mismatch'tir (empty/unverified payda DEĞİL)."""
        out = {t: {"verified": 0, "mismatch": 0, "unverified": 0, "empty": 0, "error": 0, "failed": 0}
               for t in GAME_TABLES}
        with self._conn() as c:
            for r in c.execute("""SELECT tbl, status, (note = 'unverified') AS unv, COUNT(*) n
                                  FROM pbp_backfill WHERE tbl IN ('pbp','rotation')
                                  GROUP BY tbl, status, unv"""):
                row = out[r["tbl"]]
                st = r["status"]
                if st == "done":
                    row["unverified" if r["unv"] else "verified"] += r["n"]
                elif st in row:
                    row[st] += r["n"]
        return out

    def mismatch_rule_counts(self) -> dict:
        """{tbl: {kural: maç sayısı}} — mismatch notlarındaki 'PTS:3; REB:1' etiketlerinden.
        Ayrıntı kotası (MAX_DETAILS) dışındaki yüzlerce maçta da hangi kuralın tutmadığını gösterir."""
        out: dict[str, dict[str, int]] = {}
        with self._conn() as c:
            for r in c.execute("SELECT tbl, note FROM pbp_backfill WHERE status='mismatch' AND tbl IN ('pbp','rotation')"):
                for part in (r["note"] or "").split(";"):
                    rule = part.strip().split(":")[0]
                    if rule:
                        d = out.setdefault(r["tbl"], {})
                        d[rule] = d.get(rule, 0) + 1
        return out

    def game_season(self, game_id: str, tbl: str = "pbp") -> str | None:
        with self._conn() as c:
            r = c.execute("SELECT season FROM pbp_backfill WHERE game_id=? AND tbl=?", (game_id, tbl)).fetchone()
        return r["season"] if r else None

    def game_verification(self) -> dict:
        """MAÇ bazlı mutabakat (plan §5 hedefi: maçların ≥%99'u birebir).
        verified_games = en az bir tablosu kutu skoruyla gerçekten karşılaştırılmış maç;
        mismatch_games = bunlardan herhangi bir tablosu tutmayan. (Birim bazlı oran için
        verification_counts(): pbp 50/50 mismatch + rotation 50/50 done = birimde %50, maçta %100.)"""
        with self._conn() as c:
            r = c.execute("""SELECT
                COUNT(DISTINCT CASE WHEN status='mismatch' THEN game_id END) AS bad,
                COUNT(DISTINCT CASE WHEN status='mismatch' OR (status='done' AND note != 'unverified')
                                    THEN game_id END) AS verified
                FROM pbp_backfill WHERE tbl IN ('pbp','rotation')""").fetchone()
        bad, verified = int(r["bad"] or 0), int(r["verified"] or 0)
        return {"mismatch_games": bad, "verified_games": verified,
                "mismatch_pct": round(100.0 * bad / verified, 2) if verified else None}

    def mismatch_samples(self, limit: int = 3, tbl: str | None = None) -> list[dict]:
        """Ayrıntısı kayıtlı mismatch maçları. detail JSON olarak ayrıştırılır.
        Çeşitli: önce her (tablo, kural) grubundan en yeni örnek, sonra kalan en yeniler (tek kural havuzu kaplamasın)."""
        q = "SELECT game_id,tbl,season,note,detail,updated_at FROM pbp_backfill WHERE status='mismatch' AND detail != ''"
        args: list = []
        if tbl:
            q += " AND tbl=?"
            args.append(tbl)
        q += " ORDER BY updated_at DESC, game_id LIMIT 400"
        with self._conn() as c:
            rows = c.execute(q, args).fetchall()
        seen: set = set()
        first, rest = [], []
        for r in rows:
            group = (r["tbl"], (r["note"] or "").split(";")[0].split(":")[0].strip())
            (rest if group in seen else first).append(r)
            seen.add(group)
        out = []
        for r in (first + rest)[: int(limit)]:
            try:
                d = json.loads(r["detail"])
            except ValueError:
                d = {"unparsable": True}
            out.append({"game_id": r["game_id"], "table": r["tbl"], "season": r["season"],
                        "note": r["note"], "updated_at": r["updated_at"], "detail": d})
        return out

    def games_with_status(self, status: str, tbl: str, season: str | None = None,
                          limit: int | None = None) -> list[tuple[str, str]]:
        """[(season, game_id)] — verilen durumdaki maçlar (revalidate / requeue için)."""
        q = "SELECT season,game_id FROM pbp_backfill WHERE tbl=? AND status=?"
        args: list = [tbl, status]
        if season:
            q += " AND season=?"
            args.append(season)
        q += " ORDER BY season DESC, game_id"
        if limit:
            q += " LIMIT ?"
            args.append(int(limit))
        with self._conn() as c:
            return [(r["season"], r["game_id"]) for r in c.execute(q, args)]

    def source_missing_count(self) -> dict:
        """{tbl: maç} — kaynağın eksik döndürdüğü ('empty' + not 'source_missing:…') maçlar."""
        with self._conn() as c:
            return {r["tbl"]: r["n"] for r in c.execute(
                "SELECT tbl, COUNT(*) n FROM pbp_backfill WHERE status='empty' AND note LIKE 'source_missing%' GROUP BY tbl")}

    def source_missing_kinds(self) -> dict:
        """{tür: maç} — 'team' (takım verisi eksik) / 'out' (OUT zamanı hatalı) / 'other'; yalnız rotation+pbp 'empty' kaynak maçları."""
        out = {"team": 0, "out": 0}
        with self._conn() as c:
            for r in c.execute("SELECT note FROM pbp_backfill WHERE status='empty' AND note LIKE 'source_missing%'"):
                n = r["note"] or ""
                out["out" if "source_missing_out" in n else "team"] += 1
        return out

    def requeue(self, tbl: str, status: str = "mismatch", season: str | None = None,
                limit: int | None = None, note_prefix: str | None = None) -> int:
        """Durumdaki maçları 'error'a (deneme 0) çevirir → işçi yeniden çeker. Dönüş: kuyruğa alınan sayı.
        fetched_games() terminal durumları sayar, bu yüzden requeue edilen maçlar PBP_BACKFILL_LIMIT'e
        yer açar (yeniden çekim limiti de tüketir — sayaç 'çekilmiş maç'tır)."""
        rows = self.games_with_status(status, tbl, season, None if note_prefix else limit)
        if note_prefix:
            with self._conn() as c:
                ok = {r["game_id"] for r in c.execute("SELECT game_id FROM pbp_backfill WHERE tbl=? AND note LIKE ?",
                                                      (tbl, note_prefix + "%"))}
            rows = [r for r in rows if r[1] in ok][: limit if limit else None]
        now = _now_iso()
        with self._conn() as c:
            for _season, gid in rows:
                c.execute("""UPDATE pbp_backfill SET status='error', attempts=0, error='requeued', detail='',
                             updated_at=? WHERE game_id=? AND tbl=?""", (now, gid, tbl))
        return len(rows)

    def size_report(self) -> dict:
        """Diskte tablo başına bayt + maç başına ortalama (yalnız pbp/rotation) — sync-health 'disk' için."""
        sizes = {t: 0 for t in TABLES}
        parts = 0
        for p in self.root.rglob("*.parquet"):
            try:
                n = p.stat().st_size
            except OSError:
                continue
            if p.parent.name == "_parts":
                parts += n
            for t in TABLES:
                if p.name.endswith(f"__{t}.parquet") or f"__{t}__" in p.name:
                    sizes[t] += n
                    break
        done = {t: 0 for t in GAME_TABLES}
        with self._conn() as c:
            for r in c.execute("""SELECT tbl, COUNT(*) n FROM pbp_backfill
                                  WHERE tbl IN ('pbp','rotation') AND status IN ('done','mismatch') GROUP BY tbl"""):
                done[r["tbl"]] = r["n"]
        per_game = {t: (round(sizes[t] / done[t]) if done[t] else None) for t in GAME_TABLES}
        both = (sizes["pbp"] + sizes["rotation"])
        games = max(done["pbp"], done["rotation"])
        return {"bytes_by_table": sizes, "parts_bytes": parts, "games_by_table": done,
                "bytes_per_game": per_game,
                "bytes_per_game_total": round(both / games) if games else None}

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

    def read_table(self, season: str, table: str, columns: list[str] | None = None) -> pd.DataFrame:
        """Sezon dosyası + (varsa) bekleyen parçalar; maç başına en son kaynak kazanır.
        columns: yalnız bu sütunlar okunur (parquet sütun budama; olmayanlar sessizce atlanır; maç sütunu her zaman eklenir)."""
        srcs = ([self.final_path(season, table)] if self.final_path(season, table).exists() else []) \
            + self._parts(season, table)
        if not srcs:
            return pd.DataFrame()
        g = GAME_COL[table]

        def rd(p):
            if not columns:
                return pd.read_parquet(p)
            import pyarrow.parquet as pq
            have = set(pq.read_schema(p).names)
            return pd.read_parquet(p, columns=[c for c in dict.fromkeys([g, *columns]) if c in have])
        if len(srcs) == 1:
            return rd(srcs[0])
        frames = []
        for i, p in enumerate(srcs):
            f = rd(p)
            f["_src"] = i
            frames.append(f)
        df = pd.concat(frames, ignore_index=True)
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

    # ── Açılış görevleri işareti (bir kez çalışsın, restart'ta tekrar etmesin) ──

    @property
    def auto_path(self) -> Path:
        return self.root / "_auto.json"

    def read_auto(self) -> dict:
        try:
            return json.loads(self.auto_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def write_auto(self, data: dict) -> None:
        tmp = self.auto_path.with_name("._auto.json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.auto_path)

    def mismatch_total(self) -> int:
        with self._conn() as c:
            return c.execute("SELECT COUNT(*) FROM pbp_backfill WHERE status='mismatch' AND tbl IN ('pbp','rotation')").fetchone()[0]

    def mismatches_without_detail(self) -> int:
        with self._conn() as c:
            return c.execute("""SELECT COUNT(*) FROM pbp_backfill WHERE status='mismatch' AND detail=''
                                AND tbl IN ('pbp','rotation')""").fetchone()[0]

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
