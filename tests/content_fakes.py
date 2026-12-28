# -*- coding: utf-8 -*-
"""Content Studio testleri için sahte maç kaydı (leaguegamelog P ve T biçimi). Ağ yok."""
import pandas as pd

TEAMS = ["BOS", "LAL", "GSW", "DEN"]
PLAYERS = {                      # id: (ad, takım)
    1: ("Star One", "BOS"), 2: ("Big Two", "LAL"), 3: ("Guard Three", "GSW"), 4: ("Wing Four", "DEN"),
    5: ("Bench Five", "BOS"), 6: ("Role Six", "LAL"),
}


def _player_row(pid, game_id, date, matchup, wl, pts, reb=4, ast=3, stl=1, blk=0, fg3m=1, minutes=30):
    name, team = PLAYERS[pid]
    fga = max(pts // 2, 1)
    return dict(SEASON_ID="22026", PLAYER_ID=pid, PLAYER_NAME=name, TEAM_ID=1000 + pid, TEAM_ABBREVIATION=team,
                GAME_ID=game_id, GAME_DATE=date, MATCHUP=matchup, WL=wl, MIN=minutes, FGM=pts // 3, FGA=fga,
                FG3M=fg3m, FG3A=fg3m + 1, FTM=pts // 6, FTA=pts // 6 + 1, OREB=1, DREB=max(reb - 1, 0), REB=reb,
                AST=ast, STL=stl, BLK=blk, TOV=2, PF=2, PTS=pts, PLUS_MINUS=0.0)


def build(days):
    """days: [(date, [(game_id, away, home, away_pts, home_pts, [(pid, pts, reb, ast, stl, blk, fg3m), ...])])]"""
    prows, trows = [], []
    for date, games in days:
        for gid, away, home, ap, hp, lines in games:
            trows.append(dict(SEASON_ID="22026", TEAM_ID=1, TEAM_ABBREVIATION=away, TEAM_NAME=away, GAME_ID=gid,
                              GAME_DATE=date, MATCHUP=f"{away} @ {home}", WL="W" if ap > hp else "L", MIN=240, PTS=ap))
            trows.append(dict(SEASON_ID="22026", TEAM_ID=2, TEAM_ABBREVIATION=home, TEAM_NAME=home, GAME_ID=gid,
                              GAME_DATE=date, MATCHUP=f"{home} vs. {away}", WL="W" if hp > ap else "L", MIN=240, PTS=hp))
            for pid, pts, reb, ast, stl, blk, fg3m in lines:
                team = PLAYERS[pid][1]
                matchup = f"{team} @ {home}" if team == away else f"{team} vs. {away}"
                wl = ("W" if ap > hp else "L") if team == away else ("W" if hp > ap else "L")
                prows.append(_player_row(pid, gid, date, matchup, wl, pts, reb, ast, stl, blk, fg3m))
    return pd.DataFrame(prows), pd.DataFrame(trows)


def season():
    """Pazar 2026-12-06 ... Perşembe 2026-12-17. 6 günde oyuncu 1 düzenli ~20 sayı atar; 12-12 (Cmt) gecesi 40+ patlar."""
    days = []
    dates = ["2026-11-29", "2026-12-01", "2026-12-03", "2026-12-05", "2026-12-06", "2026-12-08", "2026-12-10",
             "2026-12-12", "2026-12-14", "2026-12-16"]
    for i, d in enumerate(dates):
        pts1 = 44 if d == "2026-12-12" else 20 + (i % 3)
        g1 = (f"00226{i:03d}1", "LAL", "BOS", 100 + i, 105 + i, [
            (1, pts1, 12 if d == "2026-12-12" else 5, 11 if d == "2026-12-12" else 4, 5 if d == "2026-12-12" else 1, 0, 6 if d == "2026-12-12" else 2),
            (2, 18, 9, 4, 1, 1, 1), (5, 6, 2, 1, 0, 0, 0), (6, 8, 3, 2, 1, 0, 1)])
        g2 = (f"00226{i:03d}2", "DEN", "GSW", 110, 108 + (i % 2), [(3, 24, 4, 7, 1, 0, 3), (4, 16, 10, 5, 2, 1, 1)])
        days.append((d, [g1, g2]))
    return build(days)
