# -*- coding: utf-8 -*-
"""Rotasyon DAKİKA uyuşmazlığı kabul kuralı (rotation_study simülasyonunun AYNISI; RAPM/F3 maç seçimi bunu kullanır).

Kabul: rotasyon durumu 'mismatch' VE tek neden dakika (`min`; notta başka kural yok) VE pbp'si 'done' VE
  sahada hep 5 kişi + her takımda rotasyon/kutu dakika oranı ∈ [0.99, 1.01] + pbp olayı var ve sahada-olmayana yazılan olay yok
  + en büyük |rotasyon − kutu| ≤ 2.5 dk. Toleranslar sezona/maça göre DEĞİŞMEZ; başka uyuşmazlık türleri gevşetilmez.
Saklanan durum (`_backfill.sqlite`) DEĞİŞMEZ (RULES_VERSION'a dokunulmaz): kabul okuma anında uygulanır, sonuç
derived/{sezon}__minutes_rule.json'da önbelleklenir (sürüm + min-only maç sayısı anahtarı)."""
from __future__ import annotations

import json
import time
from pathlib import Path

import pandas as pd

MINUTES_RULE_VERSION = "1"
ACCEPT = {"ratio_lo": 0.99, "ratio_hi": 1.01, "max_diff_min": 2.5}


def accept_game(m: dict) -> tuple[bool, list[str]]:
    """audit_game çıktısı m için kural. Döner (kabul, ret nedenleri). Simülasyon ve üretim AYNI fonksiyonu kullanır."""
    why = []
    if m["not5_share"] > 0:
        why.append("not5")
    ratios = list(m["ratio"].values())
    if not ratios or any(not (ACCEPT["ratio_lo"] <= r <= ACCEPT["ratio_hi"]) for r in ratios):
        why.append("team_ratio")
    if m["off_court"] > 0:
        why.append("off_court")
    if m["events"] == 0:
        why.append("no_events")
    if m["devs"] and max(abs(x) for x in m["devs"]) > ACCEPT["max_diff_min"]:
        why.append("max_diff")
    return (not why), why


def _rules_of(note: str) -> set[str]:
    return {p.strip().split(":")[0] for p in (note or "").split(";") if p.strip()}


def min_only_games(store, season: str) -> tuple[list[str], int]:
    """(tek nedeni dakika olan VE pbp'si done olan rotasyon-mismatch maçları, dakika notlu toplam mismatch maçı)."""
    with store._conn() as c:
        rot = [(str(r[0]).zfill(10), r[1]) for r in c.execute("SELECT game_id,note FROM pbp_backfill WHERE season=? AND tbl='rotation' AND status='mismatch'", (season,))]
        pbp_ok = {str(r[0]).zfill(10) for r in c.execute("SELECT game_id FROM pbp_backfill WHERE season=? AND tbl='pbp' AND status='done'", (season,))}
    with_min = [g for g, n in rot if "min" in _rules_of(n)]
    only = sorted(g for g, n in rot if _rules_of(n) == {"min"} and g in pbp_ok)
    return only, len(with_min)


def evaluate_games(store, season: str, ids: list[str], deadline: float | None = None) -> dict:
    """ids maçlarını kuralla değerlendir. {evaluated, accepted, accepted_ids, rejected_by, state?}"""
    from .rotation_audit import audit_game
    out = {"evaluated": 0, "accepted": 0, "accepted_ids": [], "rejected_by": {}}
    if not ids:
        return out
    want = set(ids)
    rot = store.read_table(season, "rotation")
    if rot.empty:
        return out
    rot = rot.assign(GAME_ID=rot["GAME_ID"].astype(str).str.zfill(10)); rot = rot[rot["GAME_ID"].isin(want)]
    box = store.read_table(season, "gamelog_player"); box = box.assign(GAME_ID=box["GAME_ID"].astype(str).str.zfill(10)) if len(box) else box
    pb = store.read_table(season, "pbp", columns=["actionNumber", "clock", "period", "actionType", "personId"])
    if len(pb):
        pb = pb.assign(gameId=pb["gameId"].astype(str).str.zfill(10)); pb = pb[pb["gameId"].isin(want)]
    rg = {g: d for g, d in rot.groupby("GAME_ID")}; bg = {g: d for g, d in box.groupby("GAME_ID")} if len(box) else {}
    pg = {g: d for g, d in pb.groupby("gameId")} if len(pb) else {}
    for g in ids:
        if g not in rg:
            continue
        if deadline is not None and time.time() > deadline:
            out["state"] = "partial"; break
        ok, why = accept_game(audit_game(rg[g], bg.get(g), pg.get(g)))
        out["evaluated"] += 1
        if ok:
            out["accepted"] += 1; out["accepted_ids"].append(g)
        for w in why:
            out["rejected_by"][w] = out["rejected_by"].get(w, 0) + 1
    return out


def cache_path(out: Path, season: str) -> Path:
    return Path(out) / f"{season}__minutes_rule.json"


def read_cache(out: Path, season: str) -> dict | None:
    try:
        d = json.loads(cache_path(out, season).read_text(encoding="utf-8"))
        return d if d.get("version") == MINUTES_RULE_VERSION else None
    except Exception:                                    # noqa: BLE001
        return None


def accepted_ids(store, season: str, out: Path, deadline: float | None = None) -> set[str]:
    """Sezonun kabul edilen maçları (önbellekten; yoksa/eskiyse değerlendirir ve yazar). Dakika uyuşmazlığı yoksa boş küme (dosya yazılmaz)."""
    only, total_min = min_only_games(store, season)
    if not only:
        return set()
    c = read_cache(out, season)
    if c and c.get("min_only") == len(only) and c.get("state") != "partial":
        return set(c["accepted_ids"])
    r = evaluate_games(store, season, only, deadline)
    rec = {"version": MINUTES_RULE_VERSION, "rule": ACCEPT, "season": season, "min_only": len(only), "min_mismatch_total": total_min,
           "evaluated": r["evaluated"], "accepted": r["accepted"], "accepted_ids": r["accepted_ids"], "rejected_by": r["rejected_by"],
           "state": r.get("state", "ok"), "at": pd.Timestamp.now("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")}
    Path(out).mkdir(parents=True, exist_ok=True)
    tmp = cache_path(out, season).with_suffix(".tmp")
    tmp.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8"); tmp.replace(cache_path(out, season))
    return set(r["accepted_ids"])


def pending_eval(store, out: Path) -> list[str]:
    """Dakika-tek-neden maçı olup geçerli önbelleği olmayan sezonlar (ucuz: yalnız sqlite + küçük json)."""
    with store._conn() as c:
        seasons = [r[0] for r in c.execute("SELECT DISTINCT season FROM pbp_backfill WHERE tbl='rotation' AND status='mismatch' AND note LIKE '%min%'")]
    res = []
    for s in sorted(seasons):
        only, _ = min_only_games(store, s)
        if not only:
            continue
        c = read_cache(out, s)
        if not (c and c.get("min_only") == len(only) and c.get("state") != "partial"):
            res.append(s)
    return res


def ensure_evaluated(store, out: Path, deadline: float | None = None) -> list[str]:
    done = []
    for s in pending_eval(store, out):
        accepted_ids(store, s, out, deadline)
        done.append(s)
    return done


def affected(out: Path, seasons: list[str]) -> dict[str, int]:
    """{sezon: kabul edilen maç sayısı} (>0 olanlar)."""
    res = {}
    for s in seasons:
        c = read_cache(out, s)
        if c and c.get("accepted"):
            res[s] = int(c["accepted"])
    return res
