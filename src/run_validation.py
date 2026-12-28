"""
Aşama 2 (çalıştırıcı): Gerçek nba_api verisiyle 40 oyuncuyu doğrula + eşikleri optimize et.

Önce src/fetch_data.py çalıştırılmış ve data/2025-26__merged.parquet üretilmiş olmalı.
"""
import sys, re, json
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "config"))

from engine import (predict_components, validate_components, jaccard_composite,
                    assign_positions, optimize_thresholds)
from signatures import COMPONENT_SIGNATURES, NBA_POSITION_MAP

TAGS_XLSX = str(ROOT / "TAGS.xlsx")
MERGED = ROOT / "data" / "2025-26__merged.parquet"

COMP_LIST = ["Point-of-Attack","Three-Level","Off-Ball","Half-Court","Pick-and-Roll","3-and-D",
    "All-Around","Foul-Drawing","Pull-Up","Shotmaker","Shotmaking","Two-Way","Point-Center","Point-Forward",
    "Rim Runner","Rim-Running","Rim Running","Heliocentric","Jumbo","Downhill","Pressure","Scoring","Speed",
    "Versatile","Defensive","Gravity","Scalable","Stretch","Tempo","Switchable","Slashing","Playmaking",
    "Secondary","Connector","Engine","Ecosystem","Hub","Conductor","Creator","Fulcrum","Anchor","Spacer",
    "Finisher","Force","Initiator","Unicorn","Stopper","Guard","Wing","Forward","Big","Center"]

def parse_label(label):
    found, rem = [], str(label)
    for c in COMP_LIST:
        if re.search(r'\b'+re.escape(c)+r'\b', rem, re.IGNORECASE):
            found.append(c); rem = re.sub(r'\b'+re.escape(c)+r'\b','',rem,flags=re.IGNORECASE)
    norm=set()
    for f in found:
        if f in ("Rim-Running","Rim Running","Rim Runner"): norm.add("Rim Runner")
        elif f in ("Shotmaker","Shotmaking"): norm.add("Shotmaker")
        else: norm.add(f)
    return norm

NAME_MAP = {
    "Alperen Şengün":  "Alperen Sengun",
    "Tyrese Haliburton": None,  # 2025-26'da oynamadı (sakatlandı)
}

def normalize_name(name: str) -> str | None:
    return NAME_MAP.get(name, name)

def main(season: str = "2025-26", write: bool = False):
    """Lig-kuantil protokolüyle doğrulama + eşik öğrenme (2026-12, A2-2; NOT: kullanıcıya yansıyan kural değil, bkz. A2-3 live_rule_report).

    ESKİDEN: persantiller ve eşik kuantilleri yalnız 40 ground-truth oyuncu üzerinde hesaplanıyordu (`isin(gt)` filtresi
    predict'ten ÖNCE) ve optimize_thresholds q'yu o 40'ın kuantili olarak öğreniyordu; canlıda aynı q TÜM LİG kuantili
    olarak uygulanıyordu → raporlanan F1 (0.48) canlıda 0.23'tü. ŞİMDİ: skorlar canlı `build_score_table`'dan (tüm lig,
    pozisyon cezalı), eşikler lig kuantiline göre öğrenilir ve doğrulama aynı protokolle yapılır; ayrıca örneklem dışı
    (LOO / 5-fold) F1 + Jaccard raporlanır (src/validation_report.py)."""
    import validation_report as vr
    gt = vr.load_ground_truth()
    thr_manual = {c: COMPONENT_SIGNATURES[c]["percentile_threshold"] for c in COMPONENT_SIGNATURES}   # elle eşikler: build_score_table'dan ÖNCE yakala (learned_thresholds.json yüklemesi sözlüğü değiştirebilir)
    league = vr.live_league(season)
    defined = [c for c in COMPONENT_SIGNATURES if f"score_{c}" in league.columns]     # pozisyon-dışı bileşenler
    names = set(league["PLAYER_NAME"])
    print(f"Eşleşen oyuncu: {sum(n in names for n in gt)}/{len(gt)} | lig havuzu: {len(league)}")
    missing = sorted(n for n in gt if n not in names)
    if missing:
        print(f"[uyarı] eşleşmeyen (isim formatı?): {missing}")
    thr = {c: thr_manual[c] for c in defined}

    print("\n=== KATMAN 1: Bileşen doğrulama (signatures.py eşikleri, lig kuantili) ===")
    man = vr.manual_eval(league, gt, defined, thr)
    print(pd.DataFrame([{"component": c, **v} for c, v in man["per_comp"].items()]).sort_values("n_true", ascending=False).to_string(index=False))

    print("\n=== EŞİK ÖĞRENME (q = TÜM LİG skor kuantili, F1-max; n_true<2 atlanır) ===")
    opt = vr.learn_thresholds(league, gt, defined)
    print(json.dumps(opt, indent=2, ensure_ascii=False))
    if write:
        (ROOT / "config" / "learned_thresholds.json").write_text(json.dumps(opt, indent=2, ensure_ascii=False))
        print("-> config/learned_thresholds.json kaydedildi")

    rep = vr.run(league, gt, defined, thr)
    print("\n=== ÖRNEKLEM-İÇİ vs ÖRNEKLEM-DIŞI (makro F1 / Jaccard) ===")
    for k in ("manual_league", "league_native_in_sample", "league_native_loo", "league_native_k5"):
        print(f"{k:28s} F1={rep['summary'][k]['macro_F1']}  Jaccard={rep['summary'][k]['jaccard']}")

    print("\n=== KATMAN 2: Kompozit Jaccard (öğrenilen eşikler + pozisyon) ===")
    sub = league[league["PLAYER_NAME"].isin(gt.keys())].reset_index(drop=True)
    positives = pd.DataFrame(index=sub.index)
    for c in defined:
        q = opt.get(c, {}).get("percentile", thr[c])
        positives[c] = sub[f"score_{c}"].to_numpy(float) >= float(np.quantile(league[f"score_{c}"].to_numpy(float), q))
    positions = assign_positions(sub, position_col="POSITION")
    gt_defined_full = {p: gt[p] for p in gt}
    jac = jaccard_composite(pd.concat([positives, positions], axis=1), gt_defined_full, sub["PLAYER_NAME"])
    print(jac[["player", "jaccard", "exact"]].to_string(index=False))
    print(f"\nOrtalama Jaccard: {jac['jaccard'].mean():.3f} | Tam eşleşme: {jac['exact'].mean():.1%}")


if __name__ == "__main__":
    import argparse
    _ap = argparse.ArgumentParser(description="NBA ground-truth doğrulaması. config/learned_thresholds.json'u VARSAYILAN olarak EZMEZ.")
    _ap.add_argument("--season", default="2025-26")
    _ap.add_argument("--write", action="store_true",
                     help="öğrenilen eşikleri config/learned_thresholds.json'a yaz (CANLIYI ETKİLER: _pick_arch bunu ham skor eşiği olarak okur; onaysız kullanma)")
    _a = _ap.parse_args()
    main(_a.season, write=_a.write)
