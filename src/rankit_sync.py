"""RankIt yerel katalog senkronizasyonu.

NBA maclarini NBA Stats (nba_api), Avrupa'nin bes buyuk ligini FotMob lig
ucundan alir. Tamamlanmis sezonda kadrolar Primary Arch oyuncu parquet'inden
kurulur. Yeni sezon parquet'i henuz yoksa fikstur yine eklenir; eslesen takimlar
icin son mevcut sezon kadrosu kullanilir.

Calistirma:
    python src/rankit_sync.py --season 2025-26
    python src/rankit_sync.py --season 2026-27
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
import time
from urllib.request import Request, urlopen
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from api.db import get_conn, init_db  # noqa: E402


# Lig listesi tek kaynaktan: api/rankit_competitions.py.
from api import rankit_competitions as rc  # noqa: E402

FOOTBALL_LEAGUES = rc.football_leagues()

NBA_COLORS = {
    "ATL":"#E03A3E","BOS":"#007A33","BKN":"#000000","CHA":"#1D1160","CHI":"#CE1141",
    "CLE":"#860038","DAL":"#00538C","DEN":"#0E2240","DET":"#C8102E","GSW":"#1D428A",
    "HOU":"#CE1141","IND":"#002D62","LAC":"#C8102E","LAL":"#552583","MEM":"#5D76A9",
    "MIA":"#98002E","MIL":"#00471B","MIN":"#0C2340","NOP":"#0C2340","NYK":"#F58426",
    "OKC":"#007AC1","ORL":"#0077C0","PHI":"#006BB6","PHX":"#1D1160","POR":"#E03A3E",
    "SAC":"#5A2D81","SAS":"#C4CED4","TOR":"#CE1141","UTA":"#002B5C","WAS":"#002B5C",
}


# Bir maçı "kullanıcı içeriği taşıyor" yapan her şey. Bu id'lerin hiçbiri
# katalog temizliğinde silinemez (hepsi rankit_matches'e ON DELETE CASCADE ile
# bağlı; maçı silmek içeriği de siler).
#
# rankit_match_players ve rankit_broadcasts BİLEREK dışarıda: ilki sistemin
# kendi ürettiği kadro bağı, ikincisi editoryal yayın kaydı — ikisi de maçla
# birlikte gitmeli. rankit_favorites gerçek bir yabancı anahtar değil
# (target_id polimorfik), o yüzden cascade olmaz ama öksüz kalır; onu da
# koruma listesine alıyoruz.
USER_CONTENT_MATCH_IDS = """
    SELECT match_id FROM rankit_diary_entries
    UNION SELECT match_id FROM rankit_potm_votes
    UNION SELECT match_id FROM rankit_respect_votes
    UNION SELECT match_id FROM rankit_watchlist
    UNION SELECT match_id FROM rankit_collection_items
    UNION SELECT match_id FROM rankit_list_items
    UNION SELECT match_id FROM rankit_watchalong_messages
    UNION SELECT target_id FROM rankit_favorites WHERE target_type='match'
