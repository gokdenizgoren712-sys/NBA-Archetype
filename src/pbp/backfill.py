# -*- coding: utf-8 -*-
"""Geri doldurma yöneticisi: eksik olanı bul → çek → doğrula → diske yaz → kaldığın yerden devam et.

CLI (yerel makinede ya da Railway shell'inde; ağ erişimi olan yerde):

    python -m src.pbp.backfill --from 2026-27 --to 1996-97 --tables gamelog,pbp,rotation \\
        [--dry-run] [--limit 50] [--dir /path/to/pbp]

Sıra (plan §1): önce tablo A+B (gamelog, sezon×tür başına 1 istek, dakikalar), sonra
tablo C+D güncel sezondan GERİYE doğru — ilk günlerde bile en değerli yıllar hazır olur.
E (hustle) en sona bırakıldı, henüz yok (`--tables hustle` hata verir).

Hız ve hata (plan §2): istek arası ~0.8-1.0 sn + sapma; istek hata verirse 5→10→20→60 sn
geri çekilme; art arda 5 maç hata verirse 15 dk soğuma. Şema değişirse (SchemaError) tur
DURUR (sessiz boş veri yok). Maç 5 denemede çekilemezse 'failed' olur ve elle sıfırlanana
dek atlanır.

Kaldığı yerden devam: ilerleme `pbp_backfill` tablosunda (store.py). Terminal durumlar
(done/empty/mismatch) bir daha çekilmez. Limit (--limit N) bu koşuda işlenen maç sayısıdır.
"""
from __future__ import annotations

import argparse
import random
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone

import pandas as pd

from . import derive as _derive  # noqa: F401  (iskelet: türetme işleri sonraki adım)
from . import fetch, store as st, validate

GAME_TABLES = ("pbp", "rotation")
KNOWN_TABLES = ("gamelog", "pbp", "rotation")
PENDING_STATES = ("error",)


class RequestFailed(RuntimeError):
    """Geri çekilmeli tüm denemeler bitti."""


class AbortRun(RuntimeError):
    """Tur devam edemez (şema değişti)."""


@dataclass
class Config:
    frm: str | None = None             # en yeni sezon (varsayılan: takvimdeki güncel)
    to: str | None = None              # en eski sezon (varsayılan: gamelog 1946-47, olaylar 1996-97)
    tables: tuple = KNOWN_TABLES
    limit: int | None = None           # bu koşuda işlenecek en çok maç
    dry_run: bool = False
    min_delay: float = 0.8
    jitter: float = 0.25
    backoff: tuple = (5, 10, 20, 60)
    cooldown_after: int = 5
    cooldown_seconds: int = 15 * 60
    chunk_games: int = 100
    max_attempts: int = 5
    current_stale_hours: float = 12.0  # güncel sezon gamelog'u bundan eskiyse yenilenir


def parse_tables(raw: str | tuple | list) -> tuple:
    items = [t.strip() for t in (raw.split(",") if isinstance(raw, str) else raw) if t.strip()]
    for t in items:
        if t not in KNOWN_TABLES:
            hint = " (hustle henüz yok: plan §1 E, en son)" if t == "hustle" else ""
            raise ValueError(f"unknown table {t!r}; choose from {KNOWN_TABLES}{hint}")
    return tuple(dict.fromkeys(items)) or KNOWN_TABLES


