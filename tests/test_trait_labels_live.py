# -*- coding: utf-8 -*-
"""Sıfatlı etiketler (canlı ek alanlar): bilinen oyuncular, yasaklı çiftler, anahtar kapalıyken yanıt aynı, sahte volume ile 1996-2012, güncel sezon histerezisi."""
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "config")]
from src import build_trait_labels as btl                      # noqa: E402
from src import sifatli_etiket as se                           # noqa: E402


@pytest.fixture()
def vol(tmp_path, monkeypatch):
    from api import season_data as sd, trait_labels_live as tl
    monkeypatch.setattr(sd, "SEASON_DIR", tmp_path)
    monkeypatch.setenv(tl.FLAG, "1")
    tl._cache["key"] = None
    return tmp_path, tl


def test_bilinen_oyuncular(vol):
    _, tl = vol
    assert tl.lookup("1987-88", "Michael Jordan", "CHI")[0] == "Scoring"
    shai = tl.lookup("2025-26", "Shai Gilgeous-Alexander", "OKC")
    assert shai[0] == "Gravity" and shai[2] is False                     # gerçek (tahmini değil) Gravity, birinci
    curry = tl.lookup("2025-26", "Stephen Curry", "GSW")
    assert curry[0] == "Gravity" and curry[2] is True                    # tahmini Gravity: ayrı bayrak
    assert tl.lookup("2025-26", "Stephen Curry")[0] == "Gravity"         # takımsız (isim) eşleşmesi
    assert tl.lookup("1999-00", "Nobody Atall") is None


def test_yasakli_ciftler_hicbir_sezonda_cikmaz_ve_all_around_yok():
    d = pd.read_parquet(btl.STATIC)
    red = se.v2_redundant(btl._red(), "A", plus=True)
    ban_pairs = {(n, m) for m in se.MODS for n in se.NOUNS if (n, m) in red}
    for k, v in getattr(se, "BAN", {}).items():                           # {sıfat: {arketipler}} ya da {(arketip, sıfat): neden}
        if isinstance(k, tuple):
            ban_pairs.add(k)
        else:
            ban_pairs |= {(n, k) for n in v}
    for k in getattr(se, "EXTRA_BAN", {}):
        ban_pairs.add(k if isinstance(k, tuple) else k)
    got = set(zip(d["arch"], d["adj"])) | {(a, x) for a, x in zip(d["arch"], d["adj2"]) if x}
    assert not (got & ban_pairs), sorted(got & ban_pairs)[:5]
    assert ("Anchor", "Playmaking") not in got and "All-Around" not in set(d["adj"]) | set(d["adj2"])
    assert d["season"].min() == "1983-84" and "2025-26" in set(d["season"]) and "1996-97" not in set(d["season"])


def test_havuz_disi_sifatsiz_ve_donem_kumeleri():
    d = pd.read_parquet(btl.STATIC)
    assert set(d[d["season"] <= "1995-96"]["adj"]) <= {"Scoring", "Playmaking", "Stretch"}
    assert d["gp"].min() > 0


def test_sahte_volume_1996_2012_shaq_kobe(vol):
    out, tl = vol
    f = out / "trait_labels"; f.mkdir()
    pd.DataFrame([{"season": "2000-01", "nm": "shaquille oneal", "team": "LAL", "pid": 1, "gp": 74, "arch": "Anchor", "adj": "Scoring", "adj2": "", "est": False},
                  {"season": "2005-06", "nm": "kobe bryant", "team": "LAL", "pid": 2, "gp": 80, "arch": "Engine", "adj": "Scoring", "adj2": "Shotmaker", "est": False}]).to_parquet(f / "live_old.parquet")
    tl._cache["key"] = None
    assert tl.lookup("2000-01", "Shaquille O'Neal", "LAL")[0] == "Scoring" and tl.lookup("2005-06", "Kobe Bryant", "LAL")[:2] == ("Scoring", "Shotmaker")
    h = tl.health()
    assert h["old_ready"] is True and h["enabled"] and h["players_with_adj"] > 2 and h["seasons"] >= 15
    payload = {"season": "2000-01", "players": [{"PLAYER_NAME": "Shaquille O'Neal", "TEAM_ABBREVIATION": "LAL", "primary_arch": "Anchor"}, {"PLAYER_NAME": "X", "primary_arch": "Hub"}]}
    r = tl.annotate(payload, "2000-01")["players"]
    assert r[0]["trait_adj"] == "Scoring" and r[1]["trait_adj"] is None and r[1]["trait_est"] is False


def test_dosya_yoksa_sifatsiz_hata_yok(vol, monkeypatch):
    out, tl = vol
    monkeypatch.setattr(tl, "STATIC", out / "yok.parquet")
    tl._cache["key"] = None
    assert tl.lookup("2000-01", "Shaquille O'Neal") is None
    h = tl.health()
    assert h["old_ready"] is False and h["players_with_adj"] == 0 and h["error"] is None


