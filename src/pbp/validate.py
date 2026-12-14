# -*- coding: utf-8 -*-
"""Mutabakat: çekilen olaylar/rotasyon, kutu skoruyla (tablo A) tutuyor mu?

Plan §5. Uymayan maç yine kaydedilir ama `pbp_backfill`'e 'mismatch' düşer ve sayısı
sync-health'te görünür (hedef: maçların ≥%99'u birebir).

  * Olaylar: oyuncu başına PTS (shotValue/serbest atış ya da skor farkı; pointsTotal = maç skoru, kullanılmaz), FGA (isFieldGoal), REB (oyuncu
    ribaundu) = kutu skoru.
  * Rotasyon: her an takım başına tam 5 oyuncu; oyuncu dakikası kutu dakikasıyla ±1.

Kutu skoru satırı yoksa (ör. eski sezon, tablo A henüz çekilmedi) kontrol YAPILAMAZ:
sonuç checked=False döner, maç 'done' sayılır ama 'unverified' notu düşer.

Teşhis (2026-12-12): ilk 50 maçta pbp'nin %100'ü mismatch çıktı ve stats.nba.com bulut
geliştirme ortamından erişilemediği için sebep yalnızca canlı veriden okunabilir. Bu yüzden
her `Check` bir `detail` sözlüğü taşır: hangi kural (PTS/FGA/REB), hangi oyuncu, kutu skoru
vs olaylardan çıkan değer, ve ham olayın alan özeti (sütunlar, actionType dağılımı,
isFieldGoal/pointsTotal değerleri, ilk olaylar). Sınırlı sayıda mismatch için
sqlite'a yazılır (store.MAX_DETAILS) ve sync-health.pbp.mismatch_samples'ta görünür.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

import pandas as pd

from .derive import lineup_stints, merge_overlaps, player_minutes, ON_COURT

# Mutabakat kurallarının sürümü: kurallar değişince artırılır → sunucudaki otomatik revalidate/requeue
# işaretleri (store._auto.json) bu değerle eşleşmezse yeniden çalışır (her deploy'da değil, kural değişince).
RULES_VERSION = "8"
MINUTES_TOLERANCE = 1.0
SOURCE_MISSING_RATIO = 0.6        # takımın rotasyon dakikası < kutunun %60'ı → kaynak verisi eksik (iki takım için ayrı uygulanır)
MAX_EXAMPLES = 5                  # kural başına gösterilen oyuncu sayısı
HEAD_ROWS = 4                     # ham olaydan gösterilen ilk satır sayısı
DETAIL_MAX_CHARS = 6000           # sqlite'a yazılan JSON üst sınırı (geçerse süzülür)


@dataclass
class Check:
    ok: bool = True
    checked: bool = False
    problems: list[str] = field(default_factory=list)
    detail: dict = field(default_factory=dict)
    source_missing: bool = False     # kaynak (stats.nba.com) veriyi eksik döndürdü → mismatch değil, 'empty' + not

    def note(self) -> str:
        if not self.checked:
            return "unverified"
        return "" if self.ok else "; ".join(self.problems[:4])[:300]

    def detail_json(self) -> str:
        """Mismatch ayrıntısı, geçerli JSON olarak ≤ DETAIL_MAX_CHARS. Büyükse en az
        bilgi veren parçalar (ham olay örnekleri) önce atılır — JSON asla ortadan kesilmez."""
        if self.ok or not self.detail:
            return ""
        d = json.loads(json.dumps(self.detail, ensure_ascii=False, default=str))
        for drop in (None, "head", "sample_rows", "event_summary", "rules"):
            if drop:
                d.pop(drop, None)
            s = json.dumps(d, ensure_ascii=False, default=str)
            if len(s) <= DETAIL_MAX_CHARS:
                return s
        return json.dumps({"truncated": True, "problems": self.problems[:4]}, ensure_ascii=False)


def event_points(pbp: pd.DataFrame) -> pd.Series:
    """Olay başına oyuncu puanı (pbp ile aynı indeks; personId<=0 satırlar dahil, çağıran süzer).

    NOT: pointsTotal oyuncu puanı DEĞİL, o andaki maç toplam skorudur (canlı veriyle doğrulandı, 2026-12-13).
    Skor farkına GÜVENİLMEZ (scoreHome/Away float, yalnız skor satırlarında dolu; ev/deplasman eşlemesi gerekir),
    bu yüzden yalnız olayın kendisinden türetilir:
      * Atış (Made Shot ya da isFieldGoal=1 + shotResult 'Made', ör. Heave): shotValue varsa o; yoksa
        description'da '3PT' → 3, değilse 2 (Heave: değer yoksa 3);
      * Free Throw: description 'MISS ' (büyük harf + boşluk) ile başlamıyorsa 1 (shotResult serbest atışta boş geliyor).
    """
    at = pbp["actionType"].astype(str)
    idx = pbp.index
    desc = pbp["description"].fillna("").astype(str) if "description" in pbp.columns else pd.Series("", index=idx)
    # Kaçan atış açıklaması "MISS Ad ..." (büyük harf + boşluk). .upper() KULLANMA: "Missi ..." (Yves Missi) gibi
    # soyadlar 'MISS' ile başlar → o oyuncunun tüm puanları 0 sayılırdı (canlı mismatch kök nedeni, 2026-12-13).
    missed = desc.str.lstrip().str.startswith("MISS ")
    res = pbp["shotResult"].fillna("").astype(str).str.lower() if "shotResult" in pbp.columns else pd.Series("", index=idx)
    isfg = (pd.to_numeric(pbp["isFieldGoal"], errors="coerce").fillna(0) == 1) if "isFieldGoal" in pbp.columns else pd.Series(False, index=idx)
    made_fg = ((at == "Made Shot") | (isfg & (res == "made"))) & ~missed
    three = desc.str.contains("3PT", case=False, regex=False) | (at == "Heave")
    val = pd.Series(2, index=idx).where(~three, 3)
    if "shotValue" in pbp.columns:
        sv = pd.to_numeric(pbp["shotValue"], errors="coerce").fillna(0).astype(int)
        val = val.where(sv <= 0, sv)
    ft_made = (at == "Free Throw") & ~missed
    return (val.where(made_fg, 0) + ft_made.astype(int)).astype(int)


def status_of(check: Check) -> str:
    """Mutabakat sonucu → durum: done | empty (kaynak verisi eksik; mismatch_pct dışı, not 'source_missing:…') | mismatch."""
    if check.ok:
        return "done"
    return "empty" if check.source_missing else "mismatch"


def event_totals(pbp: pd.DataFrame) -> pd.DataFrame:
    """Olaylardan oyuncu başına PTS/FGA/REB (PLAYER_ID indeksli)."""
    p = pbp[pbp["personId"] > 0]
    pts = event_points(pbp).loc[p.index].groupby(p["personId"]).sum()
    fga = p[p["isFieldGoal"] == 1].groupby("personId").size()
    # Takım ribaundunda personId takım kimliğine eşit ya da 0 olabilir → ele
    reb_rows = p[(p["actionType"].astype(str) == "Rebound") & (p["personId"] != p["teamId"])]
    reb = reb_rows.groupby("personId").size()
    out = pd.DataFrame({"PTS": pts, "FGA": fga, "REB": reb}).fillna(0).astype(int)
    out.index.name = "PLAYER_ID"
    return out


def _clip(v, n: int = 90):
    s = str(v)
    return s if len(s) <= n else s[: n - 1] + "…"


def _row_dict(row: pd.Series) -> dict:
    out = {}
    for k, v in row.items():
        if pd.isna(v):
            out[str(k)] = None
        elif hasattr(v, "item"):
            out[str(k)] = v.item()
        else:
            out[str(k)] = _clip(v)
    return out


def event_summary(pbp: pd.DataFrame) -> dict:
    """Ham olay tablosunun şema/değer özeti: hangi alan nasıl dolu? (kural varsayımlarını sınamak için)"""
    s: dict = {"rows": int(len(pbp)), "columns": [str(c) for c in pbp.columns],
               "dtypes": {str(c): str(t) for c, t in pbp.dtypes.items()}}
    if pbp.attrs.get("raw_columns"):                  # yalnız taze çekimde var (diske yazılmaz)
        s["raw_columns"] = pbp.attrs["raw_columns"]
        s["raw_dtypes"] = pbp.attrs.get("raw_dtypes")
    if "actionType" in pbp.columns:
        s["actionType"] = {str(k): int(v) for k, v in pbp["actionType"].astype(str).value_counts().head(14).items()}
    if "isFieldGoal" in pbp.columns:
        s["isFieldGoal"] = {str(k): int(v) for k, v in pbp["isFieldGoal"].value_counts(dropna=False).items()}
    if "pointsTotal" in pbp.columns:
        pt = pd.to_numeric(pbp["pointsTotal"], errors="coerce")
        s["pointsTotal"] = {"non_null": int(pt.notna().sum()), "non_zero": int((pt.fillna(0) != 0).sum()),
                            "max": None if pt.dropna().empty else float(pt.max())}
    if "personId" in pbp.columns:
        s["personId_zero"] = int((pbp["personId"] == 0).sum())
        if "teamId" in pbp.columns:
            s["personId_is_teamId"] = int(((pbp["personId"] == pbp["teamId"]) & (pbp["personId"] > 0)).sum())
    return s


def _sample_rows(pbp: pd.DataFrame) -> dict:
    """Her önemli actionType'tan ilk satır (alan adları + gerçek değerler)."""
    out = {}
    if "actionType" not in pbp.columns:
        return out
    at = pbp["actionType"].astype(str)
    for kind in ("Made Shot", "Missed Shot", "Free Throw", "Rebound"):
        hit = pbp[at == kind]
        if not hit.empty:
            out[kind] = _row_dict(hit.iloc[0])
    return out


