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
DERIVE_VERSION = "2"      # türetme mantığı/şeması değişince artır → işçi günlük saati beklemeden yeniden türetir
VERSION = DERIVE_VERSION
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


def _write_json(obj: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(json.dumps(obj), encoding="utf-8")
    os.replace(tmp, path)


def read_meta(out_dir: Path | str) -> dict | None:
    p = Path(out_dir) / META
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    except Exception:                                   # noqa: BLE001
        return None


# ── F2: kazanma olasılığı, WPA, maç metrikleri, closers ───────────────────────

F2_VERSION = DERIVE_VERSION
MODEL_FILE = "_all__wp_model.json"
WW_FILE = "_all__ww_quantiles.json"
SAMPLE_PER_SEASON = 60_000
_PBP_FILE = re.compile(r"^(\d{4}-\d{2})__pbp\.parquet$")


def _model_version(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("version")
    except Exception:                                   # noqa: BLE001
        return None


def needs_rebuild(pbp_dir: Path | str) -> str | None:
    """Türetilmiş çıktı eksik/eski mi? Nedenini döner (None: güncel). Ham veri yoksa None (yapılacak iş yok)."""
    pbp_dir = Path(pbp_dir)
    out = derived_dir(pbp_dir)
    if not raw_seasons(pbp_dir) and not pbp_seasons(pbp_dir):
        return None
    meta = read_meta(out)
    if meta is None:
        return "no derived meta"
    if meta.get("version") != DERIVE_VERSION:
        return f"version {meta.get('version')} != {DERIVE_VERSION}"
    if pbp_seasons(pbp_dir):
        if _model_version(out / MODEL_FILE) != F2_VERSION or not (out / WW_FILE).exists():
            return "f2 model missing or stale"
    return None


def pbp_seasons(pbp_dir: Path | str) -> list[str]:
    d = Path(pbp_dir)
    found = {m.group(1) for p in d.glob("*__pbp.parquet") if (m := _PBP_FILE.match(p.name))}
    found |= {p.name.split("__")[0] for p in (d / "_parts").glob("*__pbp__*.parquet")} if (d / "_parts").exists() else set()
    return sorted(found)


def _elo_logit(out: Path) -> dict[str, float]:
    p = out / "_all__elo_games.parquet"
    if not p.exists():
        return {}
    g = pd.read_parquet(p, columns=["GAME_ID", "P_HOME"])
    pr = g["P_HOME"].clip(1e-4, 1 - 1e-4)
    return dict(zip(g["GAME_ID"].astype(str), (pr / (1 - pr)).map(lambda x: float(__import__("math").log(x)))))


def _season_pbp(store, season: str) -> tuple[pd.DataFrame, dict]:
    """Sezonun pbp'si, YALNIZ doğrulanmış (done) maçlarla. coverage: kullanılan / toplam maç."""
    pbp = store.read_table(season, "pbp")
    if pbp.empty:
        return pbp, {"games": 0, "used": 0}
    pbp = pbp.copy()
    pbp["gameId"] = pbp["gameId"].astype(str).str.zfill(10)
    total = pbp["gameId"].nunique()
    sm = store.status_map(season, "pbp")
    if sm:
        ok = {str(g).zfill(10) for g, r in sm.items() if r["status"] == "done"}
        pbp = pbp[pbp["gameId"].isin(ok)]
    return pbp, {"games": int(total), "used": int(pbp["gameId"].nunique())}


def build_f2(pbp_dir: Path | str, out_dir: Path | str | None = None, seasons: list[str] | None = None,
             log=lambda m: None) -> dict:
    """WP modeli + sezon başına game_metrics / wpa_events / closers. seasons=None → hepsi (model yeniden eğitilir);
    liste verilirse yalnız onlar (model dosyası ve WW dağılımı varsa onlar kullanılır, yoksa hepsi)."""
    from . import f2, winprob
    from .store import Store

    pbp_dir = Path(pbp_dir)
    out = Path(out_dir) if out_dir else derived_dir(pbp_dir)
    all_seasons = pbp_seasons(pbp_dir)
    if not all_seasons:
        return {"ok": True, "skipped": "no raw pbp"}
    model_path, ww_path = out / MODEL_FILE, out / WW_FILE
    full = seasons is None or not model_path.exists() or not ww_path.exists() or _model_version(model_path) != F2_VERSION
    targets = all_seasons if full else [s for s in seasons if s in all_seasons]
    store = Store(pbp_dir)
    elo = _elo_logit(out)

    if full:
        samples: dict[str, pd.DataFrame] = {}
        for s in all_seasons:
            pbp, _ = _season_pbp(store, s)
            st = winprob.game_states(pbp, elo)
            if len(st) > SAMPLE_PER_SEASON:
                st = st.sample(SAMPLE_PER_SEASON, random_state=7)
            if len(st):
                samples[s] = st[["game_id", "action_number", "period", "t_reg", "margin", "elo", "home_won"]]
        model = winprob.fit(pd.concat(samples.values(), ignore_index=True)) if samples else None
        if model is None:
            return {"ok": True, "skipped": "not enough pbp states to fit"}
        wf = winprob.walk_forward(samples)
        _write_json({"model": model, "walk_forward": wf, "version": F2_VERSION,
                     "trained_at": pd.Timestamp.now("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")}, model_path)
    else:
        model = json.loads(model_path.read_text(encoding="utf-8"))["model"]

    metrics: dict[str, pd.DataFrame] = {}
    coverage: dict[str, dict] = {}
    for s in targets:
        pbp, cov = _season_pbp(store, s)
        coverage[s] = cov
        d = f2.with_wp(winprob.game_states(pbp, elo), model)
        if d.empty:
            continue
        m = f2.game_metrics(d)
        m["composite"] = f2.composite(m).round(4)
        metrics[s] = m
        _write(f2.wpa_events(d, pbp), out / f"{s}__wpa_events.parquet")
        _write(f2.closers(d, pbp), out / f"{s}__closers.parquet")
        log(f"f2 {s}: {len(m)} games")

    if full:
        allc = pd.concat([m["composite"] for m in metrics.values()], ignore_index=True) if metrics else pd.Series(dtype=float)
        quant = f2.quantiles_of(allc)
        _write_json({"quantiles": quant, "games": int(len(allc)), "version": F2_VERSION}, ww_path)
    else:
        quant = json.loads(ww_path.read_text(encoding="utf-8"))["quantiles"]
    for s, m in metrics.items():
        m["worth_watching"] = f2.worth_watching(m["composite"], quant)
        m["coverage_used"], m["coverage_games"] = coverage[s]["used"], coverage[s]["games"]
        _write(m, out / f"{s}__game_metrics.parquet")
    prev = {}
    try:
        prev = json.loads((out / "_f2_meta.json").read_text(encoding="utf-8")) if not full else {}
    except Exception:                                   # noqa: BLE001
        prev = {}
    seasons_built = sorted(set(prev.get("seasons_built", [])) | set(metrics))
    cov_all = {**prev.get("coverage", {}), **{s: coverage[s] for s in metrics}}
    _write_json({"version": F2_VERSION, "full": full, "seasons_built": seasons_built, "coverage": cov_all,
                 "built_at": pd.Timestamp.now("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")}, out / "_f2_meta.json")
    return {"ok": True, "full": full, "seasons": len(metrics), "games": int(sum(len(m) for m in metrics.values()))}
