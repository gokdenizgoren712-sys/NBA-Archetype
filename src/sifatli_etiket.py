# -*- coding: utf-8 -*-
"""Sıfatlı etiket PROTOTİPİ (YALNIZ RAPOR; canlıya hiçbir şey bağlı değil, tanım/eşik/formül/config DEĞİŞMEZ).
İSİM = canlı `primary_arch` (aynen). SIFAT = oyuncunun CANLI aktif özellikleri (api/main.py kuralı: score_<modifier> >= signatures.py percentile_threshold),
en çok 2. İsimle aynı şeyi söyleyen sıfat yazılmaz (tekrar çifti: veriden >%60 aktif VEYA imza metrik örtüşmesi >= .45). All-Around yalnız başka aday yoksa.
Aktif özelliği olmayan oyuncu sıfatsız kalır; Gravity verisi yoksa (skor nötr) sıfat yok; tahmini Gravity etikette "(est.)" işaretli kalır.
Seçim/sıra için 3 aday: (a) lig yüzdeliği (skor), (b) aynı arketipteki oyunculara göre fark (grup-içi z), (c) b + geçen sezon etiketinden histerezis (zincirleme KENDİ etiketimiz).
Çalıştır: python -m src.sifatli_etiket [--api-2026-27]  → docs/reports/sifatli-etiketler.{md,csv}"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "config")]
from signatures import COMPONENT_SIGNATURES as CS, MODIFIER_TAGS as MODS, CORE_NOUNS as NOUNS      # noqa: E402

DATA = ROOT / "data"
REPORTS = ROOT / "docs" / "reports"
SNAP_2627 = REPORTS / "sifatli-etiketler_2026-27_api.json"
THR = {m: float(CS[m]["percentile_threshold"]) for m in MODS}
POOL_MIN = 700                  # GP×MIN; yarım sezonda sezon oranıyla ölçeklenir
DATA_REDUNDANT = 0.60           # arketipteki oyuncuların >%60'ında aktifse sıfat ayırt etmiyor
METRIC_REDUNDANT = 0.45         # imza metrik örtüşmesi (ağırlık-örtüşme, aynı yön) bu değer ve üstü
HYST = 0.5                      # (c) kuralı: geçen sezon aynı sıfat etiketliyse grup-içi z'ye eklenen bonus
RULES = ("a", "b", "c")
RULE_NOTE = {"a": "(a) lig yüzdeliği: sıfat skoru büyükten küçüğe", "b": "(b) aynı arketipteki oyunculara göre: grup-içi z büyükten küçüğe",
             "c": "(c) b + geçen sezon etiketinden histerezis (+0.5 z; zincirleme kendi etiketimiz)"}
RECOGNIZED = ["LeBron James", "Stephen Curry", "Kevin Durant", "Giannis Antetokounmpo", "Nikola Jokic", "Joel Embiid", "Luka Doncic", "James Harden", "Chris Paul",
              "Russell Westbrook", "Kawhi Leonard", "Anthony Davis", "Damian Lillard", "Kyrie Irving", "Klay Thompson", "Draymond Green", "Rudy Gobert", "DeAndre Jordan",
              "Dwight Howard", "Marc Gasol", "Kevin Love", "Karl-Anthony Towns", "Kyle Korver", "Jimmy Butler", "Paul George", "Kemba Walker", "Jrue Holiday", "Al Horford",
              "Bam Adebayo", "Domantas Sabonis", "Jayson Tatum", "Devin Booker", "Donovan Mitchell", "Trae Young", "Ja Morant", "Zion Williamson", "Anthony Edwards",
              "Shai Gilgeous-Alexander", "Jalen Brunson", "Tyrese Haliburton", "Victor Wembanyama", "Chris Bosh", "Tim Duncan", "Dirk Nowitzki", "Tony Parker",
              "Manu Ginobili", "Andre Iguodala", "Kyle Lowry", "Mike Conley", "DeMar DeRozan", "Blake Griffin", "Carmelo Anthony", "Dwyane Wade", "Derrick Rose",
              "Alex Caruso", "Steven Adams", "Clint Capela", "Brook Lopez", "Robert Covington"]


def norm(s: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFKD", str(s)) if not unicodedata.combining(c)).lower().replace(".", "").replace("'", "").strip()


# ── veri ────────────────────────────────────────────────────────────────────

def load_local() -> dict[str, pd.DataFrame]:
    from src import gravity_estimate as ge
    out = {}
    for p in sorted(DATA.glob("????-??__player_scores.parquet")):
        s = p.name[:7]
        d = pd.read_parquet(p)
        out[s] = ge.apply(d, s)                                  # 2025-26: tahmini Gravity kaplaması (canlı yolla aynı)
    return out


def fetch_2627(save: bool = True) -> pd.DataFrame:
    """Herkese açık API'den 2026-27 (repoda dosya yok): /api/players?season=2026-27, 2 istek. Yalnız gerekli sütunlar yazılır."""
    import subprocess
    rows = []
    for off in (0, 500):
        r = subprocess.run(["curl", "-sS", "-m", "60", "--fail", f"https://primaryarch.net/api/players?season=2026-27&limit=500&offset={off}"], capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"2026-27 API okunamadı: {r.stderr.strip()[:200]}")
        rows += json.loads(r.stdout)["players"]
    keep = ["PLAYER_ID", "PLAYER_NAME", "TEAM_ABBREVIATION", "POSITION", "GP", "MIN", "primary_arch", "gravity_estimated", "estimated_modifiers"] + [f"score_{m}" for m in MODS]
    d = pd.DataFrame([{k: r.get(k) for k in keep} for r in rows])
    if save:
        SNAP_2627.write_text(json.dumps({"source": "https://primaryarch.net/api/players?season=2026-27 (herkese açık API)", "fetched": pd.Timestamp.now("UTC").strftime("%Y-%m-%dT%H:%MZ"),
                                         "note": "sezon DEVAM EDİYOR (kısmi); repoda 2026-27 dosyası yok", "players": d.to_dict("records")}, ensure_ascii=False), encoding="utf-8")
    return d


