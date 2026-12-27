"""Sıfatlı etiketler (CANLI, ek alanlar): trait_adj / trait_adj2 / trait_est. primary_arch, skor, eşik, overall DEĞİŞMEZ.
Üretim src/build_trait_labels.py'de (önceden); burada yalnız OKUMA: mtime anahtarlı önbellek, istek anında ağır hesap YOK.
Kaynaklar: data/trait_labels.parquet (repo) + SEASON_DIR/trait_labels/live_old.parquet (1996-2012) + live_current.parquet (güncel sezon). Dosya yoksa o dönem sıfatsız, hata yok.
Anahtar: TRAIT_LABELS_ENABLED (varsayılan AÇIK; 0/false/no/off → ek alan HİÇ eklenmez, yanıt eski haliyle aynı).
Kapsam: NBA arketip dönen uçlar (yol önekleri aşağıda); G-League/NCAA/EuroLeague'de alan yok.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
from collections import OrderedDict
from pathlib import Path

import pandas as pd

from . import season_data

ROOT = Path(__file__).resolve().parent.parent
FLAG = "TRAIT_LABELS_ENABLED"
STATIC = ROOT / "data" / "trait_labels.parquet"
PREFIXES = ("/api/players", "/api/historical/", "/api/player/career", "/api/teams/", "/api/game/players", "/api/explore", "/api/lineup-compat", "/api/real-lineups", "/api/affinity")
_SEASON_RE = re.compile(r"^\d{4}-\d{2}$")
NAME_KEYS = ("name", "PLAYER_NAME", "player_name", "player")
TEAM_KEYS = ("team", "TEAM_ABBREVIATION")
_lock = threading.Lock()
_cache: dict = {"key": None, "by": {}, "n": 0, "seasons": [], "err": None}
TIMEOUT = 20 * 60


def enabled() -> bool:
    return os.environ.get(FLAG, "1").strip().lower() not in ("0", "false", "no", "off")


def _norm(s) -> str:
    from src.build_trait_labels import norm
    return norm(s)


def _files() -> list[Path]:
    d = Path(season_data.SEASON_DIR) / "trait_labels"
    return [STATIC, d / "live_old.parquet", d / "live_current.parquet"]


def _mt(p: Path):
    try:
        return p.stat().st_mtime_ns
    except OSError:
        return None


def _load() -> dict:
    """Önbellek: yalnız dosya mtime'ı değişince yeniden okunur. Bozuk dosya atlanır (hata sağlıkta görünür)."""
    key = tuple(_mt(p) for p in _files())
    with _lock:
        if _cache["key"] == key:
            return _cache
        by, n, err, seasons = {}, 0, None, set()
        for p in _files():
            if not p.exists():
                continue
            try:
                df = pd.read_parquet(p)
            except Exception as exc:                          # noqa: BLE001
                err = f"{p.name}: {type(exc).__name__}"
                continue
            # aynı sezon birden çok dosyada ise (static + current) sonraki dosya öncelikli
            for s in df["season"].unique():
                by.pop(s, None)
            for r in df.sort_values("gp").itertuples():       # gp artan: aynı isimde en çok oynayan sonda kalıp yazılır
                m = by.setdefault(r.season, {})
                val = (r.adj, r.adj2 or None, bool(r.est), r.arch)
                m[(r.nm, r.team)] = val
                m[(r.nm, None)] = val
                seasons.add(r.season)
            n += len(df)
        _cache.update(key=key, by=by, n=n, seasons=sorted(seasons), err=err)
        return _cache


def lookup(season: str, name: str, team: str | None = None):
    m = _load()["by"].get(season)
    if not m:
        return None
    nm = _norm(name)
    return m.get((nm, str(team) if team else None)) or m.get((nm, None))


def annotate(obj, season: str | None, name: str | None = None):
    """Yanıt ağacını gezer; adı + primary_arch'ı olan sözlüklere trait_* ekler (sezon: sözlükteki 'season' > bağlam)."""
    if isinstance(obj, list):
        for x in obj:
            annotate(x, season, name)
    elif isinstance(obj, dict):
        s = obj.get("season") if isinstance(obj.get("season"), str) and _SEASON_RE.match(obj.get("season")) else season
        nk = next((k for k in NAME_KEYS if isinstance(obj.get(k), str)), None)
        nm = obj[nk] if nk else name                           # kariyer zaman çizelgesi: ad üst sözlükte, sezon satırında yok
        if nm and obj.get("primary_arch") and "trait_adj" not in obj and s:
            tk = next((k for k in TEAM_KEYS if isinstance(obj.get(k), str)), None)
            v = lookup(s, nm, obj.get(tk) if tk else None)
            if v and v[3] != obj["primary_arch"]:                 # arketip yeni hesaplandı, sıfat henüz eski arketipe ait → yanlış/yasaklı çift gösterme
                v = None
            obj["trait_adj"], obj["trait_adj2"], obj["trait_est"] = (v[0], v[1], v[2]) if v else (None, None, False)
        for k, x in list(obj.items()):
            if isinstance(x, (list, dict)):
                annotate(x, s, nm)
    return obj