def _iso(ts: float | None = None) -> str:
    return datetime.fromtimestamp(ts or time.time(), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Runner:
    def __init__(self, store: st.Store, client, cfg: Config, *, should_stop, should_pause,
                 sleep, heartbeat, log):
        self.store, self.client, self.cfg = store, client, cfg
        self.should_stop, self.should_pause = should_stop, should_pause
        self.sleep, self.heartbeat, self.log = sleep, heartbeat, log
        self.newest = cfg.frm or st.latest_season()
        self.t0 = time.time()
        self.games = 0            # bu koşuda en az bir tablosu tamamlanan maç
        self.units = 0            # bu koşuda tamamlanan (maç × tablo)
        self.requests = 0
        self.errors = 0
        self.consecutive_failures = 0
        self.state = "running"
        self.current_season: str | None = None
        self.buffers: dict[tuple, list] = {}       # (season, tbl) -> [df]
        self.marks: dict[tuple, list] = {}         # (season, tbl) -> [mark dict]
        self.buf_games: dict[tuple, int] = {}

    # ── İstek: geri çekilme + hız ──────────────────────────────────────────

    def _pace(self) -> None:
        self.sleep(self.cfg.min_delay + random.random() * self.cfg.jitter)

    def _wait(self, seconds: float) -> None:
        """Uzun beklemeyi dilimle: durdurma isteğine hızlı cevap ver."""
        left = seconds
        while left > 0 and not self.should_stop():
            step = min(5.0, left)
            self.sleep(step)
            left -= step

    def _request(self, fn, what: str):
        last = None
        for delay in (0,) + tuple(self.cfg.backoff):
            if delay:
                self._wait(delay)
                if self.should_stop():
                    break
            try:
                self.requests += 1
                out = fn()
                self._pace()
                return out
            except fetch.SchemaError:
                raise
            except Exception as exc:                          # noqa: BLE001 — ağ/JSON hataları tek tip değil
                last = exc
                self.log(f"[retry] {what}: {type(exc).__name__}: {exc}")
        raise RequestFailed(f"{what}: {type(last).__name__ if last else 'stopped'}: {last}")

    # ── İlerleme özeti ─────────────────────────────────────────────────────

    def snapshot(self, state: str | None = None) -> dict:
        s = self.store
        counts = s.counts()
        season_games, season_done = s.season_games(), s.season_counts()
        first = st.season_start(st.PBP_FIRST_SEASON)
        want = [t for t in self.cfg.tables if t in GAME_TABLES]
        seasons, total_units, done_units = {}, 0, 0
        for season, g in sorted(season_games.items(), reverse=True):
            if st.season_start(season) < first:
                continue
            row = {"games": g}
            for t in GAME_TABLES:
                row[t] = season_done.get(season, {}).get(t, 0)
            seasons[season] = row
            for t in want:
                total_units += g
                done_units += row[t]
        elapsed_h = max((time.time() - self.t0) / 3600.0, 1e-9)
        rate = self.units / elapsed_h if self.units else 0.0
        remaining = max(total_units - done_units, 0)
        snap = {
            "updated_at": _iso(), "state": state or self.state,
            "run_started": _iso(self.t0), "current_season": self.current_season,
            "run_games": self.games, "run_units": self.units, "run_requests": self.requests,
            "units_per_hour": round(rate, 1),
            "eta_hours": round(remaining / rate, 1) if rate else None,
            "known_units_total": total_units, "known_units_done": done_units,
            "known_progress_pct": round(100.0 * done_units / total_units, 2) if total_units else None,
            "seasons": seasons,
            "counts": counts,
            "mismatch": sum(c.get("mismatch", 0) for t, c in counts.items() if t in GAME_TABLES),
            "verification": s.verification_counts(),
            "failed": sum(c.get("failed", 0) for c in counts.values()),
            "errors_this_run": self.errors,
            "limit": self.cfg.limit,
            "last_error": s.last_error(),
        }
        return snap

    def progress(self, state: str | None = None) -> None:
        self.store.write_progress(self.snapshot(state))

    # ── Parça yazma ────────────────────────────────────────────────────────

    def flush(self, season: str, tbl: str) -> None:
        key = (season, tbl)
        frames, marks = self.buffers.pop(key, []), self.marks.pop(key, [])
        self.buf_games.pop(key, None)
        if frames:
            self.store.write_part(season, tbl, pd.concat(frames, ignore_index=True))
        # Önce veri, sonra ilerleme: arada çökerse maçlar yeniden çekilir (yinelenen satırı birleştirme atar)
        self.store.mark_many(season, tbl, marks)

    def flush_all(self) -> None:
        for (season, tbl) in list(set(self.buffers) | set(self.marks)):
            self.flush(season, tbl)

    def _detail_for(self, check) -> str:
        """Mismatch ayrıntısı (kota: store.MAX_DETAILS; henüz yazılmamış tampondakiler de sayılır)."""
        if check.ok or not check.detail:
            return ""
        pending = sum(1 for ms in self.marks.values() for m in ms if m.get("detail"))
        return check.detail_json() if self.store.detail_budget() - pending > 0 else ""

    def _queue(self, season: str, tbl: str, game_id: str, df: pd.DataFrame | None, status: str, note: str,
               detail: str = "") -> None:
        key = (season, tbl)
        if df is not None and not df.empty:
            self.buffers.setdefault(key, []).append(df)
        self.marks.setdefault(key, []).append({"game_id": game_id, "status": status, "note": note,
                                               "detail": detail})
        self.buf_games[key] = self.buf_games.get(key, 0) + 1
        if self.buf_games[key] >= self.cfg.chunk_games:
            self.flush(season, tbl)

    # ── Faz 1: tablo A + B ─────────────────────────────────────────────────

    def gamelog_phase(self, seasons: list[str]) -> None:
        for season in seasons:
            self.current_season = season
            for kind in ("player", "team"):
                tbl = f"gamelog_{kind}"
                items = {f"S:{season}:{t}": t for t in fetch.SEASON_TYPES}
                rows = self.store.status_map(season, tbl)
                done = all(i in rows and rows[i]["status"] in st.TERMINAL for i in items)
                p = self.store.final_path(season, tbl)
                stale = season == self.newest and p.exists() and \
                    (time.time() - p.stat().st_mtime) > self.cfg.current_stale_hours * 3600
                if done and not stale:
                    if kind == "team" and p.exists() and season not in self.store.season_games():
                        self.store.set_season_games(season, pd.read_parquet(p, columns=["GAME_ID"])["GAME_ID"].nunique())
                    continue
                if self.should_stop():
                    return
                frames, marks = [], []
                try:
                    for item, stype in items.items():
                        df = self._request(lambda s=stype: fetch.fetch_gamelog(self.client, season, s, kind),
                                           f"gamelog[{kind}] {season} {stype}")
                        marks.append({"game_id": item, "status": "empty" if df.empty else "done",
                                      "note": f"{len(df)} rows"})
                        if not df.empty:
                            frames.append(df)
                except fetch.SchemaError as exc:
                    self._schema_error(season, tbl, "S:" + season, exc)
                except RequestFailed as exc:
                    self.errors += 1
                    self.store.mark_many(season, tbl, [{"game_id": i, "status": "error",
                                                        "error": str(exc), "attempt": True} for i in items])
                    self.log(f"[error] {exc}")
                    continue
                if frames:
                    full = pd.concat(frames, ignore_index=True)
                    self.store.write_table(season, tbl, full)
                    if kind == "team":
                        self.store.set_season_games(season, full["GAME_ID"].nunique())
                self.store.mark_many(season, tbl, marks)
                self.heartbeat()
                self.progress()

    def _schema_error(self, season, tbl, game_id, exc) -> None:
        self.store.mark_many(season, tbl, [{"game_id": game_id, "status": "schema_error",
                                            "error": str(exc), "attempt": True}])
        self.state = "schema_error"
        self.progress("schema_error")
        raise AbortRun(str(exc))

    # ── Faz 2: tablo C + D ─────────────────────────────────────────────────

    def _todo(self, season: str, tables: list[str], quiet: bool = False) -> list[tuple[str, list[str]]]:
        team = self.store.read_table(season, "gamelog_team")
        if team.empty:
            if not quiet:
                self.log(f"[skip] {season}: no game list yet (gamelog_team missing)")
            return []
        games = (team.sort_values(["GAME_DATE", "GAME_ID"]).drop_duplicates("GAME_ID")["GAME_ID"].tolist())
        maps = {t: self.store.status_map(season, t) for t in tables}
        requeued, fresh, retry = [], [], []
        for gid in games:
            need, has_err, is_requeued = [], False, False
            for t in tables:
                row = maps[t].get(gid)
                if row is None:
                    need.append(t)
                elif row["status"] in st.TERMINAL or row["status"] == "failed":
                    continue
                elif row["status"] != "schema_error" and row["attempts"] >= self.cfg.max_attempts:
                    continue                       # şema hatası tur başına 1 istekle durur → yeniden denenir
                else:
                    need.append(t)
                    has_err = True
                    is_requeued = is_requeued or row["error"] == "requeued"
            if need:
                (requeued if is_requeued else retry if has_err else fresh).append((gid, need))
        return requeued + fresh + retry            # yönetici yeniden çekim isteği (requeue) her zaman öne geçer

    def games_phase(self, seasons: list[str], tables: list[str]) -> None:
        for season in seasons:
            self.current_season = season
            todo = self._todo(season, tables)
            if not todo:
                self._maybe_consolidate(season, tables)
                continue
            box = self.store.read_table(season, "gamelog_player")
            box_by_game = {g: d for g, d in box.groupby("GAME_ID")} if not box.empty else {}
            for gid, need in todo:
                if self._stop_requested():
                    self.flush_all()
                    return
                self._one_game(season, gid, need, box_by_game.get(gid))
                if self.cfg.limit is not None and self.games >= self.cfg.limit:
                    self.flush_all()
                    self.state = "limit_reached"
                    return
            for t in tables:
                self.flush(season, t)
            self._maybe_consolidate(season, tables)

    def _stop_requested(self) -> bool:
        if self.should_stop():
            self.state = "stopped"
            return True
        if self.should_pause():
            self.progress("paused")
            while self.should_pause() and not self.should_stop():
                self.sleep(5.0)
            if self.should_stop():
                self.state = "stopped"
                return True
        return False

    def _maybe_consolidate(self, season: str, tables: list[str]) -> None:
        for t in tables:
            if self.store.has_parts(season, t):
                self.store.consolidate(season, t)

    def _one_game(self, season: str, gid: str, need: list[str], box) -> None:
        self.heartbeat()
        got = False
        prior = {t: self.store.status_map(season, t).get(gid) for t in need}
        for tbl in need:
            try:
                if tbl == "pbp":
                    df = self._request(lambda: fetch.fetch_pbp(self.client, gid), f"pbp {gid}")
                else:
                    df = self._request(lambda: fetch.fetch_rotation(self.client, gid), f"rotation {gid}")
            except fetch.SchemaError as exc:
                self.flush_all()
                self._schema_error(season, tbl, gid, exc)
            except RequestFailed as exc:
                self.errors += 1
                self.consecutive_failures += 1
                attempts = (prior[tbl]["attempts"] if prior[tbl] else 0) + 1
                self.store.mark_many(season, tbl, [{
                    "game_id": gid, "attempt": True, "error": str(exc),
                    "status": "failed" if attempts >= self.cfg.max_attempts else "error"}])
                self.log(f"[error] {exc}")
                if self.consecutive_failures >= self.cfg.cooldown_after:
                    self.log(f"[cooldown] {self.consecutive_failures} failures in a row, "
                             f"pausing {self.cfg.cooldown_seconds // 60} min")
                    self.flush_all()
                    self.progress("cooldown")
                    self._wait(self.cfg.cooldown_seconds)
                    self.consecutive_failures = 0
                continue
            self.consecutive_failures = 0
            if df.empty:
                self._queue(season, tbl, gid, None, "empty", "no rows")
            else:
                check = (validate.reconcile_pbp(df, box) if tbl == "pbp" else validate.check_rotation(df, box))
                self._queue(season, tbl, gid, df, "done" if check.ok else "mismatch", check.note(),
                            self._detail_for(check))
            self.units += 1
            got = True
        if got:
            self.games += 1
            if self.games % 25 == 0:
                self.progress()

    # ── Giriş ──────────────────────────────────────────────────────────────

    def plan(self) -> dict:
        """--dry-run: ağa çıkmadan ne yapılacağını say."""
        cfg = self.cfg
        oldest = cfg.to or st.GAMELOG_FIRST_SEASON
        out = {"state": "dry_run", "newest": self.newest, "oldest": oldest,
               "gamelog_requests": 0, "game_requests": 0, "seasons_without_game_list": []}
        if "gamelog" in cfg.tables:
            for season in st.seasons_desc(self.newest, oldest):
                for kind in ("player", "team"):
                    rows = self.store.status_map(season, f"gamelog_{kind}")
                    todo = [t for t in fetch.SEASON_TYPES
                            if rows.get(f"S:{season}:{t}") is None
                            or rows[f"S:{season}:{t}"]["status"] not in st.TERMINAL or season == self.newest]
                    out["gamelog_requests"] += len(todo)
        tables = [t for t in cfg.tables if t in GAME_TABLES]
        if tables:
            lo = oldest if st.season_start(oldest) >= st.season_start(st.PBP_FIRST_SEASON) else st.PBP_FIRST_SEASON
            for season in st.seasons_desc(self.newest, lo):
                todo = self._todo(season, tables, quiet=True)
                if not todo and not self.store.final_path(season, "gamelog_team").exists():
                    out["seasons_without_game_list"].append(season)
                out["game_requests"] += sum(len(n) for _, n in todo)
        out["total_requests"] = out["gamelog_requests"] + out["game_requests"]
        out["est_hours"] = round(out["total_requests"] * (cfg.min_delay + cfg.jitter / 2) / 3600.0, 2)
        return out

    def run(self) -> dict:
        cfg = self.cfg
        oldest = cfg.to or st.GAMELOG_FIRST_SEASON
        if st.season_start(oldest) > st.season_start(self.newest):
            raise ValueError(f"--from {self.newest} must not be older than --to {oldest}")
        if cfg.dry_run:
            return self.plan()
        try:
            if "gamelog" in cfg.tables:
                self.gamelog_phase(st.seasons_desc(self.newest, oldest))
            tables = [t for t in cfg.tables if t in GAME_TABLES]
            if tables and self.state == "running" and not self.should_stop():
                lo = oldest if st.season_start(oldest) >= st.season_start(st.PBP_FIRST_SEASON) else st.PBP_FIRST_SEASON
                self.games_phase(st.seasons_desc(self.newest, lo), tables)
            if self.state == "running":
                self.state = "stopped" if self.should_stop() else "complete"
        except AbortRun:
            pass
        finally:
            self.flush_all()
            if self.current_season and self.state in ("complete", "limit_reached", "stopped"):
                self._maybe_consolidate(self.current_season, list(GAME_TABLES))
            self.progress()
        snap = self.snapshot()
        snap["state"] = self.state
        return snap


def run(store: st.Store, client, cfg: Config | None = None, *, should_stop=lambda: False,
        should_pause=lambda: False, sleep=time.sleep, heartbeat=lambda: None, log=print) -> dict:
    return Runner(store, client, cfg or Config(), should_stop=should_stop, should_pause=should_pause,
                  sleep=sleep, heartbeat=heartbeat, log=log).run()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="NBA play-by-play / game log backfill (resumable)")
    ap.add_argument("--from", dest="frm", help="newest season, e.g. 2026-27 (default: current)")
    ap.add_argument("--to", help="oldest season (default: 1946-47 for gamelog, 1996-97 for events)")
    ap.add_argument("--tables", default="gamelog,pbp,rotation", help="gamelog,pbp,rotation")
    ap.add_argument("--limit", type=int, help="stop after N games processed in this run")
    ap.add_argument("--dry-run", action="store_true", help="count requests, send nothing")
    ap.add_argument("--dir", help="output directory (default: $PBP_DIR or data/pbp)")
    ap.add_argument("--min-delay", type=float, default=0.8)
    a = ap.parse_args(argv)
    cfg = Config(frm=a.frm, to=a.to, tables=parse_tables(a.tables), limit=a.limit,
                 dry_run=a.dry_run, min_delay=a.min_delay)
    store = st.Store(a.dir)
    client = None if a.dry_run else fetch.NbaClient()
    out = run(store, client, cfg)
    brief = {k: out.get(k) for k in ("state", "run_games", "run_units", "run_requests", "known_progress_pct",
                                     "eta_hours", "mismatch", "failed", "errors_this_run",
                                     "total_requests", "est_hours", "gamelog_requests", "game_requests")
             if k in out}
    print(brief)
    return 0 if out.get("state") in ("complete", "limit_reached", "stopped", "dry_run") else 1


if __name__ == "__main__":
    sys.exit(main())