def load_2627(fetch: bool) -> pd.DataFrame | None:
    if fetch or not SNAP_2627.exists():
        if not fetch:
            return None
        return fetch_2627()
    return pd.DataFrame(json.loads(SNAP_2627.read_text(encoding="utf-8"))["players"])


def pool_mask(d: pd.DataFrame) -> np.ndarray:
    tm = pd.to_numeric(d["GP"], errors="coerce").fillna(0) * pd.to_numeric(d["MIN"], errors="coerce").fillna(0)
    scale = min(1.0, float(pd.to_numeric(d["GP"], errors="coerce").max()) / 70.0)         # yarım sezon: eşik sezon oranıyla ölçeklenir
    return (tm >= POOL_MIN * scale).to_numpy()


# ── tekrar çiftleri ─────────────────────────────────────────────────────────

def _wn(sig: dict) -> dict:
    m = sig["metrics"]
    t = sum(v.get("w", 1.0) for v in m.values()) or 1.0
    return {k: (v.get("w", 1.0) / t, bool(v["higher"])) for k, v in m.items()}


def metric_overlap(a: str, b: str) -> float:
    A, B = _wn(CS[a]), _wn(CS[b])
    return float(sum(min(A[k][0], B[k][0]) for k in A if k in B and A[k][1] == B[k][1]))


