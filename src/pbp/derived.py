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
DERIVE_VERSION = "3"      # türetme mantığı/şeması değişince artır → işçi günlük saati beklemeden yeniden türetir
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
    _build_player_tables(pbp_dir, seasons, out)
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


def _build_player_tables(pbp_dir: Path, seasons: list[str], out: Path) -> None:
    """Oyuncu maç kaydından Nemesis (oyuncu × rakip), Revenge ve kariyer toplamları (Milestone Watch)."""
    from . import players
    raw = _read_raw(pbp_dir, seasons, "gamelog_player", None)
    if raw.empty:
        return
    keep = [c for c in players.RAW_COLS if c in raw.columns]
    d = players.prepare(raw[keep])
    _write(players.vs_team(d), out / "_all__vs_team.parquet")
    _write(players.revenge_games(d), out / "_all__revenge.parquet")
    _write(players.career_totals(d), out / "_all__career.parquet")
    _write(players.team_rosters(d), out / "_all__rosters.parquet")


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
    if raw_seasons(pbp_dir) and not (out / "_all__rosters.parquet").exists():
        return "rosters missing"                         # F5 Time Machine (gamelog_player'dan; F1 meta sürümü aynı kalsa da)
    if pbp_seasons(pbp_dir):
        if _model_version(out / MODEL_FILE) != F2_VERSION or not (out / WW_FILE).exists():
            return "f2 model missing or stale"
    if pbp_seasons(pbp_dir):
        f4 = _read_json(out / F4_META)
        if not f4 or f4.get("version") != DERIVE_VERSION or f4.get("steps") != sorted(F4_STEPS):
            return "f4 missing or stale"
    if list(pbp_dir.glob("*__rotation.parquet")):
        f3 = _read_json(out / F3_META)
        if not f3 or f3.get("version") != DERIVE_VERSION:
            return "f3 missing or stale"
        from . import minutes_rule
        from .store import Store as _Store
        if minutes_rule.pending_eval(_Store(pbp_dir), out):
            return "minutes rule evaluation pending"
        if f3_minutes_stale(out, sorted({p.name.split("__")[0] for p in pbp_dir.glob("*__rotation.parquet")}), f3):
            return "f3 stale (minutes rule)"
        rp = _read_json(out / RAPM_META)
        if not rp or rp.get("version") != RAPM_VERSION or not (out / RAPM_FILE).exists():
            return "rapm missing or stale"
        prog = rapm_progress(pbp_dir, out)
        if prog["pending"]:
            return f"rapm incomplete ({prog['done']}/{prog['total']})"
        try:
            from . import rotation_audit
            if rotation_audit.pending(pbp_dir):
                return "rotation audit pending"            # RAPM bitti; rotasyon dakika kuralı ölçümü (kural değişmez) henüz yok
            from . import rotation_study
            if rotation_study.pending(pbp_dir):
                return "rotation study pending"            # kural önerisi simülasyonu / duyarlılık (uygulanmaz)
        except Exception:                                  # noqa: BLE001
            pass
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


def _season_pbp(store, season: str, columns: list[str] | None = None, extra: set | None = None) -> tuple[pd.DataFrame, dict]:
    """Sezonun pbp'si, YALNIZ doğrulanmış (done) maçlarla. coverage: kullanılan / toplam maç. columns: sütun budama (RAPM/F3 dilimleme)."""
    pbp = store.read_table(season, "pbp", columns=columns)
    if pbp.empty:
        return pbp, {"games": 0, "used": 0}
    pbp = pbp.copy()
    pbp["gameId"] = pbp["gameId"].astype(str).str.zfill(10)
    total = pbp["gameId"].nunique()
    sm = store.status_map(season, "pbp")
    if sm:
        ok = {str(g).zfill(10) for g, r in sm.items() if r["status"] == "done"} | {str(g).zfill(10) for g in (extra or ())}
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
        metrics[s] = f2.game_metrics(d)
        pn, _ = _name_maps(pbp_dir, s)                      # diskteki pbp'de playerName yok → kutu kaydından
        ev, cl = f2.wpa_events(d, pbp), f2.closers(d, pbp)
        if pn:
            ev["player"] = ev["person_id"].map(pn).fillna(ev["player"])
            cl["player"] = cl["person_id"].map(pn).fillna(cl["player"])
        _write(ev, out / f"{s}__wpa_events.parquet")
        _write(cl, out / f"{s}__closers.parquet")
        log(f"f2 {s}: {len(metrics[s])} games")

    if full:
        allm = pd.concat(list(metrics.values()), ignore_index=True) if metrics else pd.DataFrame()
        fq = f2.feature_quantiles(allm) if len(allm) else {}
        allc = f2.composite(allm, fq) if len(allm) else pd.Series(dtype=float)
        quant = f2.quantiles_of(allc)
        _write_json({"quantiles": quant, "features": fq, "games": int(len(allc)), "version": F2_VERSION}, ww_path)
    else:
        ww = json.loads(ww_path.read_text(encoding="utf-8"))
        quant, fq = ww["quantiles"], ww["features"]
    for s, m in metrics.items():
        m["composite"] = f2.composite(m, fq).round(4)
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


