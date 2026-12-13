# -*- coding: utf-8 -*-
"""PBP testleri için sahte stats.nba.com: ağ yok, canlıya bağlı test yok.

Küçük, İÇ TUTARLI bir dünya kurar: her maçın olayları, rotasyonu ve kutu skoru aynı
sayılardan türer; böylece mutabakat gerçekten tutar ve bilerek bozulunca bozulur.
"""
import pandas as pd

HOME_TEAM, AWAY_TEAM = 1610612744, 1610612747      # GSW, LAL (gerçek kimlikler, uydurma maç)
HOME_PLAYERS = [201939, 202691, 203110, 1626172, 203999]
AWAY_PLAYERS = [2544, 203076, 1629029, 1627742, 1628398]

# Oyuncu başına (FGA, FGM, 3PM, FTM, REB) — kutu skoru bunlardan hesaplanır
LINE = {p: (6, 3, 1, 2, 4) for p in HOME_PLAYERS + AWAY_PLAYERS}


def pts(p):
    fga, fgm, tpm, ftm, reb = LINE[p]
    return fgm * 2 + tpm + ftm


def game_id(n: int) -> str:
    return f"00296{n:05d}"


def make_pbp(gid: str, with_shot_value: bool = True) -> pd.DataFrame:
    """Gerçek şemaya yakın: pointsTotal = maç toplam skoru (oyuncu puanı DEĞİL), skorlar yalnız puan satırlarında dolu."""
    rows, n = [], 0
    score = {HOME_TEAM: 0, AWAY_TEAM: 0}

    def add(**kw):
        row = dict(gameId=gid, actionNumber=kw.pop("n"), playerName="X", subType="", isFieldGoal=0,
                   scoreHome=None, scoreAway=None, pointsTotal=None, description="")
        row.update(kw)
        rows.append(row)

    def scored(team, pts):
        score[team] += pts
        return dict(scoreHome=score[HOME_TEAM], scoreAway=score[AWAY_TEAM], pointsTotal=score[HOME_TEAM] + score[AWAY_TEAM])

    for team, players in ((HOME_TEAM, HOME_PLAYERS), (AWAY_TEAM, AWAY_PLAYERS)):
        for p in players:
            fga, fgm, tpm, ftm, reb = LINE[p]
            for i in range(fga):
                n += 1
                made = i < fgm
                three = made and i < tpm
                kw = dict(n=n, clock="PT10M00.00S", period=1, teamId=team, personId=p, isFieldGoal=1,
                          actionType="Made Shot" if made else "Missed Shot",
                          description="X 3PT Jump Shot" if three else "X Layup" if made else "MISS X Layup")
                if with_shot_value:
                    kw["shotValue"] = (3 if three else 2)
                if made:
                    kw.update(scored(team, 3 if three else 2))
                add(**kw)
            for i in range(ftm):
                n += 1
                kw = dict(n=n, clock="PT09M00.00S", period=2, teamId=team, personId=p, actionType="Free Throw",
                          description=f"X Free Throw {i + 1} of {ftm} ({i + 1} PTS)")
                if with_shot_value:
                    kw["shotValue"] = 0
                kw.update(scored(team, 1))
                add(**kw)
            if ftm:                                    # kaçan serbest atış: puan yok
                n += 1
                kw = dict(n=n, clock="PT09M00.00S", period=2, teamId=team, personId=p, actionType="Free Throw",
                          description="MISS X Free Throw 1 of 1")
                if with_shot_value:
                    kw["shotValue"] = 0
                add(**kw)
            for i in range(reb):
                n += 1
                kw = dict(n=n, clock="PT08M00.00S", period=3, teamId=team, personId=p, actionType="Rebound",
                          description="X REBOUND")
                if with_shot_value:
                    kw["shotValue"] = 0
                add(**kw)
        n += 1                                         # takım ribaundu: oyuncu sayılmaz
        kw = dict(n=n, clock="PT07M00.00S", period=4, teamId=team, personId=team, playerName="",
                  actionType="Rebound", description="team reb")
        if with_shot_value:
            kw["shotValue"] = 0
        add(**kw)
    df = pd.DataFrame(rows)
    for c in ("scoreHome", "scoreAway", "pointsTotal"):
        df[c] = pd.to_numeric(df[c])
    return df