def redundancy(frames: dict[str, pd.DataFrame]) -> tuple[set, pd.DataFrame]:
    """(arketip, sıfat) tekrar çiftleri: veri payı (havuzlanmış, tüm sezonlar) > .60 VEYA metrik örtüşmesi >= .45. Döner (küme, tablo)."""
    rows = []
    D = pd.concat([d[pool_mask(d)] for d in frames.values()], ignore_index=True)
    for n in NOUNS:
        g = D[D["primary_arch"] == n]
        for m in MODS:
            sc = pd.to_numeric(g[f"score_{m}"], errors="coerce")
            sh = float((sc >= THR[m]).mean()) if len(g) else 0.0
            ov = metric_overlap(m, n)
            rows.append({"arch": n, "adj": m, "active_share": round(sh, 3), "metric_overlap": round(ov, 3), "by_data": sh > DATA_REDUNDANT, "by_metric": ov >= METRIC_REDUNDANT, "n": int(len(g))})
    t = pd.DataFrame(rows)
    t["redundant"] = t["by_data"] | t["by_metric"]
    return {(r.arch, r.adj) for r in t.itertuples() if r.redundant}, t


# ── etiketleme ──────────────────────────────────────────────────────────────

def label_season(d: pd.DataFrame, redundant: set, rule: str, prior: dict | None = None, use_redundancy: bool = True) -> pd.DataFrame:
    """Her oyuncu için {adj: [..], est: [..], label}. Havuz (>=700 dk) dışı oyuncular da etiketlenir; grup istatistiği yalnız havuzdan."""
    d = d.reset_index(drop=True)
    pm = pool_mask(d)
    S = {m: pd.to_numeric(d.get(f"score_{m}"), errors="coerce") if f"score_{m}" in d.columns else pd.Series(np.nan, index=d.index) for m in MODS}
    gm, gs = {}, {}
    for n in d["primary_arch"].dropna().unique():
        sel = pm & (d["primary_arch"] == n).to_numpy()
        for m in MODS:
            x = S[m][sel].dropna()
            if len(x) >= 10:
                gm[(n, m)], gs[(n, m)] = float(x.mean()), float(max(x.std(), 0.05))
    allm = {m: (float(S[m][pm].mean()), float(max(S[m][pm].std(), 0.05))) for m in MODS}
    est = d["estimated_modifiers"] if "estimated_modifiers" in d.columns else pd.Series([[] for _ in range(len(d))])
    out = []
    for i in range(len(d)):
        n = d.at[i, "primary_arch"]
        pid = int(d.at[i, "PLAYER_ID"])
        cand = []
        for m in MODS:
            v = S[m].iat[i]
            if pd.isna(v) or v < THR[m]:
                continue
            if use_redundancy and (n, m) in redundant:
                continue
            mu, sd = (gm[(n, m)], gs[(n, m)]) if (n, m) in gm else allm[m]
            z = (float(v) - mu) / sd
            key = float(v) if rule == "a" else (z + (HYST if (rule == "c" and prior is not None and m in prior.get(pid, ())) else 0.0))
            cand.append((key, m))
        others = [c for c in cand if c[1] != "All-Around"]
        if others:
            cand = others                                            # All-Around yalnız başka aday yoksa
        cand.sort(reverse=True)
        adj = [m for _, m in cand[:2]]
        e = [m for m in adj if m in (est.iat[i] or [])]
        shown = [f"{m} (est.)" if m in e else m for m in adj]
        out.append({"PLAYER_ID": pid, "adj": adj, "est": e, "label": " ".join(shown + [str(n)]), "arch": n})
    return pd.DataFrame(out)


def run_all(frames: dict[str, pd.DataFrame], redundant: set) -> dict:
    """Her kural için tüm sezonları sırayla etiketle (c için zincir). {kural: {sezon: etiket tablosu}} + 'c_noredund' ablasyonu."""
    res = {}
    for rule in RULES + ("c_noredund",):
        prior, per = None, {}
        for s in sorted(frames):
            r = rule[0]
            t = label_season(frames[s], redundant, r, prior if r == "c" else None, use_redundancy=(rule != "c_noredund"))
            per[s] = t
            prior = {int(p): set(a) for p, a in zip(t["PLAYER_ID"], t["adj"])}
        res[rule] = per
    return res


# ── ölçüler ─────────────────────────────────────────────────────────────────

