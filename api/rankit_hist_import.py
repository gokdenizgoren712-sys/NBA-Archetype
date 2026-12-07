"""Tarihsel NBA maçlarını (1983-84 → 2024-25, normal sezon) RankIt kataloğuna toplu aktarır.

Neden: Throwback Thursday için kimse maçı elle eklemesin; veri zaten
data/nba_hist_games.parquet içinde (47.882 maç, ev sahibi satırı).

Kurallar
--------
* provider='nba_hist', provider_match_id=GAME_ID. İdempotent: aynı satır
  ON CONFLICT ile güncellenir, kopya oluşmaz.
* date_only=1, starts_at = GAME_DATE öğlen UTC (63d1c07'deki kural): saat bilinmiyor,
  arayüz yalnız arenanın gününü yazar.
* Katalog senkronunun (provider='nba', aynı GAME_ID) zaten yazdığı maç ATLANIR;
  ayrıca aynı yarışma+takımlar+gün(±1) varsa da atlanır. Aynı maç iki kez görünmez.
* Takım: bugünkü 30 takım mevcut satırlara eşlenir (Sofascore/nba_api adıyla,
  yeni satır açılmaz). Adı/kısaltması değişmiş dönemler (Seattle SuperSonics...)
  ayrı satır olur ve franchise_id ile bugünkü takıma bağlanır.
* POTM: box score yok. Sezon kadrosu (GP/MIN eşikli) `rankit_season_rosters`'a
  yazılır; maç başına ~24 satır yerine sezon başına. Oyuncu satırları takımsız
  (team_id NULL) açılır: takım sayfasının "players" listesini emekli oyuncularla
  doldurmasın.
* Playoff: data/nba_hist_playoffs.parquet (aynı şema, GAME_ID 004...) varsa stage='Playoffs'
  ile aynı yoldan girer; dosya yoksa sessizce atlanır. Hunt/sezon sayaçları stage'e göre
  yalnız 'Regular Season'ı sayar, playoff maçları sezon maç sayısını bozmaz.
* Sezon başına tek transaction (yazma kilidi kısa kalır). Çağıran arka planda koşar.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import pandas as pd

from .db import get_conn
from .rankit_colors import club_color

ROOT = Path(__file__).resolve().parent.parent
GAMES_FILE = ROOT / "data" / "nba_hist_games.parquet"
PLAYOFFS_FILE = ROOT / "data" / "nba_hist_playoffs.parquet"   # aynı şema; yoksa sessizce atlanır
ROSTER_FILE = ROOT / "data" / "historical__labeled.parquet"
PROVIDER = "nba_hist"
JOB = "rankit_hist_import"
SPORT = "Basketball"
MIN_GP, MIN_MIN = 10, 8.0          # sezon kadrosu: gürültüyü (3 maç oynayanları) at

# Bugünkü takımlar: kısaltma -> nba_api / katalog senkronundaki tam ad.
CURRENT = {
    "ATL": "Atlanta Hawks", "BOS": "Boston Celtics", "BKN": "Brooklyn Nets", "CHA": "Charlotte Hornets",
    "CHI": "Chicago Bulls", "CLE": "Cleveland Cavaliers", "DAL": "Dallas Mavericks", "DEN": "Denver Nuggets",
    "DET": "Detroit Pistons", "GSW": "Golden State Warriors", "HOU": "Houston Rockets", "IND": "Indiana Pacers",
    "LAC": "Los Angeles Clippers", "LAL": "Los Angeles Lakers", "MEM": "Memphis Grizzlies", "MIA": "Miami Heat",
    "MIL": "Milwaukee Bucks", "MIN": "Minnesota Timberwolves", "NOP": "New Orleans Pelicans",
    "NYK": "New York Knicks", "OKC": "Oklahoma City Thunder", "ORL": "Orlando Magic",
    "PHI": "Philadelphia 76ers", "PHX": "Phoenix Suns", "POR": "Portland Trail Blazers",
    "SAC": "Sacramento Kings", "SAS": "San Antonio Spurs", "TOR": "Toronto Raptors",
    "UTA": "Utah Jazz", "WAS": "Washington Wizards",
}
# Eş kısaltmalar (aynı takım).
ALIAS = {"PHO": "PHX", "WSB": "WAS"}
# Dönemin adı: kısaltma -> (ad, kısa, bugünkü franchise kısaltması, son sezon başlangıç yılı ya da None=hep)
# "son": bu yıl DAHİL değil; ör. CHA 2014'ten önce Bobcats. Sıra önemli: ilk uyan kazanır.
ERAS = {
    "KCK": [("Kansas City Kings", "KCK", "SAC", None)],
    "SDC": [("San Diego Clippers", "SDC", "LAC", None)],
    "SEA": [("Seattle SuperSonics", "SEA", "OKC", None)],
    "NJN": [("New Jersey Nets", "NJN", "BKN", None)],
    "VAN": [("Vancouver Grizzlies", "VAN", "MEM", None)],
    "CHH": [("Charlotte Hornets (1988–2002)", "CHH", "CHA", None)],
    "NOH": [("New Orleans Hornets", "NOH", "NOP", None)],
    "NOK": [("New Orleans/Oklahoma City Hornets", "NOK", "NOP", None)],
    "CHA": [("Charlotte Bobcats", "CHA", "CHA", 2014)],
    "WAS": [("Washington Bullets", "WSB", "WAS", 1997)],
}


def start_year(season: str) -> int:
    return int(season[:4])


def resolve_abbr(abbr: str, season: str) -> tuple[str, str, str]:
    """(ad, kısa, bugünkü franchise kısaltması) — o sezonda bu kısaltmanın adı."""
    abbr = ALIAS.get(abbr, abbr)
    for name, short, franchise, before in ERAS.get(abbr, ()):
        if before is None or start_year(season) < before:
            return name, short, franchise
    if abbr not in CURRENT:
        raise KeyError(f"Unknown NBA abbreviation: {abbr}")
    return CURRENT[abbr], abbr, abbr


class TeamBook:
    """(ad) -> takım kimliği. Bugünkü takımlar önce var olan satıra eşlenir."""

    def __init__(self, conn):
        self.conn = conn
        self.by_name = {r["name"]: r["id"] for r in conn.execute(
            "SELECT id,name FROM rankit_teams WHERE sport=?", (SPORT,))}

    def current(self, abbr: str) -> int:
        name = CURRENT[abbr]
        if name not in self.by_name:
            cur = self.conn.execute(
                "INSERT INTO rankit_teams(sport,name,short_name,color,country) VALUES(?,?,?,?,'USA')",
                (SPORT, name, abbr, club_color(name)))
            self.by_name[name] = int(cur.lastrowid)
        return self.by_name[name]

    def get(self, abbr: str, season: str) -> int:
        name, short, franchise = resolve_abbr(abbr, season)
        home = self.current(franchise)
        if name == CURRENT.get(franchise):
            return home
        if name not in self.by_name:
            cur = self.conn.execute(
                "INSERT INTO rankit_teams(sport,name,short_name,color,country,franchise_id) VALUES(?,?,?,?,'USA',?)",
                (SPORT, name, short, club_color(CURRENT[franchise]), home))
            self.by_name[name] = int(cur.lastrowid)
        return self.by_name[name]


def _competition(conn, season: str) -> int:
    conn.execute("INSERT OR IGNORE INTO rankit_competitions(sport,name,country,season) VALUES(?,?,?,?)",
                 (SPORT, "NBA", "USA", season))
    return int(conn.execute("SELECT id FROM rankit_competitions WHERE sport=? AND name='NBA' AND season=?",
                            (SPORT, season)).fetchone()["id"])


def _existing_keys(conn, comp_id: int) -> tuple[set, set]:
    """Katalogun (provider<>nba_hist) o sezon için zaten yazdığı maçlar: kimlikler ve
    (ev, deplasman, gün) anahtarları."""
    ids, keys = set(), set()
    for r in conn.execute("""SELECT provider,provider_match_id,home_team_id,away_team_id,substr(starts_at,1,10) d
                             FROM rankit_matches WHERE competition_id=? AND provider<>?""", (comp_id, PROVIDER)):
        if r["provider"] == "nba":
            ids.add(r["provider_match_id"])
        keys.add((r["home_team_id"], r["away_team_id"], r["d"]))
    return ids, keys


def _near(keys: set, home: int, away: int, day: str) -> bool:
    if not keys:
        return False
    d = pd.Timestamp(day)
    return any((home, away, (d + pd.Timedelta(days=o)).strftime("%Y-%m-%d")) in keys for o in (-1, 0, 1))


def import_season(conn, season: str, games: pd.DataFrame, roster: Optional[pd.DataFrame] = None,
                  stage: str = "Regular Season") -> dict:
    teams = TeamBook(conn)
    comp_id = _competition(conn, season)
    ids, keys = _existing_keys(conn, comp_id)
    rows, skipped = [], 0
    for g in games.itertuples(index=False):
        gid = str(g.GAME_ID)
        home, away = teams.get(g.TEAM_ABBREVIATION, season), teams.get(g.OPP_ABBREVIATION, season)
        if gid in ids or _near(keys, home, away, str(g.GAME_DATE)):
            skipped += 1
            continue
        rows.append((SPORT, comp_id, season, f"{g.GAME_DATE}T12:00:00Z", "finished", home, away,
                     int(g.PTS), int(g.OPP_PTS), PROVIDER, gid, stage))
    conn.executemany(
        """INSERT INTO rankit_matches(sport,competition_id,season,starts_at,status,home_team_id,away_team_id,
              home_score,away_score,editorial,summary,cover_variant,provider,provider_match_id,stage,date_only)
           VALUES(?,?,?,?,?,?,?,?,?,0,'','crests',?,?,?,1)
           ON CONFLICT(provider,provider_match_id) DO UPDATE SET
              starts_at=excluded.starts_at,status=excluded.status,home_score=excluded.home_score,
              away_score=excluded.away_score,home_team_id=excluded.home_team_id,
              away_team_id=excluded.away_team_id,competition_id=excluded.competition_id,
              season=excluded.season,stage=excluded.stage,date_only=1""", rows)
    linked = _import_roster(conn, teams, season, roster) if roster is not None else 0
    return {"matches": len(rows), "skipped": skipped, "roster": linked}


def _import_roster(conn, teams: TeamBook, season: str, roster: pd.DataFrame) -> int:
    sel = roster[(roster["GP"] >= MIN_GP) & (roster["MIN"] >= MIN_MIN)]
    players = {r["name"]: r["id"] for r in conn.execute("SELECT id,name FROM rankit_players WHERE sport=?", (SPORT,))}
    links = set()
    for r in sel.itertuples(index=False):
        abbr = str(r.TEAM_ABBREVIATION)
        name = str(r.PLAYER_NAME).strip()
        if not name or (ALIAS.get(abbr, abbr) not in CURRENT and abbr not in ERAS):
            continue                                   # 2TM/3TM toplam satırları
        if name not in players:
            cur = conn.execute("INSERT OR IGNORE INTO rankit_players(sport,team_id,name) VALUES(?,NULL,?)", (SPORT, name))
            players[name] = int(cur.lastrowid) if cur.lastrowid else int(conn.execute(
                "SELECT id FROM rankit_players WHERE sport=? AND name=?", (SPORT, name)).fetchone()["id"])
        links.add((season, teams.get(abbr, season), players[name]))
    conn.executemany("INSERT OR IGNORE INTO rankit_season_rosters(season,team_id,player_id) VALUES(?,?,?)", sorted(links))
    return len(links)


def run_import(games_file: Path = GAMES_FILE, roster_file: Path = ROSTER_FILE,
               seasons: Optional[list[str]] = None, playoffs_file: Optional[Path] = PLAYOFFS_FILE) -> dict:
    """Normal sezon + (dosya varsa) playoff. Sezon başına ayrı transaction."""
    roster = pd.read_parquet(roster_file, columns=["PLAYER_NAME", "TEAM_ABBREVIATION", "SEASON", "GP", "MIN"]) \
        if Path(roster_file).exists() else None
    total = {"matches": 0, "skipped": 0, "roster": 0, "seasons": 0}
    passes = [(games_file, "Regular Season", True)]
    if playoffs_file and Path(playoffs_file).exists():
        passes.append((playoffs_file, "Playoffs", False))
    for path, stage, with_roster in passes:
        games = pd.read_parquet(path)
        for season in sorted(games["SEASON"].unique()):
            if seasons and season not in seasons:
                continue
            part = roster[roster["SEASON"] == season] if (roster is not None and with_roster) else None
            with get_conn() as conn:
                res = import_season(conn, season, games[games["SEASON"] == season], part, stage)
            for k, v in res.items():
                total[k] += v
            total["seasons"] += with_roster and 1 or 0
    return total


def signature() -> str:
    parts = []
    for f in (GAMES_FILE, PLAYOFFS_FILE):
        if f.exists():
            st = f.stat()
            parts.append(f"{st.st_size}.{int(st.st_mtime)}")
    return ":".join(parts) + ":v2"


def _job(sig: str) -> str:
    # İmza job adında: last_success gerçek bir zaman damgası kalır (sync-health okur).
    return f"{JOB}:{sig}"


def run_if_needed(force: bool = False) -> dict:
    """Başlangıçta / admin tetikleyicisinden: veri dosyası değişmediyse hiçbir şey yapma."""
    if not GAMES_FILE.exists():
        return {"skipped": "no data file"}
    job = _job(signature())
    with get_conn() as conn:
        done = conn.execute("SELECT last_success FROM rankit_sync_state WHERE job_name=?", (job,)).fetchone()
        if done and done["last_success"] and not force:
            return {"skipped": "already imported"}
        conn.execute("""INSERT INTO rankit_sync_state(job_name,last_attempt) VALUES(?,datetime('now'))
                        ON CONFLICT(job_name) DO UPDATE SET last_attempt=datetime('now')""", (job,))
    try:
        result = run_import()
    except Exception as exc:  # noqa: BLE001
        logging.exception("History import failed")
        with get_conn() as conn:
            conn.execute("UPDATE rankit_sync_state SET last_error=? WHERE job_name=?", (str(exc)[:300], job))
        raise
    with get_conn() as conn:
        conn.execute("""UPDATE rankit_sync_state SET last_success=datetime('now'),last_error=NULL,updated_matches=?
                        WHERE job_name=?""", (result["matches"], job))
    return result


def start_hist_import() -> None:
    """Sunucu açılışında arka planda, bir kez (veri dosyası değişmedikçe tekrar etmez).
    Startup'ı bloklamaz; RANKIT_BACKGROUND_JOBS=0 kapatır (testler)."""
    import threading
    from .rankit_live_sync import background_jobs_enabled
    if not background_jobs_enabled():
        return

    def worker():
        try:
            logging.warning("HISTORY IMPORT (startup): %s", run_if_needed())
        except Exception as exc:  # noqa: BLE001
            logging.error("History import (startup) failed: %s", exc)

    threading.Thread(target=worker, name="rankit-hist-import-startup", daemon=True).start()