# ── F3: beşli / ikili / üçlü / on-off / kapatan beşli / arketip uyumu ─────────

F3_META = "_f3_meta.json"


def _keystr(t) -> str:
    return "-".join(str(int(x)) for x in t)


def _name_maps(pbp_dir: Path, season: str) -> tuple[dict, dict]:
    pn, tn = {}, {}
    p = pbp_dir / f"{season}__gamelog_player.parquet"
    if p.exists():
        d = pd.read_parquet(p, columns=["PLAYER_ID", "PLAYER_NAME"]).drop_duplicates("PLAYER_ID")
        pn = dict(zip(d["PLAYER_ID"].astype(int), d["PLAYER_NAME"]))
    p = pbp_dir / f"{season}__gamelog_team.parquet"
    if p.exists():
        d = pd.read_parquet(p, columns=["TEAM_ID", "TEAM_ABBREVIATION"]).drop_duplicates("TEAM_ID")
        tn = dict(zip(d["TEAM_ID"].astype(int), d["TEAM_ABBREVIATION"]))
    return pn, tn


# prepare_events + event_points'in okuduğu pbp sütunları (dilimleme yalnız bunlara bakar; geri kalanı okumak boşa G/Ç + bellek)
_SEG_PBP_COLS = ["gameId", "actionNumber", "clock", "period", "actionType", "subType", "description", "shotResult", "isFieldGoal",
                 "shotValue", "scoreHome", "scoreAway", "teamId"]


class BudgetExceeded(Exception):
    """Sezon içi (maç döngüsünde) zaman sınırı: o ana kadarki dilimler kısmi dosyaya yazılır, sonraki koşu oradan sürer."""


HEARTBEAT_FILE = "_rapm_heartbeat.json"
MAX_BLAS_THREADS = 4