def test_anahtar_kapaliyken_yanit_ayni_aciksa_yalniz_ek_alanlar(vol, monkeypatch):
    from fastapi.testclient import TestClient
    import api.main as m
    _, tl = vol
    c = TestClient(m.app)
    monkeypatch.setenv(tl.FLAG, "0")
    off = c.get("/api/players?limit=60").json()
    assert all("trait_adj" not in p for p in off["players"]) and tl.health()["enabled"] is False
    monkeypatch.setenv(tl.FLAG, "1")
    on = c.get("/api/players?limit=60").json()
    assert any(p.get("trait_adj") for p in on["players"])
    for p in on["players"]:
        for k in ("trait_adj", "trait_adj2", "trait_est"):
            assert k in p
            p.pop(k)
    assert on == off                                                         # ek alanlar çıkarılınca yanıt birebir aynı
    # tarihsel uç + tek oyuncu + kariyer: sezon bağlamı
    h = c.get("/api/historical/1987-88?search=Jordan").json()["players"][0]
    assert h["primary_arch"] and h["trait_adj"] == "Scoring"
    s = c.get("/api/players/Shai Gilgeous-Alexander/scores").json()
    assert s["trait_adj"] == "Gravity" and s["trait_est"] is False
    assert "trait_adj" not in c.get("/api/gleague/players?limit=5").json()["players"][0]


def test_saglik_alani_sync_health(vol):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from api import rankit
    app = FastAPI(); app.include_router(rankit.router)
    body = TestClient(app).get("/api/rankit/sync-health").json()
    assert set(body["trait_labels_live"]) >= {"enabled", "seasons", "players_with_adj", "current_season_at", "old_ready", "error"}


def test_guncel_sezon_histerezis_onceki_sezondan_sonra_onceki_calistirmadan(vol):
    out, tl = vol
    base = ROOT / "data" / "2025-26__player_scores.parquet"
    r1 = btl.build_current(out, "2026-27", data_file=base)
    assert r1["prior_source"] == "season:2025-26" and r1["prior_players"] > 100 and r1["rows"] > 50
    first = pd.read_parquet(out / "trait_labels" / "live_current.parquet")
    r2 = btl.build_current(out, "2026-27", data_file=base)
    assert r2["prior_source"] == "previous_run"                              # günlük yeniden hesap önceki günkü etiketten
    second = pd.read_parquet(out / "trait_labels" / "live_current.parquet")
    a = first.set_index("nm")["adj"]; b = second.set_index("nm")["adj"]
    assert (a.reindex(b.index) == b).mean() > 0.98                           # aynı veri → etiket oynamaz
    tl._cache["key"] = None
    assert tl.health()["current_season_at"] and "2026-27" in tl._load()["seasons"]


def test_refresh_current_yalniz_staticte_olmayan_sezonda_ve_hata_kaydeder(vol, monkeypatch):
    out, tl = vol
    from api import season_data as sd
    monkeypatch.setattr(sd, "current_season", lambda: "2025-26")
    assert tl.refresh_current(runner=lambda *a, **k: (_ for _ in ()).throw(AssertionError("çalışmamalı"))) is None
    monkeypatch.setattr(sd, "current_season", lambda: "2026-27")
    def bad(cmd, **kw):
        raise RuntimeError("boom")
    assert tl.refresh_current(runner=bad)["ok"] is False
    assert json.loads((out / "trait_labels" / "_live_status.json").read_text())["ok"] is False and tl.health()["error"] == "RuntimeError: boom"


def test_build_old_gercek_sekilli_sahte_tablolarla_uctan_uca(vol):
    """1996-2012 üretimi (ayrı süreç işinin gövdesi): isim+takım eşleşmesi, dönem kümesi, atomik dosya; çağrı gerçek (yutulan hata yok)."""
    out, tl = vol
    sys.path.insert(0, str(ROOT / "tests"))
    from test_raw_history import _fake_tables
    from src import raw_history as rh
    real = pd.read_parquet(ROOT / "data" / "2025-26__merged_bref.parquet").drop_duplicates("PLAYER_ID").reset_index(drop=True)
    hist = pd.read_parquet(ROOT / "data" / "historical__labeled.parquet", columns=["SEASON", "PLAYER_NAME", "TEAM_ABBREVIATION"])
    for s in rh.old_seasons():
        h = hist[hist["SEASON"] == s].drop_duplicates("PLAYER_NAME")
        names = h["PLAYER_NAME"].tolist()
        r = real.head(len(names)).copy()
        _fake_tables(out, s, r, pid_offset=10_000_000, names=names)
    res = btl.build_old(out)
    assert len(res["seasons"]) == 17 and res["rows"] > 0 and res["metrics"]
    df = pd.read_parquet(out / "trait_labels" / "live_old.parquet")
    assert set(df["season"]) <= set(rh.old_seasons()) and set(df["adj"]) <= btl.ACCEPT_1996_2012 and set(df["adj2"]) - {""} <= btl.ACCEPT_1996_2012
    assert not (out / "trait_labels" / "live_old.tmp").exists() and "Heliocentric" not in set(df["adj"]) | set(df["adj2"])
    tl._cache["key"] = None
    assert tl.health()["old_ready"] and "2005-06" in tl._load()["seasons"]