def context_season(path: str, query: dict) -> str | None:
    """Yol/sorgudan sezon; sezonsuz NBA uçları güncel sezon."""
    if not path.startswith(PREFIXES):
        return None
    m = re.match(r"^/api/historical/(\d{4}-\d{2})", path)
    if m:
        return m.group(1)
    if path.startswith("/api/real-lineups"):
        return season_data.LINEUP_SEASON                         # oyuncuların arketipi o sezonun skorlarından gelir
    if path.startswith("/api/players"):
        return season_data.current_season()                      # uç 'season' parametresini yok sayar: hep güncel sezon döner
    q = query.get("season")
    if q and _SEASON_RE.match(q):
        return q
    return season_data.current_season()


_BODY_MAX, _BODY_BYTES = 64, 512 * 1024                      # aynı yanıt gövdesi tekrar tekrar ayrıştırılmasın (yalnız küçük sonuçlar saklanır)
_bodies: OrderedDict = OrderedDict()


def annotate_body(body: bytes, gz: bool, path: str, query: dict) -> bytes:
    """JSON gövdesine ek alanları yazar. Sonuç (ham gövde + etiket dosyaları + sezon) anahtarıyla saklanır; içerik değişince anahtar da değişir."""
    raw = gzip.decompress(body) if gz else body
    season = context_season(path, query)
    key = (hashlib.blake2b(raw, digest_size=16).digest(), _load()["key"], season, gz)
    with _lock:
        hit = _bodies.get(key)
        if hit is not None:
            _bodies.move_to_end(key)
            return hit
    new = json.dumps(annotate(json.loads(raw), season), ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    if gz:
        new = gzip.compress(new, 5)
    if len(new) <= _BODY_BYTES:
        with _lock:
            _bodies[key] = new
            while len(_bodies) > _BODY_MAX:
                _bodies.popitem(last=False)
    return new


def health() -> dict:
    on = enabled()
    c = _load() if on else {"seasons": [], "n": 0, "err": None}
    d = Path(season_data.SEASON_DIR) / "trait_labels"
    cur = d / "live_current.parquet"
    st = None
    try:
        st = json.loads((d / "_live_status.json").read_text(encoding="utf-8"))
    except Exception:                                        # noqa: BLE001
        pass
    mt = _mt(cur)
    return {"enabled": on, "seasons": len(c["seasons"]), "players_with_adj": c["n"], "current_season_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(mt / 1e9)) if mt else None,
            "old_ready": (d / "live_old.parquet").exists(), "error": c["err"] or (st or {}).get("error"), "status": st}


def _status(ok: bool, what: str, err: str | None = None, **extra) -> None:
    try:
        d = Path(season_data.SEASON_DIR) / "trait_labels"
        d.mkdir(parents=True, exist_ok=True)
        tmp = d / "_live_status.json.tmp"
        tmp.write_text(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "ok": ok, "what": what, "error": err, **extra}), encoding="utf-8")
        os.replace(tmp, d / "_live_status.json")
    except Exception:                                        # noqa: BLE001
        pass


def _run(args: list[str], what: str, runner=None) -> dict:
    runner = runner or subprocess.run
    env = {**os.environ, **{k: "1" for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")}}
    try:
        proc = runner([sys.executable, "-m", "src.build_trait_labels", *args], capture_output=True, text=True, timeout=TIMEOUT, cwd=str(ROOT), env=env)
        lines = [ln for ln in (proc.stdout or "").splitlines() if ln.strip().startswith("{")]
        res = json.loads(lines[-1]) if lines else {"ok": False, "error": f"no summary (exit {proc.returncode}): {(proc.stderr or '')[-300:]}"}
    except subprocess.TimeoutExpired:
        res = {"ok": False, "error": "timed out"}
    except Exception as exc:                                 # noqa: BLE001
        res = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:300]}
    _status(bool(res.get("ok")), what, None if res.get("ok") else str(res.get("error"))[:300], summary=res.get("summary"))
    return res


def refresh_current(runner=None) -> dict | None:
    """nba_season yenilemesi SONRASI: güncel sezon static'te yoksa etiketi ayrı süreçte yeniden üretir (hata yutulmaz → _live_status.json + sağlık)."""
    if not enabled():
        return None
    s = season_data.current_season()
    from src.build_trait_labels import STATIC as _ST
    try:
        have = set(pd.read_parquet(_ST, columns=["season"])["season"].unique()) if _ST.exists() else set()
    except Exception:                                        # noqa: BLE001
        have = set()
    if s in have or not (Path(season_data.SEASON_DIR) / "trait_labels").parent.exists():
        return None
    return _run(["--current", s, "--out", str(season_data.SEASON_DIR)], f"current:{s}", runner)


def ensure_current(runner=None) -> dict | None:
    """Açılışta: güncel sezonun etiketi hiç üretilmemişse günlük turu bekleme (skor dosyası varsa). Kilit çağıranda."""
    if not enabled():
        return None
    s = season_data.current_season()
    if s in _load()["by"] or not season_data.season_file(s, "player_scores").exists():
        return None
    return refresh_current(runner)


def build_old(runner=None) -> dict | None:
    if not enabled():
        return None
    return _run(["--old", "--out", str(season_data.SEASON_DIR)], "old", runner)