def effective_cpus() -> int:
    """Konteynerin GERÇEK CPU payı: os.cpu_count() sunucudaki tüm çekirdekleri (ör. 48) gösterir, cgroup kotası çok daha azı
    verebilir; BLAS 48 thread açıp küçük kotada birbirini bekletir (aşırı abonelik). cgroup v2 cpu.max / v1 quota ve affinity'ye bakar."""
    import os
    n = os.cpu_count() or 1
    try:
        n = min(n, len(os.sched_getaffinity(0)))
    except Exception:                                      # noqa: BLE001
        pass
    for path, parse in (("/sys/fs/cgroup/cpu.max", None), ("/sys/fs/cgroup/cpu/cpu.cfs_quota_us", "v1")):
        try:
            txt = Path(path).read_text().split()
            if parse is None:
                if txt[0] != "max":
                    n = min(n, max(1, int(-(-int(txt[0]) // int(txt[1])))))
            else:
                q = int(txt[0]); per = int(Path("/sys/fs/cgroup/cpu/cpu.cfs_period_us").read_text())
                if q > 0:
                    n = min(n, max(1, int(-(-q // per))))
        except Exception:                                  # noqa: BLE001
            continue
    return max(1, n)


def blas_info() -> list[dict]:
    """Şu an UYGULANAN BLAS/OpenMP thread sayıları (threadpoolctl; kütüphane adı + thread)."""
    try:
        from threadpoolctl import threadpool_info
        return [{"api": i.get("user_api"), "lib": i.get("internal_api"), "threads": i.get("num_threads")} for i in threadpool_info()]
    except Exception:                                      # noqa: BLE001
        return []


def blas_limit():
    """BLAS thread sayısını min(gerçek CPU payı, MAX_BLAS_THREADS) ile sınırla (threadpoolctl varsa; yoksa etkisiz bağlam)."""
    import contextlib
    try:
        from threadpoolctl import threadpool_limits
        return threadpool_limits(limits=min(effective_cpus(), MAX_BLAS_THREADS), user_api="blas")
    except Exception:                                      # noqa: BLE001
        return contextlib.nullcontext()


def make_beat(out: Path, run_started: float):
    """Kalp atışı: RAPM koşusu bitmeden de görünsün (sync-health). Küçük json, atomik; adım değişiminde hemen, aynı adımda ≥3 sn arayla.
    Alanlar: season, step, games_done/games_total, run_started_at, step_started_at, updated_at (epoch sn)."""
    import time
    state = {"last": 0.0, "step": None}

    def beat(season=None, step=None, **kw):
        now = time.time()
        if step == state["step"] and now - state["last"] < 3.0:
            return
        if step != state["step"]:
            state["step_started_at"] = now
        state.update({"last": now, "step": step})
        try:
            _write_json({"season": season, "step": step, "run_started_at": run_started, "step_started_at": state.get("step_started_at", now),
                         "updated_at": now, **kw}, out / HEARTBEAT_FILE)
        except Exception:                                  # noqa: BLE001 — kalp atışı asla işi düşürmesin
            pass
    return beat


def _season_segments(pbp_dir: Path, season: str, store, timing: dict | None = None, deadline: float | None = None,
                     partial: Path | None = None, beat=None, extra_games: set | None = None):
    """Sezonun beşli dilimleri (yalnız pbp VE rotasyonu doğrulanmış maçlar). (segs, games, rotation_total) ya da
    (None, reason, 0): F3 ve RAPM aynı kaynağı kullanır. timing (ms) ve sayaçlar doldurulur; deadline (time.time()) aşılırsa
    BudgetExceeded (partial verilmişse biten maçların dilimleri oraya yazılır ve sonraki çağrıda atlanır)."""
    import time
    from . import lineups as L
    tm = timing if timing is not None else {}
    beat = beat or (lambda *a, **k: None)
    beat(season, "read_rotation")
    t = time.time()
    rot = store.read_table(season, "rotation")
    tm["read_rotation_ms"] = int((time.time() - t) * 1000); t = time.time()
    beat(season, "read_pbp")
    if extra_games is None:                                              # dakika kuralı: tek nedeni dakika olan maçlar kabul (minutes_rule.py)
        from . import minutes_rule
        extra_games = minutes_rule.accepted_ids(store, season, derived_dir(pbp_dir), deadline)
        tm["accepted_by_minutes_rule"] = len(extra_games)
    pbp, cov = _season_pbp(store, season, _SEG_PBP_COLS, extra_games)
    tm["read_pbp_ms"] = int((time.time() - t) * 1000); t = time.time()
    tm["rotation_rows"], tm["pbp_rows"] = int(len(rot)), int(len(pbp))
    tm["pbp_parts"] = len(store._parts(season, "pbp")); tm["rotation_parts"] = len(store._parts(season, "rotation"))
    if rot.empty or pbp.empty:
        return None, "no rotation/pbp", 0
    rot = rot.copy()
    rot["GAME_ID"] = rot["GAME_ID"].astype(str).str.zfill(10)
    sm = store.status_map(season, "rotation")
    total = rot["GAME_ID"].nunique()
    if sm:
        ok = {str(g).zfill(10) for g, r in sm.items() if r["status"] == "done"} | {str(g).zfill(10) for g in (extra_games or ())}
        rot = rot[rot["GAME_ID"].isin(ok)]
    games = sorted(set(rot["GAME_ID"]) & set(pbp["gameId"]))
    beat(season, "prep")
    rg = {g: d for g, d in rot.groupby("GAME_ID")}
    pg = {g: d for g, d in pbp.groupby("gameId")}
    tm["prep_ms"] = int((time.time() - t) * 1000); t = time.time()
    done_frames, done_ids = [], set()
    if partial is not None and partial.exists():                         # önceki (bütçeyle kesilen) koşunun biten maçları
        pf = pd.read_parquet(partial)
        done_frames, done_ids = [pf], set(pf["game_id"].astype(str))
        tm["resumed_games"] = len(done_ids)
    segs = []
    for k, g in enumerate(games):
        if str(g) in done_ids:
            continue
        if deadline is not None and time.time() > deadline:
            if partial is not None:
                part = pd.concat(done_frames + [x for x in segs if len(x)], ignore_index=True) if (done_frames or segs) else pd.DataFrame()
                if len(part):
                    _write(part, partial)
            raise BudgetExceeded(f"{season}: {k}/{len(games)} games sliced")
        segs.append(L.game_segments(rg[g], pg[g]))
        beat(season, "slicing", games_done=k + 1, games_total=len(games))
    tm["segments_ms"] = int((time.time() - t) * 1000); tm["games"] = len(games)
    allseg = done_frames + [x for x in segs if len(x)]
    out_segs = pd.concat(allseg, ignore_index=True) if allseg else pd.DataFrame()
    if out_segs.empty:
        return None, "no usable games", int(total)
    return out_segs, games, int(total)


def build_f3_season(pbp_dir: Path | str, season: str, out_dir: Path | str | None = None,
                    arch: dict | None = None, store=None) -> dict:
    """Bir sezonun beşli/ikili/üçlü/on-off/arketip-uyum tablolarını yazar. Yalnız pbp VE rotasyonu doğrulanmış
    (done) maçlar kullanılır; coverage döner. Rotasyon/pbp yoksa dosya yazmaz.
    Ayrıca RAPM gözlemlerini (`{season}__rapm_obs.parquet`) yazar: dilimler bir daha hesaplanmasın."""
    from . import lineups as L
    from . import rapm
    from .store import Store

    pbp_dir = Path(pbp_dir)
    out = Path(out_dir) if out_dir else derived_dir(pbp_dir)
    store = store or Store(pbp_dir)
    segs, games, total = _season_segments(pbp_dir, season, store)
    if segs is None:
        return {"season": season, "skipped": games}
    _write(rapm.observations(segs), out / f"{season}__rapm_obs.parquet")
    lin = L.aggregate_lineups(segs)
    pn, tn = _name_maps(pbp_dir, season)
    lo = lin.copy()
    lo["team"] = lo["team_id"].map(tn)
    lo["names"] = lo["players"].map(lambda t: " | ".join(str(pn.get(int(p), p)) for p in t))
    lo["players"] = lo["players"].map(_keystr)
    _write(lo, out / f"{season}__lineups.parquet")
    for k, name in ((2, "duos"), (3, "trios")):
        g = L.expand(lin, k)
        g["team"] = g["team_id"].map(tn)
        g["names"] = g["group"].map(lambda t: " | ".join(str(pn.get(int(p), p)) for p in t))
        if arch:
            fit = L.archetype_fit(g, arch, k)
            _write(fit, out / f"{season}__arch_fit_{name}.parquet")
        g["group"] = g["group"].map(_keystr)
        _write(g, out / f"{season}__{name}.parquet")
    oo = L.on_off(lin)
    oo["name"] = oo["person_id"].map(pn)
    oo["team"] = oo["team_id"].map(tn)
    _write(oo, out / f"{season}__onoff.parquet")
    return {"season": season, "games": len(games), "rotation_games": int(total), "lineups": int(len(lin)),
            "coverage": {"used": len(games), "games": int(total)}, "archetypes": bool(arch)}


def f3_minutes_stale(out: Path, avail: list[str], meta: dict | None) -> list[str]:
    """Kabul edilen maçı olup F3'ü bu kural sürümüyle üretilmemiş sezonlar."""
    from . import minutes_rule
    done = (meta or {}).get("minutes_rule", {})
    return [s for s in minutes_rule.affected(out, avail) if done.get(s) != minutes_rule.MINUTES_RULE_VERSION]


def build_f3(pbp_dir: Path | str, out_dir: Path | str | None = None, seasons: list[str] | None = None,
             log=lambda m: None, arch_loader=None) -> dict:
    """seasons=None → rotasyonu olan tüm sezonlar (ilk tur / sürüm değişimi); liste → yalnız onlar."""
    from .store import Store

    pbp_dir = Path(pbp_dir)
    out = Path(out_dir) if out_dir else derived_dir(pbp_dir)
    avail = sorted({p.name.split("__")[0] for p in pbp_dir.glob("*__rotation.parquet")}
                   | ({p.name.split("__")[0] for p in (pbp_dir / "_parts").glob("*__rotation__*.parquet")}
                      if (pbp_dir / "_parts").exists() else set()))
    if not avail:
        return {"ok": True, "skipped": "no raw rotation"}
    meta = _read_json(out / F3_META)
    full = seasons is None or not meta or meta.get("version") != DERIVE_VERSION
    store = Store(pbp_dir)
    from . import minutes_rule
    minutes_rule.ensure_evaluated(store, out)                            # kabul edilecek maçlar (önbellekli; sqlite + küçük json)
    stale = f3_minutes_stale(out, avail, meta)
    targets = avail if full else sorted(set(s for s in seasons if s in avail) | set(stale))
    loader = arch_loader or __import__("src.pbp.common", fromlist=["x"]).load_archetype_map
    done, cov = {}, {}
    for s in targets:
        res = build_f3_season(pbp_dir, s, out, arch=loader(s), store=store)
        if "skipped" not in res:
            done[s], cov[s] = res, res["coverage"]
            log(f"f3 {s}: {res['games']} games")
    prev = {} if full else (meta or {})
    built = sorted(set(prev.get("seasons_built", [])) | set(done))
    _write_json({"version": DERIVE_VERSION, "seasons_built": built, "coverage": {**prev.get("coverage", {}), **cov},
                 "archetype_seasons": sorted(set(prev.get("archetype_seasons", [])) | {s for s, r in done.items() if r["archetypes"]}),
                 "minutes_rule": {**prev.get("minutes_rule", {}), **{s: minutes_rule.MINUTES_RULE_VERSION for s in done}},
                 "built_at": pd.Timestamp.now("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")}, out / F3_META)
    return {"ok": True, "full": full, "seasons": len(done), "games": int(sum(r["games"] for r in done.values()))}


# ── B3: RAPM (hücum/savunma ayrı, geçen sezon prior'lı ridge) ───────────────────

RAPM_META = "_rapm_meta.json"
RAPM_VERSION = "1"
RAPM_FILE = "_all__rapm.parquet"


def _prev_season(season: str) -> str:
    y = int(season[:4]) - 1
    return f"{y}-{(y + 1) % 100:02d}"


def _season_obs(pbp_dir: Path, season: str, out: Path, store, timing: dict | None = None, deadline: float | None = None, beat=None):
    """Sezonun RAPM gözlemleri: F3'ün yazdığı dosya varsa oradan, yoksa dilimlerden yeniden (ve yazar).
    Kesilen (deadline) koşu kısmi dilimleri `{season}__rapm_segs_partial.parquet`'e yazar; sonraki koşu kaldığı maçtan sürer."""
    import time
    from . import rapm
    tm = timing if timing is not None else {}
    p = out / f"{season}__rapm_obs.parquet"
    if p.exists():
        t = time.time()
        o = pd.read_parquet(p)
        tm["obs_cached_ms"] = int((time.time() - t) * 1000)
        return o
    partial = out / f"{season}__rapm_segs_partial.parquet"
    segs, _, _ = _season_segments(pbp_dir, season, store, tm, deadline, partial, beat)
    if segs is None:
        return None
    if beat:
        beat(season, "observations")
    t = time.time()
    obs = rapm.observations(segs)
    _write(obs, p)
    partial.unlink(missing_ok=True)
    tm["observations_ms"] = int((time.time() - t) * 1000)
    return obs


def _read_games(out: Path):
    p = out / "_all__games.parquet"
    return pd.read_parquet(p) if p.exists() else None


def rapm_minutes_stale(out: Path, avail: list[str], meta: dict | None) -> list[str]:
    """Dakika kuralı sürümüyle üretilmemiş RAPM sezonları: ilk etkilenen sezondan SONRAKİ HER sezon da (prior geçen sezonun RAPM'inden
    geldiği için zincir değişir). Etkilenen sezon yoksa boş."""
    from . import minutes_rule
    ver = minutes_rule.MINUTES_RULE_VERSION
    st = (meta or {}).get("stats", {})
    built = set((meta or {}).get("seasons_built", [])) - set((meta or {}).get("seasons_skipped", []))    # atlanan sezon sonsuza dek beklemesin
    aff = minutes_rule.affected(out, avail)
    if not aff:
        return []
    first = min(aff)                                      # hepsi içinden: son etkilenen sezondan sonra kesilen tur zinciri yarım bırakmasın
    return [s for s in avail if s >= first and s in built and (st.get(s) or {}).get("minutes_rule") != ver]


def rapm_progress(pbp_dir: Path | str, out_dir: Path | str | None = None) -> dict:
    """RAPM ilerlemesi: {"done": biten sezon, "total": rotasyonlu sezon, "pending": [...]}. Biten = bu RAPM_VERSION ile üretilmiş
    ya da kullanılamaz diye atlanmış (tekrar denenmez). sync-health pbp.derived ve needs_rebuild bunu okur."""
    pbp_dir = Path(pbp_dir)
    out = Path(out_dir) if out_dir else derived_dir(pbp_dir)
    avail = _rotation_seasons(pbp_dir)
    meta = _read_json(out / RAPM_META)
    ok = bool(meta) and meta.get("version") == RAPM_VERSION and (out / RAPM_FILE).exists()
    done = (set(meta.get("seasons_built", [])) | set(meta.get("seasons_skipped", []))) if ok else set()
    pending = [s for s in avail if s not in done]
    if ok:
        pending = sorted(set(pending) | set(rapm_minutes_stale(out, avail, meta)))
    return {"done": len(avail) - len(pending), "total": len(avail), "pending": pending}


def _rotation_seasons(pbp_dir: Path) -> list[str]:
    return sorted({p.name.split("__")[0] for p in pbp_dir.glob("*__rotation.parquet")}
                  | ({p.name.split("__")[0] for p in (pbp_dir / "_parts").glob("*__rotation__*.parquet")}
                     if (pbp_dir / "_parts").exists() else set()))


def build_rapm(pbp_dir: Path | str, out_dir: Path | str | None = None, seasons: list[str] | None = None,
               log=lambda m: None, budget_s: float | None = None, hard_s: float | None = None) -> dict:
    """RAPM türetmesi — SEZON BAŞINA KONTROL NOKTASI: her sezon bitince `_all__rapm.parquet` + meta atomik yazılır; yeniden
    başlayınca aynı RAPM_VERSION ile biten sezonlar atlanır, kalan yerden sürer (eskiden yeniye; her sezon öncekinin RAPM'ini
    prior alır). Hedef = `seasons` (ör. son sezon, her seferinde yeniden) ∪ henüz bitmemiş tüm sezonlar. `seasons=None` →
    yalnız bitmemişler. Sürüm değiştiyse baştan. `budget_s`: dolunca (yeni sezona başlamadan) temiz çıkar; `complete` False döner.
    `hard_s`: SEZON İÇİ sınır (maç döngüsü): aşılırsa kısmi dilimler yazılıp temiz çıkılır, sonraki koşu kaldığı maçtan sürer (tek sezon
    bütçeyi aşıp kilidi uzun tutmasın). Her sezonun adım süreleri (ms) stats[sezon]['ms'] altında."""
    import time
    from . import rapm
    from .store import Store

    pbp_dir = Path(pbp_dir)
    out = Path(out_dir) if out_dir else derived_dir(pbp_dir)
    avail = _rotation_seasons(pbp_dir)
    if not avail:
        return {"ok": True, "skipped": "no raw rotation"}
    t0 = time.time()
    meta = _read_json(out / RAPM_META) or {}
    fresh = meta.get("version") != RAPM_VERSION or not (out / RAPM_FILE).exists()
    prevm = {} if fresh else meta
    built = set(prevm.get("seasons_built", []))
    skipped = set(prevm.get("seasons_skipped", []))
    stats = dict(prevm.get("stats", {}))
    cur = pd.DataFrame() if fresh else pd.read_parquet(out / RAPM_FILE)
    store = Store(pbp_dir)
    from . import minutes_rule
    minutes_rule.ensure_evaluated(store, out)
    stale = [] if fresh else rapm_minutes_stale(out, avail, meta)
    want = set(s for s in (seasons or []) if s in avail) | {s for s in avail if s not in built and s not in skipped} | set(stale)
    targets = sorted(want)
    f3m = (_read_json(out / F3_META) or {}).get("minutes_rule", {})
    aff_now = minutes_rule.affected(out, avail)
    n_new, stopped = 0, False
    beat = make_beat(out, t0)

    def checkpoint(parquet=True):
        if parquet:
            allf = cur.sort_values(["season", "rank"]).reset_index(drop=True) if len(cur) else cur
            _write(allf, out / RAPM_FILE)
        _write_json({"version": RAPM_VERSION, "seasons_built": sorted(built), "seasons_skipped": sorted(skipped), "stats": stats,
                     "built_at": pd.Timestamp.now("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")}, out / RAPM_META)

    for s in targets:
        if budget_s is not None and n_new > 0 and time.time() - t0 > budget_s:
            stopped = True
            break
        tm: dict = {}
        ts = time.time()
        if s in aff_now and f3m.get(s) != minutes_rule.MINUTES_RULE_VERSION:      # F3 bu sezonu yeni kuralla yazmamış: eski gözlem dosyası atılır
            (out / f"{s}__rapm_obs.parquet").unlink(missing_ok=True)
            (out / f"{s}__rapm_segs_partial.parquet").unlink(missing_ok=True)
        try:
            obs = _season_obs(pbp_dir, s, out, store, tm, deadline=(t0 + hard_s) if hard_s else None, beat=beat)
        except BudgetExceeded as exc:
            stopped = True
            log(f"rapm {s}: hard limit — {exc}")
            break
        if obs is None or obs.empty:
            skipped.add(s)
            continue
        pv = cur[cur["season"] == _prev_season(s)] if len(cur) else None
        prior_O = dict(zip(pv["person_id"], pv["O"])) if pv is not None and len(pv) else None
        prior_D = dict(zip(pv["person_id"], pv["D"])) if pv is not None and len(pv) else None
        beat(s, "fit", obs_rows=int(len(obs)))
        t = time.time()
        try:
            with blas_limit():
                tm["blas"] = blas_info()                      # UYGULANAN thread sayısı (sınırın gerçekten tutup tutmadığı)
                res = rapm.fit(obs, prior_O, prior_D, deadline=(t0 + hard_s) if hard_s else None,
                               progress=lambda i, n: beat(s, "fit", obs_rows=int(len(obs)), fit_combo=i, fit_combos=n))
        except rapm.FitBudgetExceeded as exc:
            stopped = True
            log(f"rapm {s}: hard limit in fit — {exc}")
            break
        tm["fit_ms"] = int((time.time() - t) * 1000)
        tm["fit_detail"] = res.get("timing")                  # normal/solve/predict ms, çözüm sayısı
        pn, tn = _name_maps(pbp_dir, s)
        fr = rapm.to_frame(res, obs, s, pn, tn)
        cur = pd.concat([cur[cur["season"] != s] if len(cur) else cur, fr], ignore_index=True)
        built.add(s)
        skipped.discard(s)
        tm["total_ms"] = int((time.time() - ts) * 1000)
        stats[s] = {"lam": res["lam"], "prior_scale": res["prior_scale"], "cv_mse": res["cv_mse"], "null_mse": res["null_mse"],
                    "r2": res["r2"], "players": int(len(fr)), "obs": res["n_obs"], "games": int(obs["game_id"].nunique()), "ms": tm,
                    "minutes_rule": minutes_rule.MINUTES_RULE_VERSION, "accepted_by_minutes_rule": int(aff_now.get(s, 0))}
        try:                                                  # takvim maçının kaçı neden dışarıda (yalnız sqlite; ucuz)
            from . import coverage as _cov
            gm = _read_games(out)
            stats[s]["coverage"] = _cov.season_coverage(store, s, gm)
        except Exception as exc:                          # noqa: BLE001
            stats[s]["coverage"] = {"error": f"{type(exc).__name__}: {exc}"}
        beat(s, "write")
        t = time.time()
        checkpoint()                                        # sezon biter bitmez diske (atomik); yeniden başlama buradan sürer
        stats[s]["ms"]["write_ms"] = int((time.time() - t) * 1000)
        checkpoint(parquet=False)                           # write_ms'i meta'ya da yaz (küçük json)
        n_new += 1
        log(f"rapm {s}: {len(fr)} players, lam={res['lam']}, r2={res['r2']}, ms={tm}")
    if n_new == 0 and not skipped - set(prevm.get("seasons_skipped", [])):
        if stopped:
            return {"ok": True, "seasons": 0, "complete": False, "stopped_by_budget": True, "partial": True,
                    **{k: v for k, v in rapm_progress(pbp_dir, out).items() if k != "pending"}}
        if fresh:
            return {"ok": True, "skipped": "no usable seasons"}
        return {"ok": True, "seasons": 0, "complete": not stopped, **{k: v for k, v in rapm_progress(pbp_dir, out).items() if k != "pending"}}
    if skipped - set(prevm.get("seasons_skipped", [])) and n_new == 0:
        checkpoint()
    beat(None, "idle")
    prog = rapm_progress(pbp_dir, out)
    return {"ok": True, "full": fresh, "seasons": n_new, "players": int(cur[cur["season"].isin(built)].shape[0]) if len(cur) else 0,
            "complete": not prog["pending"], "done": prog["done"], "total": prog["total"], "stopped_by_budget": stopped,
            "ms": int((time.time() - t0) * 1000)}


def _read_json(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    except Exception:                                   # noqa: BLE001
        return None


# ── F4: pbp'den türeyen keşif tabloları (sezon başına tek geçiş; adımlar kayıt defterinde) ─────────

F4_META = "_f4_meta.json"


def _f4_assists(pbp, ctx):
    from . import network
    net = network.aggregate_edges(network.assist_edges(pbp, ctx.get("players")))
    pn = ctx["pn"]
    net["passer"] = net["passer_id"].map(pn)
    net["scorer"] = net["scorer_id"].map(pn)
    net["team"] = net["team_id"].map(ctx["tn"])
    res = {"assists": net}
    if ctx.get("arch"):
        res["assist_arch"] = network.archetype_network(net, ctx["arch"])
    return res


def _f4_shots(pbp, ctx):
    from . import shots
    sh = shots.shot_rows(pbp)
    pn = ctx["pn"]
    moves = shots.signature_moves(sh)
    moves["player"] = moves["person_id"].map(pn)
    hexes = shots.shot_hex(sh)
    hexes["player"] = hexes["person_id"].map(pn)
    return {"moves": moves, "shot_hex": hexes}


def _f4_free_throws(pbp, ctx):
    from . import freethrows
    ft = freethrows.summarize(freethrows.free_throw_rows(pbp))
    ft["player"] = ft["person_id"].map(ctx["pn"])
    return {"free_throws": ft}


def _f4_xpts(pbp, ctx):
    from . import shots, xpts
    cells = xpts.expected(xpts.prepare(shots.shot_rows(pbp)))
    g = xpts.by_group(cells)
    g["player"] = g["person_id"].map(ctx["pn"])
    return {"shot_xpts": g, "shot_xpts_hex": xpts.by_hex(cells)}


F4_STEPS = {"assists": _f4_assists, "shots": _f4_shots, "free_throws": _f4_free_throws, "xpts": _f4_xpts}


def build_f4_season(pbp_dir: Path | str, season: str, out_dir: Path | str | None = None, arch: dict | None = None,
                    store=None, steps: list[str] | None = None) -> dict:
    from .store import Store
    pbp_dir = Path(pbp_dir)
    out = Path(out_dir) if out_dir else derived_dir(pbp_dir)
    store = store or Store(pbp_dir)
    pbp, cov = _season_pbp(store, season)
    if pbp.empty:
        return {"season": season, "skipped": "no pbp"}
    pn, tn = _name_maps(pbp_dir, season)
    pp = pbp_dir / f"{season}__gamelog_player.parquet"
    players = pd.read_parquet(pp, columns=["GAME_ID", "TEAM_ID", "PLAYER_ID", "PLAYER_NAME"]) if pp.exists() else None
    ctx = {"pn": pn, "tn": tn, "arch": arch, "season": season, "players": players}
    written = {}
    for name in steps or list(F4_STEPS):
        for suffix, df in F4_STEPS[name](pbp, ctx).items():
            _write(df, out / f"{season}__{suffix}.parquet")
            written[suffix] = int(len(df))
    return {"season": season, "coverage": cov, "written": written, "archetypes": bool(arch)}


def build_f4(pbp_dir: Path | str, out_dir: Path | str | None = None, seasons: list[str] | None = None,
             log=lambda m: None, arch_loader=None) -> dict:
    pbp_dir = Path(pbp_dir)
    out = Path(out_dir) if out_dir else derived_dir(pbp_dir)
    avail = pbp_seasons(pbp_dir)
    if not avail:
        return {"ok": True, "skipped": "no raw pbp"}
    meta = _read_json(out / F4_META)
    full = seasons is None or not meta or meta.get("version") != DERIVE_VERSION
    # Yeni adım eklendi (sürüm aynı): TÜM sezonlarda yalnız EKSİK adımlar koşar (pahalı asist ağı yeniden kurulmaz);
    # istenen sezonlarda (genelde en yeni) tüm adımlar yenilenir.
    missing_steps = [] if full else sorted(set(F4_STEPS) - set(meta.get("steps", [])))
    wanted = set(seasons or [])
    targets = avail if (full or missing_steps) else [s for s in seasons if s in avail]
    loader = arch_loader or __import__("src.pbp.common", fromlist=["x"]).load_archetype_map
    from .store import Store
    store = Store(pbp_dir)
    done, cov = {}, {}
    for s in targets:
        steps = missing_steps if (missing_steps and s not in wanted) else None
        r = build_f4_season(pbp_dir, s, out, arch=loader(s), store=store, steps=steps)
        if "skipped" not in r:
            done[s], cov[s] = r, r["coverage"]
            log(f"f4 {s}: {r['written']}")
    prev = {} if full else (meta or {})
    _write_json({"version": DERIVE_VERSION, "steps": sorted(F4_STEPS),
                 "seasons_built": sorted(set(prev.get("seasons_built", [])) | set(done)),
                 "archetype_seasons": sorted(set(prev.get("archetype_seasons", [])) | {
                     s for s, r in done.items() if r["archetypes"] and (full or not missing_steps or s in wanted)}),
                 "coverage": {**prev.get("coverage", {}), **cov},
                 "built_at": pd.Timestamp.now("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")}, out / F4_META)
    return {"ok": True, "full": full, "seasons": len(done)}