def reconcile_pbp(pbp: pd.DataFrame, box: pd.DataFrame | None) -> Check:
    """box: o maçın tablo-A satırları (PLAYER_ID, PTS, FGA?, REB?)."""
    res = Check()
    if box is None or box.empty or pbp.empty:
        return res
    res.checked = True
    ev = event_totals(pbp)
    b = box.set_index("PLAYER_ID")
    rules: dict = {}
    for metric in ("PTS", "FGA", "REB"):
        if metric not in b.columns:
            continue                                   # eski sezonda sütun yok → o metrik atlanır
        box_vals = pd.to_numeric(b[metric], errors="coerce")
        if box_vals.isna().all():
            continue
        ev_vals = ev[metric].reindex(box_vals.index).fillna(0)
        bad = box_vals[(box_vals.fillna(0) != ev_vals) & box_vals.notna()]
        rules[metric] = {"checked": int(box_vals.notna().sum()), "bad": int(len(bad)),
                         "box_sum": int(box_vals.fillna(0).sum()), "events_sum": int(ev_vals.sum())}
        if len(bad):
            res.ok = False
            res.problems.append(f"{metric}:{len(bad)}")
            diff = (bad.fillna(0) - ev_vals.reindex(bad.index)).abs().sort_values(ascending=False)
            names = b["PLAYER_NAME"] if "PLAYER_NAME" in b.columns else None
            rules[metric]["examples"] = [
                {"player_id": int(pid), "name": None if names is None else _clip(names.get(pid), 30),
                 "box": int(box_vals[pid]), "events": int(ev_vals[pid])}
                for pid in diff.index[:MAX_EXAMPLES]]
    if not res.ok:
        extra: dict = {}
        if "actionNumber" in pbp.columns:
            extra["duplicate_action_numbers"] = int(pbp["actionNumber"].duplicated().sum())
        if "actionId" in pbp.columns:
            extra["duplicate_action_ids"] = int(pbp["actionId"].duplicated().sum())
        worst = rules.get("PTS", {}).get("examples")
        if worst:                                       # en çok sapan oyuncunun puan getiren olayları (teşhis)
            pid = worst[0]["player_id"]
            pts_all = event_points(pbp)
            rows_p = pbp[(pbp["personId"] == pid) & (pts_all > 0)]
            extra["worst_player_scoring_rows"] = [
                {"n": int(r.get("actionNumber", 0) or 0), "type": str(r.get("actionType")), "pts": int(pts_all[i]),
                 "desc": _clip(r.get("description"), 70)} for i, r in rows_p.head(14).iterrows()]
        res.detail = {"table": "pbp", "rules": rules, **extra, "event_summary": event_summary(pbp),
                      "head": [_row_dict(r) for _, r in pbp.head(HEAD_ROWS).iterrows()],
                      "sample_rows": _sample_rows(pbp),
                      "players_in_box_missing_from_events": int((~b.index.isin(ev.index)).sum())}
    return res