"""


# Yer tutucu kulup rengi: palet ve secim TEK yerde (api/rankit_colors.py).
# Sahibin karari (2026-09-21): 12 renkli palet, ileride duzenlenecek.
from api.rankit_colors import CLUB_PALETTE, club_color as _color  # noqa: E402,F401


def _team_key(name: str) -> str:
    value = re.sub(r"[^a-z0-9 ]", "", str(name).lower().replace("&", "and"))
    aliases = {"man utd":"manchester united", "man city":"manchester city", "nottm forest":"nottingham forest",
               "wolves":"wolverhampton wanderers", "brighton":"brighton and hove albion", "bournemouth":"afc bournemouth"}
    return aliases.get(value.strip(), value.strip())


def _match_team_name(raw: str, fixture_names: list[str]) -> str | None:
    wanted = _team_key(raw)
    keyed = {_team_key(name): name for name in fixture_names}
    if wanted in keyed:
        return keyed[wanted]
    hit = difflib.get_close_matches(wanted, list(keyed), n=1, cutoff=.58)
    return keyed[hit[0]] if hit else None


def _short_label(raw: str | None, fallback: str, limit: int = 16) -> str:
    """short_name generation. A provider-supplied short label is used as-is —
    that's their editorial call. When none exists, the old fallback was
    `fallback[:limit]`, which cuts mid-word: "Crystal Palace" -> "Crystal
    Pala", "FC Milsami Orhei" -> "FC Milsami O", "Real Sociedad" -> "Real
    Socieda". None of those overflow their card column, so the CSS ellipsis
    meant to catch long names never engages — the mangled form ships as-is
    and reads as a data glitch, not an abbreviation (confirmed live: 5 of 10
    sampled Discover cards had a word-mangled short_name, 0 had a CSS-level
    overflow). Cutting on the last word boundary inside the limit means
    whatever a card shows is always a real word or phrase; a name still too
    long for its column is still truncated, but by the single, visible
    ellipsis in .ri-score-band's CSS, not silently in the data.
    """
    raw = (raw or "").strip()
    if raw:
        return raw
    full = (fallback or "").strip()
    if len(full) <= limit:
        return full
    cut = full[:limit]
    boundary = cut.rfind(" ")
    return cut[:boundary] if boundary > limit * 0.4 else cut


def _competition(conn, sport: str, name: str, country: str, season: str) -> int:
    conn.execute("INSERT OR IGNORE INTO rankit_competitions(sport,name,country,season) VALUES(?,?,?,?)", (sport, name, country, season))
    return conn.execute("SELECT id FROM rankit_competitions WHERE sport=? AND name=? AND season=?", (sport, name, season)).fetchone()["id"]


def _team(conn, sport: str, name: str, short: str, color: str, country: str | None) -> int:
    conn.execute("""INSERT INTO rankit_teams(sport,name,short_name,color,country) VALUES(?,?,?,?,?)
        ON CONFLICT(sport,name) DO UPDATE SET short_name=excluded.short_name,color=excluded.color,country=excluded.country""",
        (sport, name, short, color, country))
    return conn.execute("SELECT id FROM rankit_teams WHERE sport=? AND name=?", (sport, name)).fetchone()["id"]


def _team_logo(conn, team_id: int, logo_url: str, source: str) -> None:
    conn.execute("""INSERT INTO rankit_team_logos(team_id,logo_url,source,updated_at)
        VALUES(?,?,?,datetime('now'))
        ON CONFLICT(team_id) DO UPDATE SET
          logo_url=excluded.logo_url,source=excluded.source,updated_at=datetime('now')""",
        (team_id, logo_url, source))


def _match(conn, *, provider: str, external_id: str, sport: str, comp_id: int, season: str,
           starts_at: str, status: str, home_id: int, away_id: int, home_score, away_score,
           stage: str | None = None) -> int:
    conn.execute("""INSERT INTO rankit_matches
        (sport,competition_id,season,starts_at,status,home_team_id,away_team_id,home_score,away_score,
         editorial,summary,cover_variant,provider,provider_match_id,stage)
        VALUES(?,?,?,?,?,?,?,?,?,0,'','crests',?,?,?)
        ON CONFLICT(provider,provider_match_id) DO UPDATE SET
          starts_at=excluded.starts_at,status=excluded.status,home_score=excluded.home_score,
          away_score=excluded.away_score,home_team_id=excluded.home_team_id,away_team_id=excluded.away_team_id,
          competition_id=excluded.competition_id,season=excluded.season,stage=excluded.stage""",
        (sport, comp_id, season, starts_at, status, home_id, away_id, home_score, away_score,
         provider, str(external_id), stage))
    return conn.execute("SELECT id FROM rankit_matches WHERE provider=? AND provider_match_id=?", (provider, str(external_id))).fetchone()["id"]


def _player(conn, sport: str, team_id: int, external_id, name: str) -> int:
    conn.execute("""INSERT INTO rankit_players(sport,team_id,name) VALUES(?,?,?)
        ON CONFLICT(sport,name) DO UPDATE SET team_id=excluded.team_id""", (sport, team_id, name))
    return conn.execute("SELECT id FROM rankit_players WHERE sport=? AND name=?", (sport, name)).fetchone()["id"]


def _previous_season(season: str) -> str:
    start = int(season.split("-")[0]) - 1
    return f"{start}-{str(start + 1)[-2:]}"


def _season_player_file(season: str) -> Path | None:
    exact = ROOT / "data" / f"{season}__player_scores.parquet"
    fallback = ROOT / "data" / f"{_previous_season(season)}__player_scores.parquet"
    return exact if exact.exists() else fallback if fallback.exists() else None


def _fotmob_stage(item: dict, mode: str) -> str:
    """FotMob tur kodunu kullanıcıya dönük sabit bir aşama adına çevir."""
    round_code = str(item.get("round") or "")
    round_name = str(item.get("roundName") or "")
    if mode == "qualifying":
        return {"1": "First qualifying round", "2": "Second qualifying round",
                "3": "Third qualifying round", "final": "Play-off round"}.get(round_code, round_name or "Qualifying")
    if mode == "cup":
        return round_name or {"1": "First round", "2": "Second round", "3": "Third round",
                              "1/8": "Round of 16", "1/4": "Quarter-finals",
                              "1/2": "Semi-finals", "final": "Final"}.get(round_code, "Cup tie")
    if mode == "league":
        return f"Matchday {round_code}" if round_code.isdigit() else round_name
    return {"playoff": "Knockout phase play-offs", "1/8": "Round of 16",
            "1/4": "Quarter-finals", "1/2": "Semi-finals", "final": "Final"}.get(
                round_code, f"League phase · Matchday {round_code}" if round_code.isdigit() else round_name)


def _fixture_in_season(item: dict, start_year: int) -> bool:
    """Sağlayıcı geçersiz gelecek sezonu sessizce eski sezona düşürürse engelle."""
    utc_time = str((item.get("status") or {}).get("utcTime") or "")
    date_part = utc_time[:10]
    return f"{start_year}-07-01" <= date_part < f"{start_year + 1}-07-01"


def _euroleague_payload(season: str, code: str = "E") -> list[dict]:
    start = int(season.split("-")[0])
    url = f"https://api-live.euroleague.net/v2/competitions/{code}/seasons/{code}{start}/games"
    request = Request(url, headers={"User-Agent": "PrimaryArch-RankIt/0.4"})
    with urlopen(request, timeout=30) as response:
        return (json.load(response) or {}).get("data") or []


def _euroleague_stage(item: dict, fallback: str = "EuroLeague") -> str:
    phase = str((item.get("phaseType") or {}).get("name") or "").strip().title()
    group = str((item.get("group") or {}).get("rawName") or "").strip().title()
    round_name = str(item.get("roundName") or "").strip()
    if phase == "Regular Season":
        return round_name or "Regular Season"
    return " · ".join(part for part in (phase, group) if part) or round_name or fallback


def sync_eurocup(season: str) -> dict:
    return sync_euroleague(season, "U")


def sync_euroleague(season: str, code: str = "E") -> dict:
    """Resmi EuroLeague canlı feed'ini ortak RankIt maç şemasına aktar.

    Aynı uç EuroCup'ı da veriyor (yarışma kodu "U"). EuroCup maçları ayrı
    sağlayıcı adıyla ("eurocup") yazılır: iki yarışmanın maç kimlikleri
    çakışmasın ve canlı güncelleyici hangi kodla soracağını bilsin."""
    comp = next(c for c in rc.COMPETITIONS if c.provider in ("euroleague", "eurocup") and c.source == code)
    games = _euroleague_payload(season, code)
    if not games:
        return {"matches": 0, "players": 0, "links": 0}
    player_path = ROOT / "data" / f"euroleague__{season}__player_scores.parquet"
    if not player_path.exists():
        player_path = ROOT / "data" / f"euroleague__{_previous_season(season)}__player_scores.parquet"
    if code != "E":
        player_path = Path("/nonexistent")     # oyuncu parquet'i yalnız EuroLeague için
    players = pd.read_parquet(player_path) if player_path.exists() else pd.DataFrame(
        columns=["PLAYER_ID", "PLAYER_NAME", "TEAM_ABBREVIATION"])
    linked = 0
    with get_conn() as conn:
        comp_id = _competition(conn, "Basketball", comp.name, "Europe", season)
        team_ids: dict[str, int] = {}
        for game in games:
            for side_key in ("local", "road"):
                club = (game.get(side_key) or {}).get("club") or {}
                code, name = str(club.get("code") or ""), str(club.get("name") or "")
                if not code or not name or code in team_ids:
                    continue
                team_ids[code] = _team(conn, "Basketball", name,
                                       _short_label(club.get("abbreviatedName"), code), _color(name), "Europe")
                crest = ((club.get("images") or {}).get("crest") or "").strip()
                if crest:
                    _team_logo(conn, team_ids[code], crest, "euroleague")
        rosters: dict[str, list[int]] = {}
        required = ["PLAYER_ID", "PLAYER_NAME", "TEAM_ABBREVIATION"]
        for row in players[required].dropna().drop_duplicates("PLAYER_ID").itertuples(index=False):
            code = str(row.TEAM_ABBREVIATION)
            if code not in team_ids:
                continue
            pid = _player(conn, "Basketball", team_ids[code], row.PLAYER_ID, row.PLAYER_NAME)
            rosters.setdefault(code, []).append(pid)
        for game in games:
            home, away = game.get("local") or {}, game.get("road") or {}
            home_code = str((home.get("club") or {}).get("code") or "")
            away_code = str((away.get("club") or {}).get("code") or "")
            if home_code not in team_ids or away_code not in team_ids:
                continue
            game_status = str(game.get("gameStatus") or "").lower()
            played = bool(game.get("played"))
            status = "finished" if played else "live" if game_status in {"live", "playing", "in progress", "started"} else "upcoming"
            mid = _match(conn, provider=comp.provider, external_id=game.get("identifier") or game.get("id"),
                         sport="Basketball", comp_id=comp_id, season=season,
                         starts_at=str(game.get("utcDate") or game.get("date") or ""), status=status,
                         home_id=team_ids[home_code], away_id=team_ids[away_code],
                         home_score=int(home.get("score") or 0) if played or status == "live" else None,
                         away_score=int(away.get("score") or 0) if played or status == "live" else None,
                         stage=_euroleague_stage(game, comp.name))
            for code in (home_code, away_code):
                for pid in rosters.get(code, []):
                    conn.execute("INSERT OR IGNORE INTO rankit_match_players(match_id,player_id,team_id) VALUES(?,?,?)",
                                 (mid, pid, team_ids[code]))
                    linked += 1
    return {"matches": len(games), "players": sum(map(len, rosters.values())), "links": linked}


def _nba_schedule_v2(season: str) -> pd.DataFrame:
    """Gelecek maclari da veren NBA ScheduleLeagueV2'yi ortak semaya cevir."""
    from nba_api.stats.endpoints import ScheduleLeagueV2

    raw = ScheduleLeagueV2(season=season, timeout=45).get_data_frames()[0]
    if raw.empty:
        return raw
    raw = raw[raw["gameLabel"].fillna("").str.lower() != "preseason"].copy()
    # NBA Cup eleme slotlarinda takimlar grup asamasi bitene kadar null gelir.
    # Bunlari uydurmak yerine sonraki idempotent senkronizasyona birak.
    raw = raw.dropna(subset=["homeTeam_teamTricode", "awayTeam_teamTricode"])
    label = raw.get("gameLabel", pd.Series("", index=raw.index)).fillna("").astype(str).str.strip()
    sub = raw.get("gameSubLabel", pd.Series("", index=raw.index)).fillna("").astype(str).str.strip()
    return pd.DataFrame({
        "STAGE": [nba_stage(a, b) for a, b in zip(label, sub)],
        "GAME_ID": raw["gameId"].astype(str),
        "GAME_DATE_TIME": raw["gameDateTimeUTC"],
        "HOME_ABBREVIATION": raw["homeTeam_teamTricode"],
        "AWAY_ABBREVIATION": raw["awayTeam_teamTricode"],
        "GAME_STATUS": raw["gameStatus"],
        "HOME_PTS": pd.to_numeric(raw["homeTeam_score"], errors="coerce"),
        "AWAY_PTS": pd.to_numeric(raw["awayTeam_score"], errors="coerce"),
    })


