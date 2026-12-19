#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Big Games denge ızgara aracı: match.py sabitlerini ızgara olarak dener, denge metriklerini tabloya yazar.

Sabitleri DEĞİŞTİRMEZ (yalnız süreç içinde geçici override); sonuç tablosundan seçim insanındır.

Örnek:
  python scripts/bigg_tune.py --grid LINEUP_W=0.8,1.0 DEF_W=1.0,1.2 CLASS_USAGE.carrier=1.2,1.45 \\
      --n 2000 --lr 400 --workers 4 --md

Metrikler (her kombinasyon): sınıf başına kazanma oranı (carrier/finisher/defense/system), maks. sapma (|oran−0.5|),
Efsane-ağırlıklı vs Rotasyon oranı, hedefleri tutuyor mu (OK). Dönem ort. statü farkı sabitlerden bağımsızdır, bir kez yazılır.
Ayarlanabilir: SALARY_CAP, LINEUP_W, DEF_W, CHEM_W, AFF_W, P_SLOPE, FINISH_BONUS, SYSTEM_AURA, CLASS_USAGE.<sınıf>
(match modülündeki herhangi bir sayısal sabit de verilebilir).
"""

from __future__ import annotations

import argparse
import itertools
import multiprocessing as mp
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, ROOT.as_posix())

from src.arcade import balance as B  # noqa: E402
from src.arcade import cards as C  # noqa: E402
from src.arcade import match as M  # noqa: E402

CHUNK = 250          # bir iş parçasındaki maç sayısı (paralel dağıtım birimi)
_POOL = None
_DEFAULTS = {}


def _init(season):
    global _POOL
    _POOL = C.build_cards(season)


def _get(name):
    if "." in name:
        a, k = name.split(".", 1)
        return getattr(M, a)[k]
    return getattr(M, name)


def _set(name, val):
    if "." in name:
        a, k = name.split(".", 1)
        getattr(M, a)[k] = val
    else:
        setattr(M, name, val)


def _apply(params):
    for k, v in params.items():
        _DEFAULTS.setdefault(k, _get(k))
        _set(k, v)


def _restore():
    for k, v in _DEFAULTS.items():
        _set(k, v)
    _DEFAULTS.clear()


def _task(args):
    params, kind, group, n, seed = args
    _apply(params)
    try:
        if kind == "class":
            w = B.class_win_rates(_POOL, n, seed, groups=(group,))[group] * n
        else:
            w = B.legend_vs_rotation(_POOL, n, seed, return_wins=True)
        return kind, group, round(w), n
    finally:
        _restore()


def parse_grid(items):
    grid = {}
    for it in items:
        k, _, vs = it.partition("=")
        if not vs:
            raise SystemExit(f"Bad grid item: {it}")
        _get(k)  # yoksa hata ver
        grid[k] = [float(v) if "." in v or "e" in v.lower() else int(v) for v in vs.split(",")]
    return grid


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--grid", nargs="*", default=[], help="NAME=v1,v2,... (boşsa yalnız mevcut sabitler ölçülür)")
    ap.add_argument("--n", type=int, default=2000, help="sınıf başına maç sayısı (toplam 4×n)")
    ap.add_argument("--lr", type=int, default=400, help="Efsane vs Rotasyon maç sayısı")
    ap.add_argument("--workers", type=int, default=max(1, (mp.cpu_count() or 2) - 1))
    ap.add_argument("--season", default="2025-26")
    ap.add_argument("--seed", default="tune")
    ap.add_argument("--md", action="store_true", help="Markdown tablo (varsayılan: düz metin)")
    a = ap.parse_args()

    grid = parse_grid(a.grid)
    names = list(grid)
    combos = [dict(zip(names, vs)) for vs in itertools.product(*grid.values())] or [{}]
    tasks, t0 = [], time.time()
    for ci, p in enumerate(combos):
        for g in B.GROUPS:
            for k in range(0, a.n, CHUNK):
                tasks.append((ci, (p, "class", g, min(CHUNK, a.n - k), f"{a.seed}#{k}")))
        for k in range(0, a.lr, CHUNK):
            tasks.append((ci, (p, "lr", None, min(CHUNK, a.lr - k), f"{a.seed}#{k}")))
    with mp.Pool(a.workers, initializer=_init, initargs=(a.season,)) as pool:
        res = pool.map(_task_wrap, tasks, chunksize=1)

    acc = [dict(class_w={g: 0 for g in B.GROUPS}, class_n={g: 0 for g in B.GROUPS}, lr_w=0, lr_n=0) for _ in combos]
    for ci, (kind, g, w, n) in res:
        if kind == "class":
            acc[ci]["class_w"][g] += w; acc[ci]["class_n"][g] += n
        else:
            acc[ci]["lr_w"] += w; acc[ci]["lr_n"] += n

    rows = []
    for p, ac in zip(combos, acc):
        rt = {g: ac["class_w"][g] / max(1, ac["class_n"][g]) for g in B.GROUPS}
        lr = ac["lr_w"] / max(1, ac["lr_n"])
        dev = max(abs(v - 0.5) for v in rt.values())
        rows.append((p, rt, dev, lr, dev <= 0.05 and lr <= 0.65))
    rows.sort(key=lambda r: (not r[4], r[2]))

    eras = B.era_means({s: C.build_cards(s) for s in ("1985-86", "2005-06", "2025-26")})
    hdr = names + [*B.GROUPS, "max_dev", "legend_vs_rot", "OK"]
    out = []
    for p, rt, dev, lr, ok in rows:
        out.append([p[k] for k in names] + [f"{rt[g]:.3f}" for g in B.GROUPS] + [f"{dev:.3f}", f"{lr:.3f}", "yes" if ok else "no"])
    if a.md:
        print("| " + " | ".join(hdr) + " |\n|" + "---|" * len(hdr))
        for r in out:
            print("| " + " | ".join(str(x) for x in r) + " |")
    else:
        w = [max(len(str(x)) for x in col) for col in zip(hdr, *out)]
        print("  ".join(h.ljust(n) for h, n in zip(hdr, w)))
        for r in out:
            print("  ".join(str(x).ljust(n) for x, n in zip(r, w)))
    print(f"\nEra mean stat: " + ", ".join(f"{k}={v:.2f}" for k, v in eras.items()) + f"  (spread {max(eras.values()) - min(eras.values()):.2f})")
    print(f"Combos: {len(combos)}  matches: {len(combos) * (4 * a.n + a.lr)}  workers: {a.workers}  time: {time.time() - t0:.0f}s")


def _task_wrap(t):
    ci, args = t
    return ci, _task(args)


if __name__ == "__main__":
    main()
