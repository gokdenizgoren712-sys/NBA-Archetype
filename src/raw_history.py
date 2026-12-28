# -*- coding: utf-8 -*-
"""Geçmiş NBA sezonlarının HAM oyuncu tablolarını (2013-14…2024-25) sunucuda toplamak için çekirdek (yalnız ölçüm/arketip v2 için).

Puanlara/canlı sayfalara DOKUNMAZ: çıktı `raw_history/{sezon}/{tablo}.parquet` + `{sezon}/_manifest.json` alt klasöründedir;
canlı yükleyiciler yalnız klasör kökündeki `{sezon}__player_scores.parquet` adını tarar (tests/test_raw_history.py bunu kilitler).

Tasarım:
* Tablo başına BİR istek; fetch_data'nın "hatayı yut" davranışı YOK: her hata görünür, ilk hatada tur DURUR (bir sonraki tur uzun bekler).
* Hangi sezonda hangi uç noktanın dolu olduğu tahmine bırakılmaz: her tablo her sezon denenir; boş/eksik kolonlu yanıt manifest'e
  `empty` / `missing_columns` olarak (kolon listesiyle) yazılır, hata sayılmaz.
* Kaldığı yerden devam: manifest'te ok/empty olan tablo tekrar istenmez.
* Çekim tek başına bir tur için `max_requests` ile sınırlıdır (nazik hız).
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

FIRST_SEASON, LAST_SEASON = "2013-14", "2024-25"
FOLDER = "raw_history"
STATE = "_state.json"
MANIFEST = "_manifest.json"
TIMEOUT = 60

# (ad, beklenen anahtar kolonlar): hepsinde PLAYER_ID / PLAYER_NAME olmalı; yoksa missing_columns olarak kaydedilir.
TABLES = [
    ("Base", ["PLAYER_ID", "MIN", "GP"]), ("Advanced", ["PLAYER_ID", "USG_PCT"]), ("Usage", ["PLAYER_ID"]),
    ("Misc", ["PLAYER_ID"]), ("Scoring", ["PLAYER_ID"]),
    ("Hustle", ["PLAYER_ID"]),
    ("PT_Drives", ["PLAYER_ID"]), ("PT_CatchShoot", ["PLAYER_ID"]), ("PT_PullUpShot", ["PLAYER_ID"]),
    ("PT_Passing", ["PLAYER_ID"]), ("PT_Possessions", ["PLAYER_ID"]), ("PT_SpeedDistance", ["PLAYER_ID"]),
    ("Bios", ["PLAYER_ID"]), ("PlayerIndex", ["PERSON_ID"]),
    ("Synergy_PRBallHandler", ["PLAYER_ID"]), ("Synergy_Cut", ["PLAYER_ID"]),
]
TABLE_NAMES = [t for t, _ in TABLES]
_NEEDED = dict(TABLES)


# ── ESKİ SEZONLAR (1996-97…2012-13; yalnız NBA.com'un kendi tabloları: takip/hustle/synergy/gravity İSTENMEZ) ──────────────────────────────
OLD_FIRST, OLD_LAST = "1996-97", "2012-13"
OLD_TABLES = [("Base", ["PLAYER_ID", "MIN", "GP"]), ("Advanced", ["PLAYER_ID", "USG_PCT"]), ("Usage", ["PLAYER_ID"]), ("Misc", ["PLAYER_ID"]), ("Scoring", ["PLAYER_ID"])]
OLD_TABLE_NAMES = [t for t, _ in OLD_TABLES]


def old_seasons() -> list[str]:
    """En yeniden eskiye: 2012-13 … 1996-97 (17 sezon). `seasons()` (2013+) DEĞİŞMEZ: arketip v2 doğrulamasının sezon kümesi sabit."""
    out = []
    for y in range(int(OLD_FIRST[:4]), int(OLD_LAST[:4]) + 1):
        out.append(f"{y}-{(y + 1) % 100:02d}")
    return out[::-1]


def old_requests_total() -> int:
    return len(old_seasons()) * len(OLD_TABLES)


def seasons() -> list[str]:
    """En yeniden eskiye: 2024-25 … 2013-14."""
    out = []
    for y in range(int(FIRST_SEASON[:4]), int(LAST_SEASON[:4]) + 1):
        out.append(f"{y}-{(y + 1) % 100:02d}")
    return out[::-1]


def requests_total() -> int:
    return len(seasons()) * len(TABLES)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _fetch_table(season: str, table: str) -> pd.DataFrame:
    """Gerçek istek (nba_api). Hata YUTULMAZ."""
    from nba_api.stats.endpoints import (leaguedashplayerbiostats, leaguedashplayerstats, leaguedashptstats, leaguehustlestatsplayer,
                                         playerindex, synergyplaytypes)
    if table in ("Base", "Advanced", "Usage", "Misc", "Scoring"):
        return leaguedashplayerstats.LeagueDashPlayerStats(season=season, season_type_all_star="Regular Season", measure_type_detailed_defense=table,
                                                           per_mode_detailed="PerGame", timeout=TIMEOUT).get_data_frames()[0]
    if table == "Hustle":
        return leaguehustlestatsplayer.LeagueHustleStatsPlayer(season=season, season_type_all_star="Regular Season", per_mode_time="PerGame", timeout=TIMEOUT).get_data_frames()[0]
    if table.startswith("PT_"):
        return leaguedashptstats.LeagueDashPtStats(season=season, season_type_all_star="Regular Season", pt_measure_type=table[3:], per_mode_simple="PerGame",
                                                   player_or_team="Player", timeout=TIMEOUT).get_data_frames()[0]
    if table == "Bios":
        return leaguedashplayerbiostats.LeagueDashPlayerBioStats(season=season, per_mode_simple="PerGame", timeout=TIMEOUT).get_data_frames()[0]
    if table == "PlayerIndex":
        return playerindex.PlayerIndex(season=season, timeout=TIMEOUT).get_data_frames()[0]
    if table.startswith("Synergy_"):
        return synergyplaytypes.SynergyPlayTypes(season=season, season_type_all_star="Regular Season", player_or_team_abbreviation="P",
                                                 play_type_nullable=table[8:], type_grouping_nullable="offensive", per_mode_simple="PerGame", timeout=TIMEOUT).get_data_frames()[0]
    raise ValueError(f"bilinmeyen tablo: {table}")


def classify_error(exc: BaseException) -> str:
    """Hata türü: sonraki bekleme süresini belirler (kısa, sızıntısız)."""
    s = f"{type(exc).__name__} {exc}".lower()
    if "429" in s or "too many" in s or "rate" in s:
        return "rate_limited"
    if "403" in s or "forbidden" in s or "denied" in s or "bot" in s:
        return "blocked"
    if "timeout" in s or "timed out" in s:
        return "timeout"
    if "json" in s or "expecting value" in s:
        return "bad_response"
    return "other"


def short_err(exc: BaseException) -> str:
    msg = re.sub(r"(/[\w.\-@]+){2,}", "<yol>", f"{type(exc).__name__}: {exc}")
    return re.sub(r"[A-Za-z0-9_\-]{32,}", "<gizli>", msg)[:160]


WAIT_HOURS = {"rate_limited": 24, "blocked": 48, "timeout": 6, "bad_response": 12, "other": 12}


def _read_json(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:                                      # noqa: BLE001
        return {}


def read_manifest(out: Path, season: str) -> dict:
    return _read_json(Path(out) / FOLDER / season / MANIFEST)


def table_done(out: Path, season: str, table: str, man: dict | None = None) -> bool:
    man = man if man is not None else read_manifest(out, season)
    e = (man.get("tables") or {}).get(table)
    return bool(e) and e.get("status") in ("ok", "empty")


def season_complete(out: Path, season: str) -> bool:
    man = read_manifest(out, season)
    return all(table_done(out, season, t, man) for t in TABLE_NAMES)


def pending(out: Path) -> list[tuple[str, str]]:
    return [(s, t) for s in seasons() for t in TABLE_NAMES if not table_done(out, s, t)]


def pending_old(out: Path) -> list[tuple[str, str]]:
    return [(s, t) for s in old_seasons() for t in OLD_TABLE_NAMES if not table_done(out, s, t)]


def old_complete(out: Path) -> bool:
    return not pending_old(out)


def _write_manifest(folder: Path, man: dict) -> None:
    (folder / MANIFEST).write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")


def run(out: Path, fetch=None, sleep: float = 1.5, max_requests: int | None = None, stop=None, older: bool = False) -> dict:
    """Bir tur: eksik tabloları sırayla iste. İlk hatada DUR. Döner {requests, done, halted|None, stopped_by_budget}.
    older=True: 2013+ bittikten sonra 1996-97…2012-13 (yalnız OLD_TABLES). Varsayılan False = eski davranış."""
    fetch = fetch or _fetch_table
    root = Path(out) / FOLDER
    sent = 0
    halted = None
    budget = False
    plan = [(s_, TABLE_NAMES, _NEEDED) for s_ in seasons()] + ([(s_, OLD_TABLE_NAMES, dict(OLD_TABLES)) for s_ in old_seasons()] if older else [])
    for season, names, needed in plan:
        todo = [t for t in names if not table_done(out, season, t)]
        if not todo:
            continue
        folder = root / season
        folder.mkdir(parents=True, exist_ok=True)
        man = read_manifest(out, season) or {"season": season, "tables": {}}
        for table in todo:
            if stop is not None and stop():
                budget = True
                break
            if max_requests is not None and sent >= max_requests:
                budget = True
                break
            sent += 1
            try:
                df = fetch(season, table)
                if df is None or not hasattr(df, "columns"):
                    raise ValueError("yanıt tablo değil")
            except Exception as exc:                       # noqa: BLE001
                kind = classify_error(exc)
                man["tables"][table] = {"status": "error", "kind": kind, "error": short_err(exc), "at": _now()}
                _write_manifest(folder, man)
                halted = {"season": season, "table": table, "kind": kind, "error": short_err(exc), "wait_hours": WAIT_HOURS[kind]}
                break
            cols = [str(c) for c in df.columns]
            missing = [c for c in needed.get(table, []) if c not in cols]
            status = "empty" if len(df) == 0 else "ok"
            entry = {"status": status, "rows": int(len(df)), "columns": len(cols), "at": _now()}
            if missing:
                entry["missing_columns"] = missing
                entry["columns_seen"] = cols[:60]          # ilk gerçek yanıtın kolon listesi görünsün (tahmin yok)
            if len(df) == 0:
                entry["columns_seen"] = cols[:60]
            df.to_parquet(folder / f"{table}.parquet")
            man["tables"][table] = entry
            _write_manifest(folder, man)
            time.sleep(sleep)
        if halted or budget:
            break
    summary = {"at": _now(), "requests": sent, "halted": halted, "stopped_by_budget": budget, "remaining": len(pending(out))}
    if older:
        summary["older_remaining"] = len(pending_old(out))
    if halted:
        summary["next_try_not_before"] = datetime.fromtimestamp(time.time() + halted["wait_hours"] * 3600, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    Path(root).mkdir(parents=True, exist_ok=True)
    (root / STATE).write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    return summary


def digest(out: Path) -> dict:
    """Okuma: sağlık için sezon başına özet. Klasör OLUŞTURMAZ."""
    rows = []
    for s in seasons():
        man = read_manifest(out, s)
        tabs = man.get("tables") or {}
        by = {"ok": 0, "empty": 0, "error": 0}
        empties, missing = [], {}
        for t, e in tabs.items():
            by[e.get("status", "error")] = by.get(e.get("status", "error"), 0) + 1
            if e.get("status") == "empty":
                empties.append(t)
            if e.get("missing_columns"):
                missing[t] = e["missing_columns"]
        rows.append({"season": s, "tables_ok": by["ok"], "tables_empty": by["empty"], "tables_error": by["error"], "of": len(TABLE_NAMES),
                     "complete": all(table_done(out, s, t, man) for t in TABLE_NAMES), "empty_tables": empties, "missing_columns": missing})
    return {"seasons": rows, "requests_total": requests_total(), "requests_done": sum(r["tables_ok"] + r["tables_empty"] for r in rows),
            "last_run": _read_json(Path(out) / FOLDER / STATE) or None}


def digest_old(out: Path) -> dict:
    """Eski sezonlar (1996-97…2012-13) özeti; klasör OLUŞTURMAZ. Kısa: sezon başına yalnız tamam/boş/eksik kolon."""
    rows = []
    for s_ in old_seasons():
        man = read_manifest(out, s_)
        tabs = man.get("tables") or {}
        rows.append({"season": s_, "ok": sum(1 for e in tabs.values() if e.get("status") == "ok"), "empty": sorted(t for t, e in tabs.items() if e.get("status") == "empty"),
                     "error": sorted(t for t, e in tabs.items() if e.get("status") == "error"), "missing_columns": {t: e["missing_columns"] for t, e in tabs.items() if e.get("missing_columns")},
                     "complete": all(table_done(out, s_, t, man) for t in OLD_TABLE_NAMES)})
    done = sum(r["ok"] + len(r["empty"]) for r in rows)
    return {"seasons": rows, "tables_per_season": len(OLD_TABLES), "requests_total": old_requests_total(), "requests_done": done, "complete": all(r["complete"] for r in rows)}


def waiting_until(out: Path) -> str | None:
    """Son tur hata verdiyse yeniden denenmeden önce beklenen en erken an (ISO) ya da None."""
    st = _read_json(Path(out) / FOLDER / STATE)
    nb = st.get("next_try_not_before")
    if not nb or not st.get("halted"):
        return None
    return nb if nb > _now() else None