def nba_stage(label: str, sub_label: str = "") -> str:
    """ScheduleLeagueV2 gameLabel/gameSubLabel -> aşama. Etiketsiz maç normal
    sezon. NBA Cup grup maçları da normal sezonun parçası, ama aşamada görünür
    (Hunt'ın 82 maç kuralı "Regular Season%" ile süzer)."""
    label, sub_label = (label or "").strip(), (sub_label or "").strip()
    if not label:
        return "Regular Season"
    if "cup" in label.lower() and "final" not in f"{label} {sub_label}".lower():
        return f"Regular Season · {label}"
    return " · ".join(part for part in (label, sub_label) if part)


def _cache_is_fresh(path: Path, max_age_hours: float | None) -> bool:
    """max_age_hours None ise cache süresiz geçerli (eski davranış).

    Zamanlanmış sync için bu şart: cache dosyası bir kez oluştuktan sonra
    sağlayıcıya bir daha gidilmiyordu, dolayısıyla skorlar hiç güncellenmiyor
    ve upcoming→live→finished geçişi hiç olmuyordu. 6 saatte bir koşan bir job
    NBA tarafında hiçbir şey değiştirmezdi.
    """
    if not path.exists():
        return False
    if max_age_hours is None:
        return True
    age_h = (time.time() - path.stat().st_mtime) / 3600
    return age_h < max_age_hours