def make_rotation(gid: str, bad: bool = False) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Her takım: 5 oyuncu 48 dk (28800 onda-bir sn) sahada. bad=True → bir oyuncu 1 dk erken çıkar (boşluk)."""
    def side(team, players):
        rows = []
        for i, p in enumerate(players):
            out = 28800.0 - (600.0 * 3 if (bad and i == 0 and team == HOME_TEAM) else 0)
            rows.append(dict(GAME_ID=gid, TEAM_ID=team, TEAM_CITY="c", TEAM_NAME="n", PERSON_ID=p,
                             PLAYER_FIRST="a", PLAYER_LAST="b", IN_TIME_REAL=0.0, OUT_TIME_REAL=out,
                             PLAYER_PTS=pts(p), PT_DIFF=0, USG_PCT=0.2))
        return pd.DataFrame(rows)
    return side(AWAY_TEAM, AWAY_PLAYERS), side(HOME_TEAM, HOME_PLAYERS)


def make_gamelog(season: str, season_type: str, kind: str, game_ids: list[str]) -> pd.DataFrame:
    rows = []
    for i, gid in enumerate(game_ids):
        date = f"{season[:4]}-11-{(i % 27) + 1:02d}"
        if kind == "team":
            for team, ab in ((HOME_TEAM, "GSW"), (AWAY_TEAM, "LAL")):
                rows.append(dict(SEASON_ID="22000", TEAM_ID=team, TEAM_ABBREVIATION=ab, TEAM_NAME=ab,
                                 GAME_ID=gid, GAME_DATE=date, MATCHUP=f"{ab} vs. X", MIN=240, PTS=100))
        else:
            for team, ab, players in ((HOME_TEAM, "GSW", HOME_PLAYERS), (AWAY_TEAM, "LAL", AWAY_PLAYERS)):
                for p in players:
                    fga, fgm, tpm, ftm, reb = LINE[p]
                    rows.append(dict(SEASON_ID="22000", PLAYER_ID=p, PLAYER_NAME="P", TEAM_ID=team,
                                     TEAM_ABBREVIATION=ab, GAME_ID=gid, GAME_DATE=date, MATCHUP=f"{ab} vs. X",
                                     MIN=48, PTS=pts(p), FGA=fga, REB=reb))
    return pd.DataFrame(rows)


class FakeClient:
    """Sezon başına regular_games maç, playoff'ta playoff_games maç. Çağrıları sayar.
    fail: {("pbp", gid): kaç kez hata versin}; schema_drop: pbp'den silinecek sütun."""

    def __init__(self, regular_games=3, playoff_games=1, fail=None, schema_drop=None, bad_pbp=(), bad_rotation=(),
                 empty_pbp=()):
        self.regular, self.playoff = regular_games, playoff_games
        self.fail = dict(fail or {})
        self.schema_drop = schema_drop
        self.bad_pbp, self.bad_rotation, self.empty_pbp = set(bad_pbp), set(bad_rotation), set(empty_pbp)
        self.calls = []

    def ids(self, season, season_type):
        base = int(season[:4]) % 100 * 1000 + (500 if season_type == "Playoffs" else 0)
        n = self.regular if season_type == "Regular Season" else self.playoff
        return [game_id(base + i) for i in range(n)]

    def _maybe_fail(self, key):
        if self.fail.get(key, 0) > 0:
            self.fail[key] -= 1
            raise TimeoutError("read timed out")

    def gamelog(self, season, season_type, kind):
        self.calls.append(("gamelog", season, season_type, kind))
        self._maybe_fail(("gamelog", season))
        return make_gamelog(season, season_type, kind, self.ids(season, season_type))

    def playbyplay(self, gid):
        self.calls.append(("pbp", gid))
        self._maybe_fail(("pbp", gid))
        if gid in self.empty_pbp:
            return pd.DataFrame(columns=make_pbp(gid).columns)
        df = make_pbp(gid)
        if gid in self.bad_pbp:
            df.loc[df["actionType"] == "Rebound", "personId"] = df["personId"].where(df["personId"] != HOME_PLAYERS[0], 0)
        if self.schema_drop:
            df = df.drop(columns=[self.schema_drop])
        return df

    def rotation(self, gid):
        self.calls.append(("rotation", gid))
        self._maybe_fail(("rotation", gid))
        return make_rotation(gid, bad=gid in self.bad_rotation)

    def count(self, kind):
        return sum(1 for c in self.calls if c[0] == kind)