def test_kariyer_zaman_cizelgesi_ad_ustten_miras(vol):
    from fastapi.testclient import TestClient
    import api.main as m
    j = TestClient(m.app).get("/api/player/career?name=Michael Jordan").json()
    by = {e["season"]: e for e in j["seasons"]}
    assert by["1987-88"]["trait_adj"] == "Scoring" and all("trait_est" in e for e in j["seasons"] if e.get("primary_arch"))


def test_arketip_degistiyse_eski_sifat_gosterilmez(vol):
    """Sıfat, üretildiği arketibe aittir: yanıtın primary_arch'ı farklıysa (yeni hesap) sıfat boş döner."""
    _, tl = vol
    row = {"PLAYER_NAME": "Shai Gilgeous-Alexander", "TEAM_ABBREVIATION": "OKC"}
    same = tl.annotate({**row, "primary_arch": "Engine"}, "2025-26")
    other = tl.annotate({**row, "primary_arch": "Force"}, "2025-26")
    assert same["trait_adj"] == "Gravity"
    assert other["trait_adj"] is None and other["trait_adj2"] is None and other["trait_est"] is False


def test_acilista_eksik_guncel_sezon_bir_kez_uretilir(vol, monkeypatch):
    out, tl = vol
    from api import season_data as sd
    calls = []
    monkeypatch.setattr(tl, "refresh_current", lambda runner=None: calls.append(1))
    monkeypatch.setattr(sd, "current_season", lambda: "2026-27")
    skor = out / "2026-27__player_scores.parquet"
    monkeypatch.setattr(sd, "season_file", lambda s, k: skor)
    tl.ensure_current(); assert calls == []                              # skor dosyası yok
    skor.write_bytes(b"x"); tl.ensure_current(); assert calls == [1]
    f = out / "trait_labels"; f.mkdir()
    pd.DataFrame([{"season": "2026-27", "nm": "a", "team": "X", "pid": 1, "gp": 20, "arch": "Hub", "adj": "Scoring", "adj2": "", "est": False}]).to_parquet(f / "live_current.parquet")
    tl.ensure_current(); assert calls == [1]                             # zaten var


def test_govde_onbellegi_icerik_degisince_yenilenir(vol):
    """Aynı gövde saklanan sonucu alır; gövde değişirse yeni sonuç üretilir; gzip'li gövde de aynı alanları taşır."""
    import gzip
    _, tl = vol
    tl._bodies.clear()
    def b(arch):
        return json.dumps({"PLAYER_NAME": "Shai Gilgeous-Alexander", "primary_arch": arch}).encode()
    a1 = tl.annotate_body(b("Engine"), False, "/api/players", {"season": "2025-26"})
    assert tl.annotate_body(b("Engine"), False, "/api/players", {"season": "2025-26"}) is a1
    assert json.loads(a1)["trait_adj"] == "Gravity"
    assert json.loads(tl.annotate_body(b("Force"), False, "/api/players", {"season": "2025-26"}))["trait_adj"] is None
    assert json.loads(gzip.decompress(tl.annotate_body(gzip.compress(b("Engine")), True, "/api/players", {"season": "2025-26"})))["trait_adj"] == "Gravity"


def test_baglam_sezonu_ucun_gercekten_dondurdugu_sezondur(vol, monkeypatch):
    """/api/players 'season' parametresini yok sayar → güncel sezon; gerçek lineup'lar LINEUP_SEASON; diğerleri parametreye uyar."""
    _, tl = vol
    from api import season_data as sd
    monkeypatch.setattr(sd, "current_season", lambda: "2026-27")
    assert tl.context_season("/api/players", {"season": "2025-26"}) == "2026-27"
    assert tl.context_season("/api/real-lineups", {}) == sd.LINEUP_SEASON
    assert tl.context_season("/api/lineup-compat", {}) == "2026-27"
    assert tl.context_season("/api/teams/CHI/players", {"season": "1995-96"}) == "1995-96"
    assert tl.context_season("/api/historical/1987-88", {}) == "1987-88"