def sync_nba(season: str, max_age_hours: float | None = None) -> dict:
    from nba_api.stats.static import teams as nba_teams
    from fetch_schedules import fetch_season_schedule

    stale = False   # True: saglayici bos dondu, elimizdeki bayat cache kullanildi

    legacy_cache = ROOT / "data" / f"{season}__schedule.parquet"
    fixture_cache = ROOT / "data" / f"{season}__rankit_schedule.parquet"
    if _cache_is_fresh(legacy_cache, max_age_hours):
        legacy = pd.read_parquet(legacy_cache)
        schedule = (legacy.sort_values("IS_HOME", ascending=False).drop_duplicates("GAME_ID")
                    .rename(columns={"TEAM_ABBREVIATION":"HOME_ABBREVIATION", "OPP_ABBREVIATION":"AWAY_ABBREVIATION",
                                     "PTS":"HOME_PTS", "OPP_PTS":"AWAY_PTS"}))
        schedule["GAME_DATE_TIME"] = schedule["GAME_DATE"].astype(str) + "T00:00:00Z"
        schedule["GAME_STATUS"] = schedule["WL"].notna().map({True: 3, False: 1})
    elif _cache_is_fresh(fixture_cache, max_age_hours):
        schedule = pd.read_parquet(fixture_cache)
    else:
        schedule = _nba_schedule_v2(season)
        if schedule.empty:
            legacy = fetch_season_schedule(season)
            if legacy.empty:
                # Sağlayıcı boş döndü. Bayat da olsa elimizdeki cache hiç
                # veriden iyidir — katalogu boşaltmak yerine ona düşüyoruz.
                if fixture_cache.exists():
                    stale = True
                    schedule = pd.read_parquet(fixture_cache)
                else:
                    return {"matches": 0, "players": 0, "links": 0}
            schedule = (legacy.sort_values("IS_HOME", ascending=False).drop_duplicates("GAME_ID")
                        .rename(columns={"TEAM_ABBREVIATION":"HOME_ABBREVIATION", "OPP_ABBREVIATION":"AWAY_ABBREVIATION",
                                         "PTS":"HOME_PTS", "OPP_PTS":"AWAY_PTS"}))
            schedule["GAME_DATE_TIME"] = schedule["GAME_DATE"].astype(str) + "T00:00:00Z"
            schedule["GAME_STATUS"] = schedule["WL"].notna().map({True: 3, False: 1})
        schedule.to_parquet(fixture_cache, index=False)
    schedule = schedule.dropna(subset=["HOME_ABBREVIATION", "AWAY_ABBREVIATION"])
    player_file = _season_player_file(season)
    players = pd.read_parquet(player_file) if player_file else pd.DataFrame(columns=["PLAYER_ID","PLAYER_NAME","TEAM_ABBREVIATION"])
    meta = {t["abbreviation"]: t for t in nba_teams.get_teams()}
    home_games = schedule.drop_duplicates("GAME_ID").copy()
    linked = 0
    with get_conn() as conn:
        comp_id = _competition(conn, "Basketball", "NBA", "USA", season)
        team_ids = {}
        abbreviations = set(schedule["HOME_ABBREVIATION"]) | set(schedule["AWAY_ABBREVIATION"])
        for abbr in sorted(abbreviations):
            item = meta.get(abbr, {"full_name": abbr})
            team_ids[abbr] = _team(conn, "Basketball", item["full_name"], abbr, NBA_COLORS.get(abbr, _color(abbr)), "USA")
            if item.get("id"):
                _team_logo(conn, team_ids[abbr], f"https://cdn.nba.com/logos/nba/{item['id']}/primary/L/logo.svg", "nba")
        roster = {}
        for row in players[["PLAYER_ID", "PLAYER_NAME", "TEAM_ABBREVIATION"]].dropna().drop_duplicates("PLAYER_ID").itertuples(index=False):
            if row.TEAM_ABBREVIATION not in team_ids:
                continue
            pid = _player(conn, "Basketball", team_ids[row.TEAM_ABBREVIATION], row.PLAYER_ID, row.PLAYER_NAME)
            roster.setdefault(row.TEAM_ABBREVIATION, []).append(pid)
        for row in home_games.itertuples(index=False):
            mid = _match(conn, provider="nba", external_id=row.GAME_ID, sport="Basketball", comp_id=comp_id,
                         season=season, starts_at=row.GAME_DATE_TIME, status="finished" if int(row.GAME_STATUS) == 3 else "live" if int(row.GAME_STATUS) == 2 else "upcoming",
                         home_id=team_ids[row.HOME_ABBREVIATION], away_id=team_ids[row.AWAY_ABBREVIATION],
                         home_score=None if pd.isna(row.HOME_PTS) else int(row.HOME_PTS), away_score=None if pd.isna(row.AWAY_PTS) else int(row.AWAY_PTS),
                         stage=getattr(row, "STAGE", None) or "Regular Season")
            for abbr in (row.HOME_ABBREVIATION, row.AWAY_ABBREVIATION):
                for pid in roster.get(abbr, []):
                    conn.execute("INSERT OR IGNORE INTO rankit_match_players(match_id,player_id,team_id) VALUES(?,?,?)", (mid, pid, team_ids[abbr]))
                    linked += 1
    return {"matches": len(home_games), "players": sum(map(len, roster.values())),
            "links": linked, "stale": stale}