def metrics(frames: dict, labs: dict) -> dict:
    out = {}
    seasons = sorted(frames)
    for rule, per in labs.items():
        empty, n_tot, prev, per_arch = [], 0, {}, {}
        fs, bs, sl, stay_fs, stay_bs, stay_sl = [], [], [], [], [], []
        labels_all = []
        prev_t = None
        for s in seasons:
            t = per[s]; pm = pool_mask(frames[s].reset_index(drop=True))
            tp = t[pm]
            empty.append(float((tp["adj"].str.len() == 0).mean()))
            n_tot += len(tp)
            for a, arch in zip(tp["adj"], tp["arch"]):
                for m in a:
                    prev[m] = prev.get(m, 0) + 1
                    per_arch.setdefault(arch, {}); per_arch[arch][m] = per_arch[arch].get(m, 0) + 1
            labels_all += tp["label"].tolist()
            if prev_t is not None:
                a_ = prev_t[0].set_index("PLAYER_ID"); b_ = tp.set_index("PLAYER_ID")
                for pid in b_.index.intersection(a_.index):
                    x, y = a_.at[pid, "adj"], b_.at[pid, "adj"]
                    same_arch = a_.at[pid, "arch"] == b_.at[pid, "arch"]
                    if x and y:
                        fs.append(x[0] == y[0]); sl.append(a_.at[pid, "label"] == b_.at[pid, "label"])
                        if same_arch: stay_fs.append(x[0] == y[0]); stay_sl.append(a_.at[pid, "label"] == b_.at[pid, "label"])
                    if len(x) == 2 and len(y) == 2:
                        bs.append(set(x) == set(y))
                        if same_arch: stay_bs.append(set(x) == set(y))
            prev_t = (tp, s)
        arch_n = {}
        for s in seasons:
            tp = per[s][pool_mask(frames[s].reset_index(drop=True))]
            for a in tp["arch"]:
                arch_n[a] = arch_n.get(a, 0) + 1
        vc = pd.Series(labels_all).value_counts()
        mean = lambda v: round(float(np.mean(v)), 3) if v else None      # noqa: E731
        out[rule] = {"empty_share": round(float(np.average(empty)), 3), "empty_by_season": {s: round(e, 3) for s, e in zip(seasons, empty)},
                     "prevalence": {m: round(c / n_tot, 3) for m, c in sorted(prev.items(), key=lambda x: -x[1])},
                     "prevalence_by_arch": {a: {m: round(c / arch_n[a], 3) for m, c in sorted(v.items(), key=lambda x: -x[1])} for a, v in sorted(per_arch.items())},
                     "first_same": mean(fs), "both_same": mean(bs), "label_same": mean(sl), "pairs_first": len(fs), "pairs_both": len(bs),
                     "stay_first_same": mean(stay_fs), "stay_both_same": mean(stay_bs), "stay_label_same": mean(stay_sl),
                     "distinct_labels": int(vc.size), "top15": [(k, int(v)) for k, v in vc.head(15).items()], "n_player_seasons": int(n_tot)}
    return out


# ── rapor ───────────────────────────────────────────────────────────────────