def check_rotation(rotation: pd.DataFrame, box: pd.DataFrame | None = None) -> Check:
    """Her an takım başına 5 oyuncu + (kutu skoru varsa) dakika ±1.

    Önce çakışan aralıklar birleştirilir (kaynak çift satır verebiliyor). Kutuda dakikası olup rotasyonda ~hiç
    karşılığı olmayan takım 'kaynak verisi eksik' sayılır (source_missing): mismatch değil, ayrı sınıf."""
    res = Check()
    if rotation.empty:
        return res
    res.checked = True
    raw_rows = len(rotation)
    rotation = merge_overlaps(rotation)
    missing: list[int] = []
    box_min = None
    if box is not None and not box.empty and "MIN" in box.columns:
        box_min = pd.to_numeric(box["MIN"], errors="coerce")
        if "TEAM_ID" in box.columns:
            bt = box.assign(_m=box_min).groupby("TEAM_ID")["_m"].sum()
            dur = ((rotation["OUT_TIME_REAL"] - rotation["IN_TIME_REAL"]).clip(lower=0) / 600.0)
            rt = dur.groupby(rotation["TEAM_ID"]).sum()
            missing = [int(t) for t, v in bt.items() if v > 0 and float(rt.get(t, 0.0)) < SOURCE_MISSING_RATIO * v]
    if missing:
        rotation = rotation[~rotation["TEAM_ID"].isin(missing)]
        box = box[~box["TEAM_ID"].isin(missing)]
    stints = lineup_stints(rotation)
    # Kaynakta OUT zamanı eksik/yanlış: bazı oyuncuların stint'i maç sonuna uzar → aynı takımda 6-7 kişi + rotasyon dakikası
    # kutudan fazla (ör. 48.0'da tıkanır). Hem aşırı kalabalık dönemi hem fazla dakikası olan takım 'kaynak OUT hatası' sayılır.
    bad_out: list[int] = []
    if box is not None and not box.empty and "MIN" in box.columns and "PLAYER_ID" in box.columns and not stints.empty:
        over_teams = set(int(t) for t in stints.loc[stints["N_ON_COURT"] > ON_COURT, "TEAM_ID"])
        if over_teams:
            pm = player_minutes(rotation).set_index("PERSON_ID")["MIN"]
            bm = pd.to_numeric(box.set_index("PLAYER_ID")["MIN"], errors="coerce").dropna()
            both0 = pm.reindex(bm.index).dropna()
            over_p = both0[(both0 - bm.reindex(both0.index)) > MINUTES_TOLERANCE].index
            team_of = rotation.drop_duplicates("PERSON_ID").set_index("PERSON_ID")["TEAM_ID"]
            over_min_teams = set(int(team_of[p]) for p in over_p if p in team_of.index)
            bad_out = sorted(over_teams & over_min_teams)
    if bad_out:
        rotation = rotation[~rotation["TEAM_ID"].isin(bad_out)]
        box = box[~box["TEAM_ID"].isin(bad_out)] if "TEAM_ID" in box.columns else box
        stints = lineup_stints(rotation)
    bad = stints[stints["N_ON_COURT"] != ON_COURT]
    # Aynı maçta bir takım zaten kaynak sorunlu yakalandıysa ve öteki takımda YALNIZ eksik (n<5, hiç n>5 yok) dönemler varsa,
    # o da satır eksikliğidir (canlı: 0022300503, 0022400236) → o takım da kaynak sınıfı. Tek başına n<5 (kaynak sorunu yoksa) mismatch kalır.
    if (missing or bad_out) and len(bad) and not (bad["N_ON_COURT"] > ON_COURT).any():
        low = sorted(set(int(t) for t in bad["TEAM_ID"]))
        missing = sorted(set(missing) | set(low))
        rotation = rotation[~rotation["TEAM_ID"].isin(low)]
        box = box[~box["TEAM_ID"].isin(low)] if (box is not None and "TEAM_ID" in box.columns) else box
        stints = lineup_stints(rotation)
        bad = stints[stints["N_ON_COURT"] != ON_COURT]
    detail: dict = {"table": "rotation", "rows": int(raw_rows), "rows_after_merge": int(len(rotation)), "stints": int(len(stints))}
    if missing:
        detail["source_missing_teams"] = missing
    if bad_out:
        detail["source_bad_out_teams"] = bad_out
    if "SIDE" in rotation.columns:
        detail["rows_by_side"] = {str(k): int(v) for k, v in rotation["SIDE"].value_counts().items()}
    detail["null_time_rows"] = int(rotation[["IN_TIME_REAL", "OUT_TIME_REAL"]].isna().any(axis=1).sum())
    detail["max_out_time"] = None if rotation["OUT_TIME_REAL"].dropna().empty else float(rotation["OUT_TIME_REAL"].max())
    detail["n_on_court_dist"] = {str(k): int(v) for k, v in stints["N_ON_COURT"].value_counts().sort_index().items()}
    if len(bad):
        res.ok = False
        res.problems.append(f"not5:{len(bad)}")
        detail["not5_examples"] = [{"team_id": int(r.TEAM_ID), "start": float(r.START), "end": float(r.END),
                                    "n": int(r.N_ON_COURT), "players": [int(x) for x in r.PLAYERS]}
                                   for r in bad.head(MAX_EXAMPLES).itertuples()]
        detail["not5_by_team"] = {str(k): int(v) for k, v in bad.groupby("TEAM_ID").size().items()}
    if box is not None and not box.empty and "MIN" in box.columns:
        mins = player_minutes(rotation).set_index("PERSON_ID")["MIN"]
        b = pd.to_numeric(box.set_index("PLAYER_ID")["MIN"], errors="coerce").dropna()
        both = mins.reindex(b.index).dropna()
        gap = (both - b.reindex(both.index)).abs()
        off = gap > MINUTES_TOLERANCE
        if off.any():
            res.ok = False
            res.problems.append(f"min:{int(off.sum())}")
            worst = gap[off].sort_values(ascending=False).head(MAX_EXAMPLES)
            detail["players_in_box_not_in_rotation"] = int((~b.index.isin(mins.index)).sum())
            detail["min_examples"] = [{"player_id": int(pid), "box": round(float(b[pid]), 2),
                                       "rotation": round(float(both[pid]), 2)} for pid in worst.index]
    src_tokens = []
    if missing:
        src_tokens.append("source_missing:" + ",".join(str(t) for t in missing))
    if bad_out:
        src_tokens.append("source_missing_out:" + ",".join(str(t) for t in bad_out))
    if src_tokens and res.ok:                           # yalnız kaynak sorunlu takım(lar) → mismatch değil, kaynak sınıfı
        res.ok = False
        res.source_missing = True
        res.problems = src_tokens
    elif src_tokens:
        res.problems.extend(src_tokens)
    if not res.ok:
        res.detail = detail
    return res