def sync_football(season: str) -> dict:
    import fetch_fotmob as ff

    start_year = int(season.split("-")[0])
    long_season = f"{start_year}-{start_year + 1}"
    fotmob_season = f"{start_year}/{start_year + 1}"
    total_matches = total_players = linked = total_pruned = 0
    mismatched: list[str] = []
    # Saglayici istekleri yazma islemi ACILMADAN once. Eskiden ff.api() bu
    # transaction'in icindeydi: ilk INSERT yazma kilidini aliyor ve 16 lig
    # istegi boyunca (403/429'da geri cekilmeyle dakikalarca) birakmiyordu --
    # o sirada kullanicinin puan kaydi "database is locked" ile duserdi.
    # Tek seferlik aktarimda gorunmuyordu; katalog artik periyodik
    # (api/rankit_catalog_sync.py). Test: test_rankit_catalog_refresh.py.
    payloads, empty = {}, []
    for slug, (league_id, _name, _country, _mode) in FOOTBALL_LEAGUES.items():
        payloads[slug] = ff.api(f"leagues?id={league_id}&season={fotmob_season.replace('/', '%2F')}") or {}
        if not payloads[slug]:
            empty.append((slug, getattr(ff, "last_status", None), getattr(ff, "last_page_status", None)))
    # Hiçbir ligden veri gelmediyse tur BAŞARILI sayılmasın: eskiden 0 maçla
    # ok=1 yazılıyor, sağlayıcının düştüğü sync-health'te görünmüyordu.
    if empty and len(empty) == len(payloads):
        codes = sorted({str(code) for _slug, code, _page in empty})
        pages = sorted({str(page) for _slug, _code, page in empty})
        # "page": 401'de denenen herkese açık sayfa yolunun sonucu (None = denenmedi)
        raise RuntimeError(f"FotMob returned no data for all {len(empty)} leagues "
                           f"(last response: {', '.join(codes)}; page: {', '.join(pages)})")
    with get_conn() as conn:
        for slug, (league_id, league_name, country, mode) in FOOTBALL_LEAGUES.items():
            payload = payloads[slug]
            # Ad doğrulaması: kimlik yanlışsa (ör. yeni eklenen bir kupa)
            # başka bir ligin maçları bu yarışmanın altına yazılmasın.
            expected = rc.BY_KEY.get(slug.removesuffix("-qualification"))
            provider_name = str((payload.get("details") or {}).get("name") or "")
            if payload and expected and provider_name and not rc.name_matches(expected, provider_name):
                mismatched.append(f"{slug}: FotMob id {league_id} is '{provider_name}'")
                continue
            comp_id = _competition(conn, "Football", league_name, country, season)
            parquet = ROOT / "data" / f"football__{slug}__{long_season}__fotmob.parquet"
            if not parquet.exists():
                previous = start_year - 1
                parquet = ROOT / "data" / f"football__{slug}__{previous}-{previous + 1}__fotmob.parquet"
            roster_df = pd.read_parquet(parquet) if parquet.exists() else pd.DataFrame(columns=["PLAYER_ID","PLAYER_NAME","TEAM"])
            roster_df = roster_df[["PLAYER_ID", "PLAYER_NAME", "TEAM"]].dropna().drop_duplicates("PLAYER_ID")
            payload = payloads[slug]
            fixtures = [item for item in ((payload.get("fixtures") or {}).get("allMatches") or [])
                        if _fixture_in_season(item, start_year)]
            if mode == "uefa":
                # Kura çekilmeden önce sağlayıcı aynı saate yüzlerce boş slot
                # döndürebiliyor; gerçek tur kodu oluşana kadar bunları alma.
                fixtures = [item for item in fixtures if _fotmob_stage(item, mode)]
            # Kura öncesi boş slotları temizle — AMA iki koşulla.
            #
            # (1) Sağlayıcı bize hiçbir fikstür vermediyse HİÇBİR ŞEY SİLME.
            #     Eskiden silme, ff.api() boş dönse bile çalışıyordu: sağlayıcı
            #     çöktüğünde satırlar gidiyor, yerine yenisi konmuyordu.
            # (2) Kullanıcı içeriği taşıyan maça DOKUNMA. rankit_diary_entries
            #     match_id'ye ON DELETE CASCADE ile bağlı; bir maçı silmek o
            #     maça yazılmış puanları, yorumları, yorum beğenilerini ve
            #     yorum cevaplarını da siliyor. Geri alma yok, silinen içerik
            #     geri gelmiyor. Katalog temizliği asla kullanıcının yazdığını
            #     silmemeli — böyle bir satır varsa maç kalır.
            if (country == "Europe" or mode == "cup") and fixtures:
                pruned = conn.execute(f"""DELETE FROM rankit_matches
                    WHERE provider='fotmob' AND competition_id=?
                      AND (substr(starts_at,1,10)<? OR substr(starts_at,1,10)>=?
                           OR stage IS NULL OR stage='')
                      AND id NOT IN ({USER_CONTENT_MATCH_IDS})""",
                    (comp_id, f"{start_year}-07-01", f"{start_year + 1}-07-01")).rowcount
                total_pruned += pruned
            team_ids, rosters = {}, {}
            for item in fixtures:
                for side in (item.get("home") or {}, item.get("away") or {}):
                    name = side.get("name")
                    if name and name not in team_ids:
                        short = _short_label(side.get("shortName"), name)
                        team_ids[name] = _team(conn, "Football", name, short, _color(name), country)
                        if side.get("id"):
                            _team_logo(conn, team_ids[name], f"https://images.fotmob.com/image_resources/logo/teamlogo/{side['id']}.png", "fotmob")
            fixture_names = list(team_ids)
            for row in roster_df.itertuples(index=False):
                matched_team = _match_team_name(row.TEAM, fixture_names)
                if not matched_team:
                    continue
                pid = _player(conn, "Football", team_ids[matched_team], row.PLAYER_ID, row.PLAYER_NAME)
                rosters.setdefault(matched_team, []).append(pid)
                total_players += 1
            for item in fixtures:
                home, away, st = item.get("home") or {}, item.get("away") or {}, item.get("status") or {}
                if home.get("name") not in team_ids or away.get("name") not in team_ids:
                    continue
                score = str(st.get("scoreStr") or "").replace("–", "-").split("-")
                hs = int(score[0].strip()) if len(score) == 2 and score[0].strip().isdigit() else None
                aws = int(score[1].strip()) if len(score) == 2 and score[1].strip().isdigit() else None
                status = "finished" if st.get("finished") else "live" if st.get("started") else "upcoming"
                mid = _match(conn, provider="fotmob", external_id=item["id"], sport="Football", comp_id=comp_id,
                             season=season, starts_at=st.get("utcTime") or "", status=status,
                             home_id=team_ids[home["name"]], away_id=team_ids[away["name"]], home_score=hs, away_score=aws,
                             stage=_fotmob_stage(item, mode))
                for team_name in (home["name"], away["name"]):
                    for pid in rosters.get(team_name, []):
                        conn.execute("INSERT OR IGNORE INTO rankit_match_players(match_id,player_id,team_id) VALUES(?,?,?)", (mid, pid, team_ids[team_name]))
                        linked += 1
                total_matches += 1
            # Lig basina commit: kilit tek bir ligin yazimi kadar kisa kalir.
            conn.commit()
    result = {"matches": total_matches, "players": total_players, "links": linked, "pruned": total_pruned}
    if mismatched:
        result["skipped"] = mismatched
        print("[rankit-sync] FotMob ad uyuşmazlığı, atlandı: " + "; ".join(mismatched), file=sys.stderr)
    if empty:
        # Bazı ligler boş döndü (kimlik yanlış, sezon yok ya da istek reddedildi).
        result["errors"] = [f"FotMob no data for {len(empty)}/{len(payloads)} leagues: "
                            + ", ".join(f"{slug} ({code})" for slug, code, _page in empty)]
    return result