ODD: list[tuple[str, str, str]] = [          # (sezon, oyuncu, neden) — elle işaretlenir (rapor §3)
    ("2025-26", "Stephen Curry", "`3-and-D` Curry'de: sıfat şut metriklerinden aktif oluyor ama okuyucu 'savunmacı' okur; yanında tahmini Gravity (est.) var. 2026-27'de yine `3-and-D` (Gravity yok)."),
    ("2026-27", "Stephen Curry", "`3-and-D Scoring Engine`: Curry'yi anlatan sıfat Gravity ve şutçuluk olmalı; 3-and-D yanıltıcı."),
    ("2026-27", "Nikola Jokić", "`Playmaking Connector`: isim ve sıfat aynı şeyi söylüyor (Connector/Playmaking çifti aktif payı .44, örtüşme .20 ile sınırda kaldığı için çıkarılmadı). Ayrıca 2025-26'da Ecosystem'di: isim sıçraması sıfatı da götürdü."),
    ("2026-27", "Draymond Green", "`Playmaking Connector`: aynı tekrar; Connector zaten oyun kurmayı söylüyor."),
    ("2025-26", "Rudy Gobert", "`All-Around Anchor`: All-Around yalnız tek aday olduğu için yazıldı (eşik .45, düşük); bilgi taşımıyor, yıldız bir pota koruyucusuna 'çok yönlü' demek yanıltıcı."),
    ("2025-26", "Paul George", "`Shotmaker Stretch Stopper`: Stretch yalnız PF/C pozisyon maskesiyle aktif; George'un B-Ref pozisyonu PF olduğu için bir kanat oyuncusunda 'stretch' çıkıyor (pozisyon kaynaklı)."),
    ("2026-27", "Walker Kessler", "`Slashing Anchor`: pota altı bitirici bir ek (alley-oop/ritim) 'slashing' olarak okunuyor; Slashing bir pivotta anlamsız."),
    ("2025-26", "Dominick Barlow", "`Speed Rim Runner`: Rim Runner zaten hız/koşu söylüyor; Speed ona ekleniyor (Initiator/Speed örtüşmesi .40 ile çıkarılan çiftten farklı olarak burada filtre yok)."),
    ("2026-27", "AJ Dybantsa", "`Speed Pressure Force`: üç sözcük aynı yöne bakıyor (pota baskısı); Pressure ve Force anlam olarak örtüşüyor, aktif payı .23/örtüşme .20 ile filtreye takılmadı."),
    ("2026-27", "Giannis Antetokounmpo", "`Pressure Playmaking Force`: `Pressure Force` tekrarı (ikisi de pota baskısı); Playmaking daha bilgilendirici ama ikinci sırada."),
    ("2025-26", "Egor Dëmin", "`Playmaking Speed Spacer`: Spacer şutçu demek, Playmaking ile birlikte çelişkili okunuyor; ayrıca üç sözcük."),
    ("2025-26", "Nikola Vučević", "`Three-Level Playmaking Connector`: en uzun etiketlerden (32 kar.) ve Playmaking+Connector tekrarı."),
    ("2026-27", "CJ McCollum", "`Pick-and-Roll Three-Level Engine` (32 kar.): Engine zaten pick-and-roll yaratıcılığı söylüyor; kartta iki satıra taşar."),
    ("2026-27", "LeBron James", "Yalnız `Ecosystem`: Ecosystem için 6 sıfat tekrar çifti olarak çıkarıldı (veri>%60); LeBron gibi bir oyuncu sıfatsız kalıyor. Filtrenin bedeli."),
    ("2026-27", "Jaden McDaniels", "`Speed Shotmaker Anchor`: sıfatlar kanat oyuncusunu anlatıyor, isim `Anchor` (pivot) kalıyor: sıfat, ismin yanlışlığını görünür kılıyor (isim canlı `primary_arch`, değişmedi)."),
]
CHOSEN = "c"


def pick_players(d: pd.DataFrame, t: pd.DataFrame) -> list[tuple[str, int]]:
    """~60 tanınan (varsa) + her arketipten 3 sıradan rol oyuncusu (14-26 dk, yeterli maç; deterministik karma sırasıyla). [(grup, satır)]"""
    d = d.reset_index(drop=True)
    want = {norm(n): n for n in RECOGNIZED}
    names = d["PLAYER_NAME"].astype(str).map(norm)
    rec = [("tanınan", i) for i in d.index if names[i] in want]
    gp = pd.to_numeric(d["GP"], errors="coerce").fillna(0); mn = pd.to_numeric(d["MIN"], errors="coerce").fillna(0)
    scale = min(1.0, float(gp.max()) / 70.0)
    ok = (gp >= 40 * scale) & (mn >= 14) & (mn <= 26)
    taken = {i for _, i in rec}
    out = list(rec)
    for n in NOUNS:
        ids = [i for i in d.index if ok[i] and d.at[i, "primary_arch"] == n and i not in taken]
        ids.sort(key=lambda i: (int(d.at[i, "PLAYER_ID"]) * 2654435761) % 1000003)
        out += [(f"sıradan:{n}", i) for i in ids[:3]]
    return out


