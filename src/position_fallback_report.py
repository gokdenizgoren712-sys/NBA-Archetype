# -*- coding: utf-8 -*-
"""Yedek pozisyon kuralı tablosu (yalnız rapor): 2026-27 için canlı / yedek kural / gerçek B-Ref pozisyonu yan yana.

Girdi: canlı oyuncu listesi JSON'u (GET /api/players?limit=500; `--live`), repo `data/2025-26__merged_bref.parquet` (geçen sezon B-Ref pozisyonu,
PLAYER_ID ile) ve 2026-27 B-Ref pozisyon sayfası (`--bref`, fetch_bref_positions çıktısı; isim eşlemesi fetch_bref_positions ile aynı).
2026-27 ham tablosu (stats.nba.com) bu ortamdan çekilemediği için 2026-27 arketip/overall için YEDEK sütunu üretilmez (uydurulmaz); onun yerine
(1) aynı karşılaştırma 2025-26'nın gerçek verisiyle (nba_api çıkarımı vs gerçek B-Ref) ölçülür, (2) sunucu her turda 2026-27 için kendi raporunu yazar.
CLI: python -m src.position_fallback_report --live /tmp/live_players.json --bref /tmp/bref_check/bref_positions_2027.parquet"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "config")]
POS5 = ["PG", "SG", "SF", "PF", "C"]


def _norm_map(bref: pd.DataFrame) -> dict:
    import fetch_bref_positions as fb
    key = bref["bref_name"].map(lambda x: fb._MANUAL_MAP.get(fb._normalize_name(x), fb._normalize_name(x)))
    return dict(zip(key, bref["bref_pos"]))


def build(live_json: Path, bref_parquet: Path) -> dict:
    import fetch_bref_positions as fb
    live = pd.DataFrame(json.loads(Path(live_json).read_text())["players"])
    prev = pd.read_parquet(ROOT / "data" / "2025-26__merged_bref.parquet", columns=["PLAYER_ID", "bref_pos"]).dropna()
    prev_map = dict(zip(prev["PLAYER_ID"].astype(int), prev["bref_pos"]))
    real_map = _norm_map(pd.read_parquet(bref_parquet))
    df = live[["PLAYER_ID", "PLAYER_NAME", "TEAM_ABBREVIATION", "POSITION", "primary_arch", "overall_score", "GP", "MIN"]].copy()
    df["pos_live"] = df["POSITION"]
    df["has_history"] = df["PLAYER_ID"].astype(int).isin(prev_map)
    df["pos_fb"] = df["PLAYER_ID"].astype(int).map(prev_map).fillna(df["pos_live"])
    df["pos_real"] = df["PLAYER_NAME"].map(lambda n: real_map.get(fb._MANUAL_MAP.get(fb._normalize_name(n), fb._normalize_name(n))))
    df["rank"] = df["overall_score"].rank(ascending=False, method="min")
    known = df["pos_real"].notna()
    def acc(mask):
        k = mask & known
        return {"compared": int(k.sum()), "live_equals_real": int((df.loc[k, "pos_live"] == df.loc[k, "pos_real"]).sum()),
                "fallback_equals_real": int((df.loc[k, "pos_fb"] == df.loc[k, "pos_real"]).sum())}
    dist = lambda c: {p: int((df[c] == p).sum()) for p in POS5}
    res = {"season": "2026-27", "players": int(len(df)), "with_history": int(df["has_history"].sum()), "without_history": int((~df["has_history"]).sum()),
           "position_changed_live_to_fallback": int((df["pos_live"] != df["pos_fb"]).sum()),
           "real_bref_matched": int(known.sum()),
           "accuracy": {"all": acc(pd.Series(True, index=df.index)), "with_history": acc(df["has_history"]), "without_history": acc(~df["has_history"])},
           "position_dist": {"live": dist("pos_live"), "fallback": dist("pos_fb"), "real_bref": dist("pos_real")},
           "arch_dist_live": df["primary_arch"].fillna("").value_counts().to_dict()}
    top = df.sort_values("rank").head(40)
    res["top40"] = [{"rank": int(r["rank"]), "name": r["PLAYER_NAME"], "team": r["TEAM_ABBREVIATION"], "pos_live": r["pos_live"], "pos_fallback": r["pos_fb"],
                     "pos_real": None if pd.isna(r["pos_real"]) else r["pos_real"], "arch_live": r["primary_arch"], "overall_live": round(float(r["overall_score"]), 3)}
                    for _, r in top.iterrows()]
    res["top40_pos_changed"] = int(sum(1 for r in res["top40"] if r["pos_live"] != r["pos_fallback"]))
    res["no_history_players"] = [{"name": r["PLAYER_NAME"], "pos_live": r["pos_live"], "pos_real": None if pd.isna(r["pos_real"]) else r["pos_real"]}
                                 for _, r in df[~df["has_history"]].sort_values("rank").head(15).iterrows()]
    res["analog_2025_26"] = analog()
    return res


def analog() -> dict:
    """2025-26'nın gerçek verisiyle aynı karşılaştırma: nba_api çıkarımı (canlı) vs gerçek B-Ref pozisyonu (yedek kuralın en iyi hâli).
    arketip/overall etkisi burada ölçülür (2026-27 ham tablosu bu ortamdan çekilemiyor)."""
    import score_compat as sc
    from src import position_fallback as pf
    raw = pd.read_parquet(ROOT / "data" / "2025-26__merged_bref.parquet")
    nb = raw.drop(columns=["bref_pos", "bref_pos_raw"])
    with tempfile.TemporaryDirectory() as td:
        work = Path(td) / "w"; work.mkdir(); hist = Path(td) / "h"; hist.mkdir()
        nb.to_parquet(work / "2025-26__merged.parquet")
        raw.to_parquet(hist / "2024-25__merged_bref.parquet")            # 'geçmiş' = gerçek B-Ref (kuralın üst sınırı)
        old = sc.SEASON_INPUT_DIR
        sc.SEASON_INPUT_DIR = work
        try:
            live = sc.build_score_table("2025-26")
        finally:
            sc.SEASON_INPUT_DIR = old
        rep = pf.whatif("2025-26", work, live, nb, [hist], real_bref=raw.dropna(subset=["bref_pos"]).set_index("PLAYER_ID")["bref_pos"])
    return rep


def to_markdown(r: dict) -> str:
    a = r["analog_2025_26"]
    L = ["# Yedek pozisyon kuralı: önce/sonra tablosu (2026-27) — YALNIZ RAPOR, kural canlıya BAĞLI DEĞİL", "",
         "Kural (onaylanmadı): B-Ref bu sezon pozisyon vermediyse oyuncunun PLAYER_ID ile bilinen en son B-Ref pozisyonu (2025-26), o da yoksa bugünkü nba_api çıkarımı. İsim eşleştirmesi kullanılmaz.", "",
         "## Özet", "",
         f"- Canlı 2026-27 tablosunda {r['players']} oyuncu var; bunlardan {r['with_history']}'i 2025-26'da B-Ref pozisyonuna sahip, {r['without_history']}'i değil (yeni/çaylak).",
         f"- Canlı → yedek kural: {r['position_changed_live_to_fallback']} oyuncunun pozisyonu değişir. İlk 40'ta {r['top40_pos_changed']} oyuncu.",
         f"- Pozisyon dağılımı (PG/SG/SF/PF/C): canlı {' / '.join(str(r['position_dist']['live'][p]) for p in ['PG','SG','SF','PF','C'])}; yedek {' / '.join(str(r['position_dist']['fallback'][p]) for p in ['PG','SG','SF','PF','C'])}; gerçek B-Ref (2026-27, isimle eşleşen {r['real_bref_matched']} oyuncu) {' / '.join(str(r['position_dist']['real_bref'][p]) for p in ['PG','SG','SF','PF','C'])}.", "",
         "## Kuralın isabeti (2026-27 gerçek B-Ref pozisyonuna karşı)", "", "| Kitle | Karşılaştırılan | Canlı = gerçek | Yedek = gerçek |", "|---|--:|--:|--:|"]
    for k, lab in (("all", "Hepsi"), ("with_history", "Geçen sezon B-Ref'i olanlar"), ("without_history", "Geçen sezon olmayanlar (yedek = canlı)")):
        x = r["accuracy"][k]
        L.append(f"| {lab} | {x['compared']} | {x['live_equals_real']} ({100 * x['live_equals_real'] / max(x['compared'], 1):.0f}%) | {x['fallback_equals_real']} ({100 * x['fallback_equals_real'] / max(x['compared'], 1):.0f}%) |")
    L += ["", "Not: 'gerçek' = bugünkü B-Ref sayfası (isim eşlemesi ile). Yedek kural geçen sezonun pozisyonunu kullandığı için rol değiştiren oyuncuda yanlış kalır; bu tablo o oranı ölçer.", "",
          "## Geçen sezonda olmayan oyuncular (yedek kural ne yapar)", "",
          f"{r['without_history']} oyuncunun yedek pozisyonu canlıyla AYNI kalır (bugünkü nba_api çıkarımı); onlar için kural bir şey değiştirmez. İlk 15 örnek:", "",
          "| Oyuncu | Canlı pozisyon | Gerçek B-Ref |", "|---|---|---|"]
    L += [f"| {x['name']} | {x['pos_live']} | {x['pos_real'] or '—'} |" for x in r["no_history_players"]]
    L += ["", "## İlk 40 oyuncu (canlı overall sırasına göre)", "",
          "Arketip ve overall YEDEK sütunu yok: 2026-27 ham tablosu (stats.nba.com) bu ortamdan çekilemiyor, uydurulmadı. Sunucu aynı karşılaştırmayı her turda üretip `sync-health providers.nba_season.build.position_fallback_report` ve `season_data/position_fallback/2026-27.json` olarak yazar (bu sürümle gelir). Etkinin büyüklüğü için aşağıdaki 2025-26 ölçümüne bak.", "",
          "| # | Oyuncu | Canlı poz. | Yedek poz. | Gerçek B-Ref | Arketip (canlı) | Overall (canlı) |", "|--:|---|---|---|---|---|--:|"]
    L += [f"| {x['rank']} | {x['name']} ({x['team']}) | {x['pos_live']} | {x['pos_fallback']} | {x['pos_real'] or '—'} | {x['arch_live']} | {x['overall_live']:.3f} |" for x in r["top40"]]
    L += ["", "## Etki büyüklüğü: aynı karşılaştırma 2025-26'nın GERÇEK verisiyle", "",
          "2025-26 ham tablosu elimizde: canlıdaki gibi nba_api çıkarımıyla kurulan tablo (B-Ref'siz) ile gerçek B-Ref pozisyonuyla kurulan tablo karşılaştırıldı (yedek kuralın en iyi hâli = pozisyonu tam doğru bilmek). Bu 2026-27 değil; 2026-27'de de aynı büyüklükte bir etki beklenir ama ölçülmüş değildir.", "",
          f"- Pozisyonu değişen: {a['position_changed']} / {a['players']}; arketipi değişen: {a['arch_changed']}; overall değişen: {a['overall_changed']} (ortalama mutlak fark {a['overall_mean_abs_delta']}, en büyük {a['overall_max_abs_delta']}).",
          f"- Pozisyon dağılımı canlı {' / '.join(str(a['position_dist']['live'].get(p, 0)) for p in ['PG','SG','SF','PF','C'])} → gerçek {' / '.join(str(a['position_dist']['fallback'].get(p, 0)) for p in ['PG','SG','SF','PF','C'])}.",
          f"- Arketip dağılımı eski → yeni: " + "; ".join(f"{k} {a['arch_dist']['live'].get(k, 0)}→{a['arch_dist']['fallback'].get(k, 0)}" for k in sorted(set(a['arch_dist']['live']) | set(a['arch_dist']['fallback']))), "",
          "### 2025-26 ilk 40 (eski → yeni)", "", "| # | Oyuncu | Poz. eski → yeni | Arketip eski → yeni | Overall eski → yeni | Sıra eski → yeni |", "|--:|---|---|---|---|---|"]
    L += [f"| {i + 1} | {x['name']} | {x['pos']} → {x['pos_fb']} | {x['arch']} → {x['arch_fb']} | {x['overall']} → {x['overall_fb']} | {x['rank']} → {x['rank_fb']} |" for i, x in enumerate(a["top"])]
    L += ["", "## Kısıtlar", "",
          "- Kural geçen sezonun pozisyonunu taşır; rol değiştiren oyuncuda (ör. çaylak sezonundan sonra guardlığa kayan) bir sezon gecikir.",
          "- Çaylaklar ve ilk kez listeye girenler (yukarıdaki satır) bugünkü nba_api çıkarımında kalır; bu grupta PG az, SF/PF fazla kalma sorunu sürer.",
          "- Kural yalnız B-Ref alınamadığında devreye girer; B-Ref geri gelirse otomatik olarak gerçek pozisyon kullanılır.",
          "- Canlıya bağlama onay gerektirir; varsayılan KAPALI, ortam değişkeni ile açılır (ayrı commit).", ""]
    return "\n".join(L) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", required=True); ap.add_argument("--bref", required=True)
    a = ap.parse_args()
    r = build(Path(a.live), Path(a.bref))
    out = ROOT / "docs" / "reports"
    (out / "pozisyon-yedek-2026-27.json").write_text(json.dumps(r, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    (out / "pozisyon-yedek-2026-27.md").write_text(to_markdown(r), encoding="utf-8")
    print("yazıldı")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