def _team_resolver(conn, sport: str, women: bool):
    """Sağlayıcının takım adı -> bizim satırımız. Aynı kulüp iki kaynakta
    farklı yazılıyor ("Fenerbahce Beko Istanbul" EuroLeague'de, "Fenerbahçe
    Beko" SofaScore'da); ayrı satır olsa takip ve Hunt ikiye bölünürdü.
    Kadın ve erkek takımları ayrı dizinde: "Fenerbahçe (W)" erkek takıma
    asla eşlenmez (ve tersi)."""
    from api.rankit_live_sync import _match_team, _norm_team
    from api.rankit_sofascore import WOMEN_SUFFIX

    index: dict = {}
    for row in conn.execute("SELECT id,name,short_name FROM rankit_teams WHERE sport=?", (sport,)):
        if row["name"].endswith(WOMEN_SUFFIX) != women:
            continue
        for key in (row["name"], row["short_name"]):
            if key:
                index.setdefault(_norm_team(key), row["id"])
    index.pop("", None)

    def resolve(name: str, short: str, country: str) -> int:
        found = _match_team(index, name)
        if found:
            return found
        tid = _team(conn, sport, name, short, _color(name), country)
        index[_norm_team(name)] = tid
        return tid
    return resolve


def sync_sofascore(season: str, keys: list[str] | None = None, get=None) -> dict:
    """Voleybol, Basketbol Süper Ligi ve Türk kupaları (SofaScore).

    Yarışma başına bağımsız: biri çözülemezse (kimlik bulunamadı, ad
    uyuşmadı) diğerleri yine yazılır, hata sonuçta listelenir. Sağlayıcı
    istekleri yazma işlemi AÇILMADAN önce (sync_football'daki kilit dersi)."""
    from api import rankit_sofascore as sofa

    get = get or sofa.http_get
    comps = [c for c in rc.of("sofascore") if keys is None or c.key in keys]
    fetched, errors = [], []
    for comp in comps:
        try:
            tournament_id, provider_name = sofa.resolve_tournament(comp, get)
            batch = []
            for sid in sofa.season_ids(tournament_id, season, get):
                batch += [e for e in sofa.events(tournament_id, sid, get) if sofa.in_season(e, season)]
            fetched.append((comp, batch))
        except sofa.Blocked as exc:
            errors.append(f"{comp.key}: {exc}")
            break                                  # engellendik: kalanları zorlamıyoruz
        except Exception as exc:                   # noqa: BLE001 — yarışma hatası ölümcül değil
            errors.append(f"{comp.key}: {type(exc).__name__}: {exc}")
    total = 0
    with get_conn() as conn:
        for comp, batch in fetched:
            comp_id = _competition(conn, comp.sport, comp.name, comp.country, season)
            resolve = _team_resolver(conn, comp.sport, comp.women)
            for event in batch:
                status = sofa.status_of(event)
                home, away = event.get("homeTeam") or {}, event.get("awayTeam") or {}
                home_name, away_name = sofa.team_name(home, comp), sofa.team_name(away, comp)
                if status is None or not home_name or not away_name:
                    continue
                home_score, away_score = sofa.scores(event, status)
                _match(conn, provider="sofascore", external_id=event["id"], sport=comp.sport,
                       comp_id=comp_id, season=season, starts_at=sofa.starts_at(event), status=status,
                       home_id=resolve(home_name, _short_label(home.get("shortName"), home_name), comp.country),
                       away_id=resolve(away_name, _short_label(away.get("shortName"), away_name), comp.country),
                       home_score=home_score, away_score=away_score, stage=sofa.stage_of(event, comp))
                total += 1
            conn.commit()
    result = {"matches": total, "players": 0, "links": 0, "competitions": len(fetched)}
    if errors:
        result["errors"] = errors
        print("[rankit-sync] SofaScore: " + "; ".join(errors), file=sys.stderr)
    return result