def build_rows(season: str, d: pd.DataFrame, labs: dict) -> list[dict]:
    d = d.reset_index(drop=True)
    L = {r: labs[r][season].set_index("PLAYER_ID") for r in RECOGNIZED_RULES}
    rows = []
    for grp, i in pick_players(d, labs[CHOSEN][season]):
        pid = int(d.at[i, "PLAYER_ID"])
        c = L["c"].loc[pid]
        rows.append({"season": season, "group": grp, "player_id": pid, "player": d.at[i, "PLAYER_NAME"], "team": d.at[i, "TEAM_ABBREVIATION"], "today": d.at[i, "primary_arch"],
                     "labeled": c["label"], "adj1": c["adj"][0] if len(c["adj"]) > 0 else "", "adj2": c["adj"][1] if len(c["adj"]) > 1 else "", "est": "|".join(c["est"]),
                     "label_a": L["a"].loc[pid]["label"], "label_b": L["b"].loc[pid]["label"], "label_c": c["label"],
                     "active_all": "|".join(m for m in MODS if pd.notna(d.at[i, f"score_{m}"]) and d.at[i, f"score_{m}"] >= THR[m])})
    return rows


RECOGNIZED_RULES = ("a", "b", "c")


def _md_table(head: list[str], rows: list[list]) -> str:
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"] + ["| " + " | ".join(str(x) for x in r) + " |" for r in rows])


def lengths(frames: dict, labs: dict, season: str) -> dict:
    t = labs[CHOSEN][season]
    n = t["label"].str.len()
    top = t.assign(n=n).sort_values("n", ascending=False).head(8)
    return {"mean": round(float(n.mean()), 1), "p95": int(n.quantile(0.95)), "max": int(n.max()), "top": [(r.label, int(r.n)) for r in top.itertuples()]}


