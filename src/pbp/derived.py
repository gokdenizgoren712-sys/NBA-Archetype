# -*- coding: utf-8 -*-
"""Ham PBP/maç kaydı → TÜRETİLMİŞ tablolar (season_data/pbp/derived/). API yalnız bunları okur.

F1 yalnız maç kaydından (gamelog_team/gamelog_player) türer; hepsi hızlı (tüm tarih birkaç sn) olduğundan
her turda baştan hesaplanır (Elo zaten sıralı, artımlı kazanç yok). F2+ ağır tablolar (pbp/rotation) sezon
başına ayrı dosya olacak: derived/{sezon}__{tablo}.parquet — gece yalnız güncel sezon.

Dosyalar (F1, hepsi derived/ altında):
  _all__games.parquet        maç başına tek satır (ev/deplasman, skor)
  _all__elo_games.parquet    maç başına Elo (ön/son, beklenen)
  _all__elo_seasons.parquet  franchise × sezon: sezon sonu + zirve Elo
  _all__scorigami.parquet    (kazanan, kaybeden) skor çifti sayımı
  _all__one_of_one.parquet   oyuncu PTS-REB-AST çizgisi tarihte tek kez görülen maçlar
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pandas as pd

from . import history

_SEASON_FILE = re.compile(r"^(\d{4}-\d{2})__gamelog_team\.parquet$")
META = "_meta.json"
VERSION = "1"
PLAYER_COLS = ["PLAYER_ID", "PLAYER_NAME", "TEAM_ABBREVIATION", "GAME_ID", "GAME_DATE", "PTS", "REB", "AST", "SEASON"]


def derived_dir(pbp_dir: Path | str) -> Path:
    return Path(pbp_dir) / "derived"


def raw_seasons(pbp_dir: Path | str) -> list[str]:
    d = Path(pbp_dir)
    return sorted(m.group(1) for p in d.glob("*__gamelog_team.parquet") if (m := _SEASON_FILE.match(p.name)))


def _write(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    df.to_parquet(tmp, index=False, compression="zstd")
    os.replace(tmp, path)


def _read_raw(pbp_dir: Path, seasons: list[str], table: str, columns: list[str] | None = None) -> pd.DataFrame:
    frames = []
    for s in seasons:
        p = pbp_dir / f"{s}__{table}.parquet"
        if not p.exists():
            continue
        try:
            f = pd.read_parquet(p, columns=[c for c in columns if c] if columns else None)
        except Exception:                             # noqa: BLE001  (sütun yoksa tam oku)
            f = pd.read_parquet(p)
            if columns:
                f = f[[c for c in columns if c in f.columns]]
        frames.append(f)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def build_f1(pbp_dir: Path | str, out_dir: Path | str | None = None) -> dict:
    """F1 türetilmişlerini yazar. Ham maç kaydı yoksa hiçbir şeye dokunmaz ({"ok": True, "skipped": ...})."""
    pbp_dir = Path(pbp_dir)
    out = Path(out_dir) if out_dir else derived_dir(pbp_dir)
    seasons = raw_seasons(pbp_dir)
    if not seasons:
        return {"ok": True, "skipped": "no raw gamelog"}
    team = _read_raw(pbp_dir, seasons, "gamelog_team")
    games = history.games_from_team_log(team)
    elo = history.compute_elo(games)
    sg = history.scorigami(games)
    player = _read_raw(pbp_dir, seasons, "gamelog_player", PLAYER_COLS)
    oo = history.one_of_one(player, limit=10 ** 9) if not player.empty else {"lines": [], "total_lines": 0,
                                                                              "unique": 0, "games": 0}
    _write(games, out / "_all__games.parquet")
    _write(elo["games"], out / "_all__elo_games.parquet")
    _write(elo["seasons"], out / "_all__elo_seasons.parquet")
    _write(pd.DataFrame(sg["table"]), out / "_all__scorigami.parquet")
    _write(pd.DataFrame(oo["lines"]), out / "_all__one_of_one.parquet")
    summary = {"ok": True, "seasons": len(seasons), "first_season": seasons[0], "last_season": seasons[-1],
               "games": int(len(games)), "score_pairs": int(sg["distinct"]), "one_of_one": int(oo["unique"]),
               "player_games": int(oo["games"]), "last_game_date": str(games["GAME_DATE"].max()) if len(games) else None,
               "version": VERSION}
    (out / META).write_text(json.dumps({**summary, "built_at": pd.Timestamp.now("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")}),
                            encoding="utf-8")
    return summary


def read_meta(out_dir: Path | str) -> dict | None:
    p = Path(out_dir) / META
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    except Exception:                                   # noqa: BLE001
        return None