def _record_run(provider: str, season: str, ok: bool, result: dict, error: str, duration_ms: int) -> None:
    """Her çalışmayı günlüğe yaz — başarılıyı da, başarısızı da.

    Zamanlanmış bir job'ın sessizce bozulması ile hiç kurulmamış olması
    dışarıdan aynı görünüyordu. Bu satır ikisini ayırır.
    """
    with get_conn() as conn:
        conn.execute("""INSERT INTO rankit_sync_runs
            (provider,season,ok,matches,players,links,pruned,stale,error,duration_ms)
            VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (provider, season, int(ok), int(result.get("matches") or 0), int(result.get("players") or 0),
             int(result.get("links") or 0), int(result.get("pruned") or 0), int(bool(result.get("stale"))),
             error[:500], duration_ms))


def _run(provider: str, fn, season: str) -> bool:
    """Bir sağlayıcıyı çalıştır, sonucu günlüğe yaz, patlamasına izin verme.

    Önceden herhangi bir sağlayıcının hatası tüm script'i düşürüyordu: FotMob
    500 dönerse NBA senkronizasyonu da yapılmamış oluyordu. Sağlayıcılar
    birbirinden bağımsız, hataları da öyle olmalı.
    """
    started = time.time()
    try:
        result = fn()
        ms = int((time.time() - started) * 1000)
        # Tur çalıştı ama bazı yarışmalar atlandıysa (kimlik çözülemedi, ad
        # uyuşmadı) bu sync-health'te görünmeli: hata sütununa not düşülür.
        partial = "; ".join([*(result.get("skipped") or []), *(result.get("errors") or [])])
        _record_run(provider, season, True, result, partial, ms)
        print(provider.upper(), result)
        return True
    except Exception as exc:                       # noqa: BLE001 — sağlayıcı hatası ölümcül değil
        ms = int((time.time() - started) * 1000)
        _record_run(provider, season, False, {}, f"{type(exc).__name__}: {exc}", ms)
        print(f"{provider.upper()} BASARISIZ: {type(exc).__name__}: {exc}", file=sys.stderr)
        return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--season", default="2025-26")
    parser.add_argument("--only", choices=["nba", "euroleague", "eurocup", "football", "sofascore", "all"], default="all")
    parser.add_argument("--refresh", action="store_true",
                        help="Cache'i yok say, saglayiciya git (--max-age 0 ile ayni)")
    parser.add_argument("--max-age", type=float, default=None, metavar="SAAT",
                        help="NBA fikstur cache'i bu saatten eskiyse saglayiciya git. "
                             "Verilmezse cache suresiz gecerli (eski davranis).")
    args = parser.parse_args()
    max_age = 0.0 if args.refresh else args.max_age

    init_db()
    ok = True
    if args.only in ("nba", "all"):
        ok &= _run("nba", lambda: sync_nba(args.season, max_age), args.season)
    if args.only in ("euroleague", "all"):
        ok &= _run("euroleague", lambda: sync_euroleague(args.season), args.season)
    if args.only in ("eurocup", "all"):
        ok &= _run("eurocup", lambda: sync_eurocup(args.season), args.season)
    if args.only in ("football", "all"):
        ok &= _run("football", lambda: sync_football(args.season), args.season)
    if args.only in ("sofascore", "all"):
        ok &= _run("sofascore", lambda: sync_sofascore(args.season), args.season)
    # Zamanlayıcının başarısızlığı görebilmesi için çıkış kodu.
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