def write_report(frames: dict, labs: dict, red_tab: pd.DataFrame, redundant: set, met: dict, has2627: bool) -> tuple[str, pd.DataFrame]:
    seasons = sorted(frames)
    rows = []
    for s in [x for x in ("2025-26", "2026-27") if x in frames]:
        rows += build_rows(s, frames[s], labs)
    csv = pd.DataFrame(rows)
    L = []
    L.append("# Sıfatlı etiket prototipi (YALNIZ RAPOR — canlıya hiçbir şey bağlı değil)\n")
    L.append(f"Kapsam: {seasons[0]} … {seasons[-1]} ({len(seasons)} sezon; yerel `data/` skor tabloları = canlı yolla aynı tablolar)." +
             (" **2026-27: repoda dosya yok; herkese açık API'den okundu (`https://primaryarch.net/api/players?season=2026-27`, 2 istek), sezon DEVAM EDİYOR (kısmi), havuz eşiği sezon oranıyla ölçeklendi; ham görüntü `docs/reports/sifatli-etiketler_2026-27_api.json`.**" if has2627 else " 2026-27 bu çalıştırmada yok."))
    L.append("Tanım, eşik, formül, config DEĞİŞMEDİ; yeni özellik yok. Kod: `src/sifatli_etiket.py`, makine okur tablo: `docs/reports/sifatli-etiketler.csv`.\n")
    L.append("## 1. Önerilen kural ve neden\n")
    L.append("- **İSİM** = canlı `primary_arch`, aynen. **SIFAT** = oyuncunun canlı aktif özellikleri (`score_<özellik>` ≥ `signatures.py` eşiği; API'nin `active_modifiers` kuralı), en çok 2. Aktif özelliği olmayan: sıfatsız (uydurma yok). Gravity verisi yoksa skor nötr (.50) kalır → sıfat çıkmaz; tahmini Gravity etikette `(est.)` işaretli.")
    L.append("- **Tekrar çiftleri** (isimle aynı şeyi söyleyen sıfat yazılmaz): (a) veriden: o arketipteki havuz oyuncularının >%60'ında aktif; (b) imzalardan: ağırlık-örtüşmesi (aynı yön) ≥ .45. Tüm sezonlar havuzlanmış (GP×MIN≥700).")
    L.append("- **All-Around** yalnız başka (tekrar olmayan) aday yoksa yazılır.")
    L.append("- **Seçim/sıra, 3 aday** (aday kümesi hepsinde aynı, yalnız hangi ikisi/sıra değişir):\n  - " + "\n  - ".join(RULE_NOTE[r] for r in RULES))
    c, b, a = met["c"], met["b"], met["a"]
    L.append(f"- **Öneri: (c).** Ardışık sezon aynı ilk sıfat: a {a['first_same']:.2f} · b {b['first_same']:.2f} · **c {c['first_same']:.2f}**; iki sıfat birden aynı: a {a['both_same']:.2f} · b {b['both_same']:.2f} · **c {c['both_same']:.2f}**. "
             "Dürüstlük notu: histerezis kararlılığı yapısal olarak yükseltir (geçen sezonu tercih eder); (b) histerezissiz kıyas noktasıdır ve (a)'dan zayıf çıkıyor: grup-içi fark tek başına daha kararlı değil. (c)'nin bedeli: oyuncu gerçekten değiştiğinde etiket bir sezon geç döner (bonus +0.5 z ile sınırlı). Karar Gökdeniz'in.\n")
    L.append("### Tekrar çiftleri (çıkarılan)\n")
    red = red_tab[red_tab["redundant"]].sort_values(["arch", "adj"])
    L.append(_md_table(["arketip", "sıfat", "aktif payı", "metrik örtüşmesi", "neden"], [[r.arch, r.adj, f"{r.active_share:.2f}", f"{r.metric_overlap:.2f}", ("veri>%60" if r.by_data else "") + (" + " if r.by_data and r.by_metric else "") + ("metrik≥.45" if r.by_metric else "")] for r in red.itertuples()]))
    near = red_tab[(~red_tab["redundant"]) & ((red_tab["active_share"] >= 0.45) | (red_tab["metric_overlap"] >= 0.30))].sort_values("active_share", ascending=False)
    L.append("\nSınırda kalanlar (çıkarılmadı; aktif payı ≥ .45 ya da örtüşme ≥ .30):\n")
    L.append(_md_table(["arketip", "sıfat", "aktif payı", "metrik örtüşmesi"], [[r.arch, r.adj, f"{r.active_share:.2f}", f"{r.metric_overlap:.2f}"] for r in near.itertuples()]))
    L.append("\n## 2. Ölçüler (havuz: GP×MIN≥700; 2026-27 kısmi sezon, ölçekli eşik)\n")
    head = ["kural", "sıfatsız", "ardışık: ilk sıfat aynı", "iki sıfat birden aynı", "tam etiket aynı", "aynı arketipte kalanlarda ilk/iki/tam", "farklı etiket"]
    rr = []
    for k, nm in (("a", "(a) lig yüzdeliği"), ("b", "(b) arketip içi z"), ("c", "(c) b + histerezis"), ("c_noredund", "(c) tekrar çifti çıkarılmadan")):
        m = met[k]
        rr.append([nm, f"{m['empty_share']:.3f}", f"{m['first_same']:.3f}", f"{m['both_same']:.3f}", f"{m['label_same']:.3f}", f"{m['stay_first_same']:.3f} / {m['stay_both_same']:.3f} / {m['stay_label_same']:.3f}", m["distinct_labels"]])
    L.append(_md_table(head, rr))
    L.append(f"\nÇift sayısı (ilk sıfat / iki sıfat): {c['pairs_first']} / {c['pairs_both']}; oyuncu-sezon: {c['n_player_seasons']}. Tekrar çifti çıkarılınca sıfatsız oranı {met['c_noredund']['empty_share']:.3f} → {c['empty_share']:.3f}: filtrenin bedeli.")
    L.append("\n**Sıfat yaygınlığı (genel, öneri kuralı, havuz oyuncularının payı):** " + ", ".join(f"{k} {v:.3f}" for k, v in c["prevalence"].items()))
    L.append("\n**Arketip başına yaygınlık (en sık 4 sıfat; arketip havuz oyuncularının payı):**\n")
    L.append(_md_table(["arketip", "en sık sıfatlar"], [[a_, ", ".join(f"{k} {v:.2f}" for k, v in list(d_.items())[:4]) or "—"] for a_, d_ in c["prevalence_by_arch"].items()]))
    L.append("\n**En sık 15 etiket (öneri kuralı, tüm sezonlar):** " + "; ".join(f"{k} ({n})" for k, n in c["top15"]))
    L.append(f"\n**Sezon sezon sıfatsız oranı (öneri kuralı):** " + ", ".join(f"{s} {v:.2f}" for s, v in c["empty_by_season"].items()))
    for s in [x for x in ("2025-26", "2026-27") if x in frames]:
        n = 3
        L.append(f"\n## {2 if s == '2025-26' else 2}.{'a' if s == '2025-26' else 'b'} Oyuncu tablosu {s}: tanınan + her arketipten 3 sıradan rol oyuncusu\n")
        L.append("Sıradan: 14-26 dk, yeterli maç, deterministik karma sırası. (a)/(b) etiketleri CSV'de.\n")
        sub = csv[csv["season"] == s]
        L.append(_md_table(["grup", "oyuncu", "bugün", "sıfatlı (c)"], [[r.group, r.player, r.today, r.labeled] for r in sub.itertuples()]))
    L.append("\n## 3. Garip görünen etiketler (elle işaretli)\n")
    if ODD:
        look = {}
        for ss in frames:
            dd = frames[ss].reset_index(drop=True)
            for r_ in labs[CHOSEN][ss].itertuples():
                look[(ss, norm(dd.at[r_.Index, "PLAYER_NAME"]))] = type("R", (), {"today": r_.arch, "labeled": r_.label})
        look = {k: v for k, v in look.items()}
        rows2 = []
        for s, p, why in ODD:
            r = look.get((s, norm(p)))
            rows2.append([s, p, r.today if r else "?", r.labeled if r else "?", why])
        L.append(_md_table(["sezon", "oyuncu", "bugün", "sıfatlı", "neden garip"], rows2))
    L.append("\n## 4. Karttaki yer: etiket uzunluğu (karakter)\n")
    for s in [x for x in ("2025-26", "2026-27") if x in frames]:
        ln = lengths(frames, labs, s)
        L.append(f"- **{s}**: ortalama {ln['mean']}, %95 {ln['p95']}, en uzun {ln['max']}. En uzun 8: " + "; ".join(f"{k} ({n})" for k, n in ln["top"]))
    L.append("- Yalnız arketip adı en uzun 'Rim Runner' (10); 2 sıfat + isim en kötü durumda iki satıra taşar. Öneri: kartta ad büyük, sıfatlar küçük rozet/alt satır; `(est.)` rozet olarak ayrı.")
    return "\n".join(L) + "\n", csv


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api-2026-27", action="store_true", help="2026-27'yi herkese açık API'den çek (2 istek) ve docs/reports/ altına kaydet")
    a = ap.parse_args(argv)
    frames = load_local()
    d27 = load_2627(a.api_2026_27)
    if d27 is not None:
        frames["2026-27"] = d27
    redundant, red_tab = redundancy(frames)
    labs = run_all(frames, redundant)
    met = metrics(frames, labs)
    md, csv = write_report(frames, labs, red_tab, redundant, met, "2026-27" in frames)
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "sifatli-etiketler.md").write_text(md, encoding="utf-8")
    csv.to_csv(REPORTS / "sifatli-etiketler.csv", index=False, encoding="utf-8")
    print("yazıldı", len(csv), "satır")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
