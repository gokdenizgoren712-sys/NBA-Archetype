"""Tek maç import (admin): katalog senkronunun kapsamadığı maçlar için KALICI yol.

Neden var: katalog sezon sezon çekiliyor (rankit_catalog_sync.seasons_to_refresh),
eski sezonlar (ör. 2004-05) kapsam dışı. "Throwback Thursday" gibi serilerde her
hafta kapsam dışı bir maç gerekiyor; tek seferlik SQL insert bunu çözmez.

Üç giriş, tek yazma yolu (import_match):
  * elle   : takımlar, skor, tarih (+ isteğe bağlı saat/saat dilimi), mekân, kadro
  * Sofascore olay kimliği: maç adı, skor, saat, kadro sağlayıcıdan; elle alanlar
    sağlayıcının üstüne yazar (sağlayıcı hatalıysa düzeltilebilsin)
  * dry_run: hiçbir şey yazmadan ekranda nasıl görüneceğini döner

Kurallar
--------
* provider ASLA NULL kalmaz. /search, Home ve Discover senkronlu katalog varken
  `provider IS NOT NULL` süzer; NULL provider'lı maç aramada görünmezdi.
  Elle: provider='manual'. Sofascore: provider='sofascore'.
* Yeniden gönderim aynı maçı günceller (provider, provider_match_id benzersiz):
  elle girişte kimlik takımlar + yerel tarihten türer, kopya oluşmaz.
* Başlama saati bilinmiyorsa date_only=1: starts_at öğlen UTC, arayüz yalnız
  tarihi gösterir. Gerçek bir UTC saati yazmak Türkiye'de ABD akşam maçını bir
  sonraki güne taşırdı; öğlen UTC her saat diliminde aynı takvim gününe düşer.
* Kadro varsa rankit_match_lineups + rankit_match_lineup_players yazılır: POTM /
  respect seçicisi yalnızca bu tablodan (kimliği bağlı, oynamış) oyuncu listeler.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any, Callable, Optional
from zoneinfo import ZoneInfo

from .rankit_colors import club_color
from .rankit_live_sync import _match_team, _norm_team

SPORTS = ("Basketball", "Volleyball", "Football", "Olympics")
STATUSES = ("finished", "live", "upcoming")
DATE_ONLY_HOUR = 12          # öğlen UTC: UTC-12 ... UTC+11 arasında aynı takvim günü


class ImportRejected(ValueError):
    """Girdi kullanılamaz (422 olarak döner)."""


# ── Tarih ve sezon ───────────────────────────────────────────────────────────

def parse_when(*, starts_at: Optional[str], local_date: Optional[str], local_time: Optional[str],
               timezone_name: Optional[str]) -> tuple[str, bool]:
    """(starts_at UTC "YYYY-MM-DDTHH:MM:SSZ", date_only).

    Öncelik: açık starts_at (UTC) > yerel tarih + saat + saat dilimi > yalnız yerel
    tarih (date_only). Yerel saat verilip saat dilimi verilmezse hata: sessizce UTC
    varsaymak tarihi bir gün kaydırabilir."""
    if starts_at:
        try:
            when = datetime.fromisoformat(starts_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ImportRejected(f"starts_at is not an ISO timestamp: {starts_at}") from exc
        if when.tzinfo is None:
            raise ImportRejected("starts_at needs a timezone (use ...Z)")
        return when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), False
    if not local_date:
        raise ImportRejected("Give starts_at, or local_date (YYYY-MM-DD)")
    try:
        day = datetime.strptime(local_date, "%Y-%m-%d")
    except ValueError as exc:
        raise ImportRejected(f"local_date must be YYYY-MM-DD: {local_date}") from exc
    if not local_time:
        return day.replace(hour=DATE_ONLY_HOUR).strftime("%Y-%m-%dT%H:%M:%SZ"), True
    if not timezone_name:
        raise ImportRejected("local_time needs timezone (e.g. America/Chicago)")
    try:
        zone = ZoneInfo(timezone_name)
        clock = datetime.strptime(local_time, "%H:%M")
    except Exception as exc:  # noqa: BLE001 — ZoneInfoNotFoundError / ValueError
        raise ImportRejected(f"Bad local_time/timezone: {local_time} {timezone_name}") from exc
    local = day.replace(hour=clock.hour, minute=clock.minute, tzinfo=zone)
    return local.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), False


def season_for(sport: str, starts_at: str, local_date: Optional[str] = None) -> str:
    """"2004-05". Sezon ARENANIN takvim gününe göre: Temmuz-Haziran penceresi
    (katalogdaki in_season ile aynı sınır). Yalnız-tarihte yerel tarih esas."""
    day = (local_date or starts_at)[:10]
    year, month = int(day[:4]), int(day[5:7])
    start = year if month >= 7 else year - 1
    return f"{start}-{str(start + 1)[-2:]}"


def render_preview(starts_at: str, date_only: bool) -> dict:
    """Aynı starts_at'in birkaç saat diliminde nasıl göründüğü (admin onayı için).
    Yalnız-tarihte arayüz UTC takvim gününü gösterir (formatWhen), o yüzden hepsi aynı."""
    when = datetime.fromisoformat(starts_at.replace("Z", "+00:00"))
    if date_only:
        day = when.strftime("%-d %b %Y")
        return {"Houston": day, "New York": day, "Istanbul": day}
    return {label: when.astimezone(ZoneInfo(name)).strftime("%-d %b %Y · %H:%M")
            for label, name in (("Houston", "America/Chicago"), ("New York", "America/New_York"),
                                ("Istanbul", "Europe/Istanbul"))}


# ── Takım ve yarışma ─────────────────────────────────────────────────────────

def _short_from(name: str) -> str:
    words = [w for w in name.replace(".", " ").split() if w]
    if not words:
        return name[:3].upper()
    return words[-1][:16] if len(words) > 1 else words[0][:16]


def resolve_team(conn, sport: str, name: str, short: Optional[str] = None,
                 country: Optional[str] = None) -> tuple[int, bool]:
    """(takım kimliği, yeni mi). Önce var olan satıra eşler: aynı kulübün ikinci
    satırı takip / Hunt / arma kaydını ikiye böler (rankit_sync._team_resolver ile
    aynı ilke). Eşleşme yoksa yeni satır."""
    name = (name or "").strip()
    if not name:
        raise ImportRejected("Team name is empty")
    index: dict = {}
    for row in conn.execute("SELECT id,name,short_name FROM rankit_teams WHERE sport=?", (sport,)):
        for key in (row["name"], row["short_name"]):
            if key:
                index.setdefault(_norm_team(key), row["id"])
    index.pop("", None)
    found = _match_team(index, name)
    if found:
        return int(found), False
    cursor = conn.execute(
        "INSERT INTO rankit_teams(sport,name,short_name,color,country) VALUES(?,?,?,?,?)",
        (sport, name, (short or _short_from(name)).strip(), club_color(name), country))
    return int(cursor.lastrowid), True


def resolve_competition(conn, sport: str, name: str, country: Optional[str], season: str) -> int:
    conn.execute("INSERT OR IGNORE INTO rankit_competitions(sport,name,country,season) VALUES(?,?,?,?)",
                 (sport, name, country, season))
    return int(conn.execute("SELECT id FROM rankit_competitions WHERE sport=? AND name=? AND season=?",
                            (sport, name, season)).fetchone()["id"])


# ── Kadro ────────────────────────────────────────────────────────────────────

def normalize_roster(raw: Any) -> list[dict]:
    """["A", {"name": "B", "shirt_no": 7}] -> [{"name","shirt_no"}]; boş adlar atılır."""
    people, seen = [], set()
    for item in raw or []:
        if isinstance(item, str):
            item = {"name": item}
        name = str((item or {}).get("name") or "").strip()
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        shirt = (item or {}).get("shirt_no")
        try:
            shirt = int(shirt) if shirt not in (None, "") else None
        except (TypeError, ValueError):
            shirt = None
        people.append({"name": name, "shirt_no": shirt})
    return people


def store_roster(conn, match_id: int, team_id: int, side: str, sport: str, people: list[dict]) -> int:
    """Oynayanlar listesini kadro tablosuna yazar (tam değiştir, kopya yok).

    Hepsi role='start': POTM/respect seçicisi `role='start' OR sub_in IS NOT NULL`
    ile "oynadı"yı tanır; basketbol/voleybolda ayrı bir "oyuna girdi" dakikası
    yok, listedeki herkes sahaya çıktı. formation/coach boş."""
    if not people:
        return 0
    conn.execute(
        """INSERT INTO rankit_match_lineups(match_id,team_id,side,formation,coach_name,confirmed_at)
           VALUES(?,?,?,NULL,NULL,datetime('now'))
           ON CONFLICT(match_id,team_id) DO UPDATE SET side=excluded.side, confirmed_at=datetime('now')""",
        (match_id, team_id, side))
    conn.execute("DELETE FROM rankit_match_lineup_players WHERE match_id=? AND team_id=?", (match_id, team_id))
    for order, person in enumerate(people):
        conn.execute(
            """INSERT INTO rankit_players(sport,team_id,name,shirt_no) VALUES(?,?,?,?)
               ON CONFLICT(sport,name) DO UPDATE SET
                 shirt_no=COALESCE(excluded.shirt_no, rankit_players.shirt_no)""",
            (sport, team_id, person["name"], person["shirt_no"]))
        player_id = conn.execute("SELECT id FROM rankit_players WHERE sport=? AND name=?",
                                 (sport, person["name"])).fetchone()["id"]
        conn.execute(
            """INSERT OR IGNORE INTO rankit_match_lineup_players
                 (match_id,team_id,name,shirt_no,role,ord,player_id)
               VALUES(?,?,?,?,'start',?,?)""",
            (match_id, team_id, person["name"], person["shirt_no"], order, player_id))
        # Sezon kadrosu bağı (maç sayfası "players" alanı ve _votable_players yedeği).
        conn.execute("INSERT OR IGNORE INTO rankit_match_players(match_id,player_id,team_id,starter) VALUES(?,?,?,1)",
                     (match_id, player_id, team_id))
    return len(people)


# ── Sofascore ────────────────────────────────────────────────────────────────

Getter = Callable[[str], Optional[dict]]


def fetch_sofascore(event_id: int, get: Getter) -> dict:
    """Sofascore olayını import girdisine çevirir. Veri yoksa ImportRejected (elle gir)."""
    payload = get(f"/event/{int(event_id)}") or {}
    event = payload.get("event") or {}
    if not event:
        raise ImportRejected(f"Sofascore has no event {event_id}; enter the match manually")
    tournament = (event.get("tournament") or {}).get("uniqueTournament") or event.get("tournament") or {}
    category = ((event.get("tournament") or {}).get("category") or {})
    stamp = event.get("startTimestamp")
    sport_slug = str(((category.get("sport") or {}).get("slug")) or "").lower()
    home_score = (event.get("homeScore") or {}).get("current")
    away_score = (event.get("awayScore") or {}).get("current")
    kind = str((event.get("status") or {}).get("type") or "").lower()
    out = {
        "sport": {"basketball": "Basketball", "volleyball": "Volleyball",
                  "football": "Football"}.get(sport_slug),
        "competition": tournament.get("name"),
        "country": category.get("name"),
        "home_team": (event.get("homeTeam") or {}).get("name"),
        "away_team": (event.get("awayTeam") or {}).get("name"),
        "home_short": (event.get("homeTeam") or {}).get("shortName"),
        "away_short": (event.get("awayTeam") or {}).get("shortName"),
        "home_score": int(home_score) if isinstance(home_score, (int, float)) else None,
        "away_score": int(away_score) if isinstance(away_score, (int, float)) else None,
        "status": "finished" if kind == "finished" else "live" if kind == "inprogress" else "upcoming",
        "starts_at": (datetime.fromtimestamp(int(stamp), tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                      if stamp else None),
        "venue": ((event.get("venue") or {}).get("stadium") or {}).get("name"),
        "lineup": {"home": [], "away": []},
    }
    lineups = get(f"/event/{int(event_id)}/lineups") or {}
    for side in ("home", "away"):
        for entry in (lineups.get(side) or {}).get("players") or []:
            player = entry.get("player") or {}
            minutes = (entry.get("statistics") or {}).get("minutesPlayed")
            played = bool(minutes) or not entry.get("substitute")
            if player.get("name") and played:
                out["lineup"][side].append({"name": player["name"], "shirt_no": player.get("shirtNumber")
                                            or entry.get("shirtNumber")})
    return out


# ── Yazma ────────────────────────────────────────────────────────────────────

def import_match(conn, data: dict, *, get: Optional[Getter] = None, dry_run: bool = False) -> dict:
    """data: bkz. api.rankit.ImportMatchIn. Elle alanlar Sofascore'un üstüne yazar."""
    merged = {k: v for k, v in data.items() if v not in (None, "")}
    provider, external_id = "manual", None
    event_id = merged.get("sofascore_event_id")
    if event_id:
        if get is None:
            raise ImportRejected("No Sofascore client")
        fetched = fetch_sofascore(int(event_id), get)
        merged = {**{k: v for k, v in fetched.items() if v not in (None, "", {"home": [], "away": []})}, **merged}
        provider, external_id = "sofascore", str(int(event_id))
    sport = merged.get("sport") or "Basketball"
    if sport not in SPORTS:
        raise ImportRejected(f"sport must be one of {', '.join(SPORTS)}")
    home_name, away_name = merged.get("home_team"), merged.get("away_team")
    if not home_name or not away_name:
        raise ImportRejected("home_team and away_team are required")
    status = merged.get("status") or "finished"
    if status not in STATUSES:
        raise ImportRejected(f"status must be one of {', '.join(STATUSES)}")
    home_score, away_score = merged.get("home_score"), merged.get("away_score")
    if status == "finished" and (home_score is None or away_score is None):
        raise ImportRejected("A finished match needs home_score and away_score")
    starts_at, date_only = parse_when(
        starts_at=merged.get("starts_at"), local_date=merged.get("local_date"),
        local_time=merged.get("local_time"), timezone_name=merged.get("timezone"))
    season = merged.get("season") or season_for(sport, starts_at, merged.get("local_date"))
    competition = (merged.get("competition") or "").strip()
    if not competition:
        raise ImportRejected("competition is required (e.g. NBA)")
    if external_id is None:
        key = "|".join([sport, competition, merged.get("local_date") or starts_at[:10],
                        _norm_team(home_name), _norm_team(away_name)])
        external_id = hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]
    home_roster = normalize_roster((merged.get("lineup") or {}).get("home"))
    away_roster = normalize_roster((merged.get("lineup") or {}).get("away"))
    summary = (merged.get("venue") or "").strip()
    result = {
        "provider": provider, "provider_match_id": external_id, "sport": sport,
        "competition": competition, "season": season, "status": status,
        "home_team": home_name, "away_team": away_name,
        "home_score": home_score, "away_score": away_score,
        "starts_at": starts_at, "date_only": date_only, "venue": summary or None,
        "displays_as": render_preview(starts_at, date_only),
        "lineup_players": {"home": len(home_roster), "away": len(away_roster)},
        "potm_opens": bool(home_roster or away_roster),
    }
    if dry_run:
        return {**result, "dry_run": True}
    comp_id = resolve_competition(conn, sport, competition, merged.get("country"), season)
    home_id, home_new = resolve_team(conn, sport, home_name, merged.get("home_short"), merged.get("country"))
    away_id, away_new = resolve_team(conn, sport, away_name, merged.get("away_short"), merged.get("country"))
    conn.execute(
        """INSERT INTO rankit_matches
             (sport,competition_id,season,starts_at,status,home_team_id,away_team_id,home_score,away_score,
              editorial,summary,cover_variant,provider,provider_match_id,stage,date_only)
           VALUES(?,?,?,?,?,?,?,?,?,0,?,'crests',?,?,?,?)
           ON CONFLICT(provider,provider_match_id) DO UPDATE SET
             competition_id=excluded.competition_id, season=excluded.season, starts_at=excluded.starts_at,
             status=excluded.status, home_team_id=excluded.home_team_id, away_team_id=excluded.away_team_id,
             home_score=excluded.home_score, away_score=excluded.away_score, summary=excluded.summary,
             stage=excluded.stage, date_only=excluded.date_only""",
        (sport, comp_id, season, starts_at, status, home_id, away_id, home_score, away_score,
         summary, provider, external_id, merged.get("stage") or None, int(date_only)))
    match_id = int(conn.execute("SELECT id FROM rankit_matches WHERE provider=? AND provider_match_id=?",
                                (provider, external_id)).fetchone()["id"])
    store_roster(conn, match_id, home_id, "home", sport, home_roster)
    store_roster(conn, match_id, away_id, "away", sport, away_roster)
    return {**result, "match_id": match_id, "dry_run": False,
            "new_teams": [n for n, new in ((home_name, home_new), (away_name, away_new)) if new]}
