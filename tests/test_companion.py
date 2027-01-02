# -*- coding: utf-8 -*-
"""Eşlik (companion) uygulamalar: giriş devri (uygulamaya bağlı kod, PKCE zorunlu) + belge eşitleme (iyimser kilit, sınırlar, kullanıcı yalıtımı)."""
import base64
import hashlib
import json
import os
import secrets
import tempfile
import uuid
from pathlib import Path

import pytest

os.environ.setdefault("DB_PATH", str(Path(tempfile.mkdtemp()) / "companion.db"))
APPS = "alpha=alphaapp,beta=betaapp"


@pytest.fixture()
def client(monkeypatch):
    import api.main as M
    from api import companion as C
    M._RL.clear(); M._AUTH_HITS.clear(); C._hits.clear()
    monkeypatch.setenv("COMPANION_APPS", APPS)
    from fastapi.testclient import TestClient
    with TestClient(M.app) as c:
        yield c
    M._RL.clear(); C._hits.clear()


def _register(client):
    tag = uuid.uuid4().hex[:10]
    r = client.post("/api/auth/register", json={"email": f"cp-{tag}@example.test", "username": f"cp{tag}", "password": "correct-horse-1"})
    assert r.status_code == 200, r.text
    d = r.json()
    return d["token"], d["user"]["id"]


def _h(t):
    return {"Authorization": f"Bearer {t}"}


def _pkce():
    v = secrets.token_urlsafe(32)
    return v, base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).rstrip(b"=").decode()


def _code(client, token, app=None, challenge=None, adult=True):
    body = {k: v for k, v in (("app", app), ("challenge", challenge), ("adult", adult if app and app != "rankit" else None)) if v is not None}
    return client.post("/api/auth/mobile-code", json=body or None, headers=_h(token))


def _login(client, token, app="alpha"):
    v, ch = _pkce()
    r = _code(client, token, app, ch)
    assert r.status_code == 200, r.text
    x = client.post("/api/auth/mobile-exchange", json={"code": r.json()["code"], "verifier": v, "app": app})
    assert x.status_code == 200, x.text
    return x.json()["token"]


# ── giriş devri ──────────────────────────────────────────────────────────────

def test_eski_rankit_istemcisi_birebir_ayni(client):
    token, _ = _register(client)
    r = _code(client, token)                                              # gövde yok
    assert r.status_code == 200 and set(r.json()) == {"code", "expires_in", "deep_link"} and r.json()["deep_link"].startswith("rankit://auth?code=")
    assert client.post("/api/auth/mobile-exchange", json={"code": r.json()["code"]}).status_code == 200
    r = _code(client, token, "rankit")
    assert r.status_code == 200 and "app" not in r.json() and r.json()["deep_link"].startswith("rankit://")


def test_bilinmeyen_uygulama_400_ve_scheme_istemciden_alinmaz(client):
    token, _ = _register(client)
    _, ch = _pkce()
    assert _code(client, token, "nope", ch).status_code == 400
    r = client.post("/api/auth/mobile-code", json={"app": "alpha", "challenge": ch, "adult": True, "scheme": "evil", "deep_link": "evil://x"}, headers=_h(token))
    assert r.status_code == 200 and r.json()["deep_link"].startswith("alphaapp://auth?code=") and r.json()["app"] == "alpha"


def test_rankit_disi_uygulamada_pkce_zorunlu(client):
    token, _ = _register(client)
    r = _code(client, token, "alpha")
    assert r.status_code == 400 and r.json()["code"] == "auth.app_pkce_required"


def test_kod_uygulamaya_bagli_takasta_eslesmeli(client):
    token, _ = _register(client)
    v, ch = _pkce()
    code = _code(client, token, "alpha", ch).json()["code"]
    assert client.post("/api/auth/mobile-exchange", json={"code": code, "verifier": v, "app": "beta"}).status_code == 401   # başka uygulama
    assert client.post("/api/auth/mobile-exchange", json={"code": code, "verifier": v, "app": "alpha"}).status_code == 401   # kod yandı
    code = _code(client, token, "alpha", ch).json()["code"]
    assert client.post("/api/auth/mobile-exchange", json={"code": code, "verifier": v}).status_code == 401                    # app belirtilmedi = rankit
    code = _code(client, token, "alpha", ch).json()["code"]
    assert client.post("/api/auth/mobile-exchange", json={"code": code, "verifier": v, "app": "alpha"}).status_code == 200
    rk = _code(client, token).json()["code"]                                                                                  # rankit kodu başka uygulamada geçmez
    assert client.post("/api/auth/mobile-exchange", json={"code": rk, "app": "alpha"}).status_code == 401


def test_tekrar_kullanilan_ve_suresi_gecmis_kod(client):
    token, _ = _register(client)
    v, ch = _pkce()
    code = _code(client, token, "alpha", ch).json()["code"]
    assert client.post("/api/auth/mobile-exchange", json={"code": code, "verifier": v, "app": "alpha"}).status_code == 200
    assert client.post("/api/auth/mobile-exchange", json={"code": code, "verifier": v, "app": "alpha"}).status_code == 401
    code = _code(client, token, "alpha", ch).json()["code"]
    from api.db import get_conn
    with get_conn() as conn:
        conn.execute("UPDATE mobile_auth_codes SET expires_at=datetime('now','-1 minute') WHERE code_hash=?", (hashlib.sha256(code.encode()).hexdigest(),))
    assert client.post("/api/auth/mobile-exchange", json={"code": code, "verifier": v, "app": "alpha"}).status_code == 401


def test_yanlis_dogrulayici_reddedilir(client):
    token, _ = _register(client)
    _, ch = _pkce()
    code = _code(client, token, "alpha", ch).json()["code"]
    assert client.post("/api/auth/mobile-exchange", json={"code": code, "verifier": "x" * 43, "app": "alpha"}).status_code == 401


# ── belge eşitleme ───────────────────────────────────────────────────────────

def _put(client, t, doc, body, base=0, app="alpha"):
    return client.put(f"/api/companion/{app}/docs/{doc}", json={"base_rev": base, "body": body}, headers=_h(t))


def test_oturum_zorunlu_ve_bilinmeyen_uygulama(client):
    assert client.get("/api/companion/alpha/docs").status_code == 401
    t, _ = _register(client)
    assert client.get("/api/companion/nope/docs", headers=_h(t)).status_code == 404


def test_olustur_oku_guncelle_liste_artimli(client):
    t, _ = _register(client)
    r = _put(client, t, "notes", {"a": [1, 2, {"b": None}]})
    assert r.status_code == 200 and r.json()["rev"] == 1 and r.json()["size"] > 0 and r.json()["deleted"] is False
    assert client.get("/api/companion/alpha/docs/notes", headers=_h(t)).json()["body"] == {"a": [1, 2, {"b": None}]}
    r2 = _put(client, t, "notes", "yeni", base=1)
    assert r2.json()["rev"] > 1                                           # rev hesap+uygulama sayacından: artan (ardışık olmayabilir)
    _put(client, t, "other", 5)
    lst = client.get("/api/companion/alpha/docs", headers=_h(t)).json()
    assert {d["id"] for d in lst["docs"]} == {"notes", "other"} and set(lst["docs"][0]) == {"id", "rev", "updated_at", "size", "deleted", "seq"}
    cur = lst["cursor"]
    r3 = _put(client, t, "notes", "v3", base=r2.json()["rev"])
    inc = client.get(f"/api/companion/alpha/docs?since={cur}", headers=_h(t)).json()
    assert [d["id"] for d in inc["docs"]] == ["notes"] and inc["docs"][0]["rev"] == r3.json()["rev"] > r2.json()["rev"]


def test_rev_cakismasi_409_sessiz_ezme_yok(client):
    t, _ = _register(client)
    _put(client, t, "d", 1)
    r2 = _put(client, t, "d", 2, base=1).json()["rev"]
    r = _put(client, t, "d", "ezme", base=1)
    assert r.status_code == 409 and r.json()["code"] == "companion.rev_conflict" and r.json()["params"]["rev"] == r2
    assert _put(client, t, "d", "var", base=0).status_code == 409                       # var olan belgeye base_rev=0 ile yazılamaz
    assert client.get("/api/companion/alpha/docs/d", headers=_h(t)).json()["body"] == 2
    assert _put(client, t, "yeni", 1, base=7).status_code == 409                        # olmayan belgeye base_rev>0


def test_baska_kullanici_belgesi_404_ve_uygulama_karismaz(client):
    a, _ = _register(client); b, _ = _register(client)
    _put(client, a, "secret", {"x": 1})
    assert client.get("/api/companion/alpha/docs/secret", headers=_h(b)).status_code == 404
    assert client.delete("/api/companion/alpha/docs/secret", headers=_h(b)).status_code == 404
    assert client.get("/api/companion/alpha/docs", headers=_h(b)).json()["docs"] == []
    assert _put(client, b, "secret", {"y": 2}).status_code == 200                       # b'nin kendi belgesi; a'nınkini ezmez
    assert client.get("/api/companion/alpha/docs/secret", headers=_h(a)).json()["body"] == {"x": 1}
    assert client.get("/api/companion/beta/docs/secret", headers=_h(a)).status_code == 404   # uygulama karışmaz
    assert client.get("/api/companion/beta/docs", headers=_h(a)).json()["docs"] == []


def test_silme_mezar_tasi_ve_yeniden_olusturma(client):
    t, _ = _register(client)
    _put(client, t, "d", "x")
    assert client.delete("/api/companion/alpha/docs/d?base_rev=9", headers=_h(t)).status_code == 409
    r = client.delete("/api/companion/alpha/docs/d?base_rev=1", headers=_h(t))
    assert r.status_code == 200 and r.json()["deleted"] is True and r.json()["rev"] > 1; tomb = r.json()["rev"]
    assert client.get("/api/companion/alpha/docs/d", headers=_h(t)).status_code == 404
    lst = client.get("/api/companion/alpha/docs", headers=_h(t)).json()["docs"]
    assert lst[0]["deleted"] is True and lst[0]["size"] == 0
    assert client.delete("/api/companion/alpha/docs/d", headers=_h(t)).status_code == 404
    assert _put(client, t, "d", "geri", base=tomb).json()["rev"] > tomb
    # 90 günden eski mezar taşı temizlenir
    client.delete("/api/companion/alpha/docs/d", headers=_h(t))
    from api.db import get_conn
    with get_conn() as conn:
        conn.execute("UPDATE companion_docs SET deleted_at=datetime('now','-91 days')")
    assert client.get("/api/companion/alpha/docs", headers=_h(t)).json()["docs"] == []


def test_sinirlar(client, monkeypatch):
    from api import companion as C
    t, _ = _register(client)
    r = _put(client, t, "big", "x" * (C.DOC_MAX_BYTES + 10))
    assert r.status_code == 413 and r.json()["code"] == "companion.doc_too_large"
    assert client.put("/api/companion/alpha/docs/raw", content=b"x" * (C.DOC_MAX_BYTES + 5000), headers=_h(t)).status_code == 413
    assert client.put("/api/companion/alpha/docs/bad", content=b"{not json", headers=_h(t)).status_code == 400
    assert client.put("/api/companion/alpha/docs/bad", json={"base_rev": "x", "body": 1}, headers=_h(t)).status_code == 400
    assert client.put("/api/companion/alpha/docs/bad", json={"body": float("1e999") if False else 1, "base_rev": -1}, headers=_h(t)).status_code == 400
    assert client.get("/api/companion/alpha/docs/bad%20id", headers=_h(t)).status_code == 400
    monkeypatch.setattr(C, "MAX_DOCS", 3)
    for i in range(3):
        assert _put(client, t, f"d{i}", i).status_code == 200
    r = _put(client, t, "d3", 3)
    assert r.status_code == 413 and r.json()["code"] == "companion.doc_limit"
    d0 = _put(client, t, "d0", "güncelleme", base=1)
    assert d0.status_code == 200                                                         # mevcut belge güncellenebilir
    client.delete("/api/companion/alpha/docs/d1", headers=_h(t))
    assert _put(client, t, "d3", 3).status_code == 200                                  # silinen sayıdan düşer
    monkeypatch.setattr(C, "MAX_DOCS", 500)
    monkeypatch.setattr(C, "MAX_TOTAL_BYTES", 100)
    r = _put(client, t, "d4", "y" * 200)
    assert r.status_code == 413 and r.json()["code"] == "companion.storage_limit"
    assert _put(client, t, "d0", "k", base=d0.json()["rev"]).status_code == 200         # kendi eski boyutu sayılmaz


def test_hiz_siniri(client, monkeypatch):
    from api import companion as C
    t, _ = _register(client)
    monkeypatch.setattr(C, "WRITE_LIMIT", 3)
    codes = [_put(client, t, f"r{i}", i).status_code for i in range(5)]
    assert codes[:3] == [200] * 3 and codes[3:] == [429, 429]
    assert client.get("/api/companion/alpha/docs", headers=_h(t)).status_code == 200      # okuma ayrı sayaç


def test_hesap_silinince_belgeler_gider_ve_disa_aktarima_girer(client):
    from api.db import get_conn
    import api.main as M
    t, uid = _register(client)
    _put(client, t, "keep", {"k": 1}); _put(client, t, "gone", 2); client.delete("/api/companion/alpha/docs/gone", headers=_h(t))
    ex = M._build_export(uid)
    assert [d["id"] for d in ex["companion_docs"]] == ["keep"] and ex["companion_docs"][0]["body"] == {"k": 1} and ex["companion_docs"][0]["app"] == "alpha"
    with get_conn() as conn:
        M._delete_account(conn, uid)
    with get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM companion_docs WHERE user_id=?", (uid,)).fetchone()[0] == 0


def test_cors_degismedi():
    import api.main as M
    assert "capacitor://localhost" in M.MOBILE_ORIGINS                       # uygulamalar mevcut MOBILE_ORIGINS'i kullanır


# ── sayaç (geri gitmez), geçiş, tam yeniden alma ─────────────────────────────

def test_sayac_silme_izi_temizlense_de_geri_gitmez_ve_eski_since_resync(client):
    from api.db import get_conn
    t, uid = _register(client)
    revs = [_put(client, t, "a", 1).json()["rev"]]
    revs.append(client.delete("/api/companion/alpha/docs/a", headers=_h(t)).json()["rev"])
    cursor_old = client.get("/api/companion/alpha/docs", headers=_h(t)).json()["cursor"]
    with get_conn() as conn:
        conn.execute("UPDATE companion_docs SET deleted_at=datetime('now','-91 days')")
    lst = client.get("/api/companion/alpha/docs", headers=_h(t)).json()            # temizlik burada olur
    assert lst["docs"] == [] and lst["floor"] >= revs[-1]
    again = _put(client, t, "a", 2).json()["rev"]                                  # silinen belge yeniden: rev baştan (1) verilmez
    assert again > revs[-1]
    r = client.get(f"/api/companion/alpha/docs?since={cursor_old - 1}", headers=_h(t))      # silme izi temizlendi → eski imleç
    assert r.status_code == 410 and r.json()["code"] == "companion.resync_required" and r.json()["params"]["floor"] == lst["floor"]
    full = client.get("/api/companion/alpha/docs?since=0", headers=_h(t)).json()           # tam liste: since=0 her zaman geçerli
    assert [d["id"] for d in full["docs"]] == ["a"]
    assert client.get(f"/api/companion/alpha/docs?since={cursor_old - 1}&floor={full['floor']}", headers=_h(t)).status_code == 200   # sayfalama için floor
    assert client.get(f"/api/companion/alpha/docs?since={full['cursor']}", headers=_h(t)).status_code == 200                   # güncel imleç
    with get_conn() as conn:
        assert conn.execute("SELECT counter FROM companion_counters WHERE user_id=? AND app='alpha'", (uid,)).fetchone()[0] == again


def test_gecis_iki_kez_calisir_ve_sayaci_dusurmez(client):
    from api import db
    from api.db import get_conn
    t, uid = _register(client)
    _put(client, t, "x", 1); _put(client, t, "y", 2)
    with get_conn() as conn:
        conn.execute("DELETE FROM companion_counters WHERE user_id=?", (uid,))               # eski sürümden gelen veri: sayaç yok
    db.init_db(); db.init_db()                                                               # iki kez
    with get_conn() as conn:
        c = conn.execute("SELECT counter FROM companion_counters WHERE user_id=? AND app='alpha'", (uid,)).fetchone()[0]
        assert c == conn.execute("SELECT MAX(MAX(seq),MAX(rev)) FROM companion_docs WHERE user_id=?", (uid,)).fetchone()[0]
        conn.execute("UPDATE companion_counters SET counter=counter+50 WHERE user_id=?", (uid,))
    db.init_db()
    with get_conn() as conn:
        assert conn.execute("SELECT counter FROM companion_counters WHERE user_id=?", (uid,)).fetchone()[0] == c + 50       # asla düşmez
    assert _put(client, t, "z", 3).json()["rev"] == c + 51


def test_eszamanli_yazmalar_tekil_ve_artan_rev(client):
    import threading
    t, _ = _register(client)
    out = []
    def go(i):
        r = _put(client, t, f"c{i}", i)
        out.append((r.status_code, r.json().get("rev")))
    th = [threading.Thread(target=go, args=(i,)) for i in range(8)]
    [x.start() for x in th]; [x.join() for x in th]
    assert [c for c, _ in out] == [200] * 8 and len({r for _, r in out}) == 8
    # aynı belgeye eşzamanlı aynı base_rev: biri kazanır, diğerleri 409
    _put(client, t, "same", 0)
    res = []
    def race():
        res.append(_put(client, t, "same", "w", base=client.get("/api/companion/alpha/docs/same", headers=_h(t)).json()["rev"]).status_code)
    th = [threading.Thread(target=race) for _ in range(4)]
    [x.start() for x in th]; [x.join() for x in th]
    assert res.count(200) >= 1 and set(res) <= {200, 409}


def test_companion_apps_bos_iken_yalniz_ilk_uygulama(client, monkeypatch):
    monkeypatch.delenv("COMPANION_APPS", raising=False)
    token, _ = _register(client)
    _, ch = _pkce()
    assert _code(client, token, "alpha", ch).status_code == 400                    # bilinmeyen
    assert _code(client, token).status_code == 200 and "app" not in _code(client, token).json()
    assert client.get("/api/companion/alpha/docs", headers=_h(token)).status_code == 404
    assert client.post("/api/companion/alpha/auth/refresh", json={"refresh_token": "x"}).status_code == 404
    monkeypatch.setenv("COMPANION_APPS", "bozuk,=x,a=,Alpha=ok,9bad=x")
    assert _code(client, token, "alpha", ch).status_code == 200                    # büyük/küçük normalize; bozuk girdiler atlanır


# ── oturum yenileme ──────────────────────────────────────────────────────────

def _first(client, token, app="alpha"):
    v, ch = _pkce()
    code = _code(client, token, app, ch).json()["code"]
    r = client.post("/api/auth/mobile-exchange", json={"code": code, "verifier": v, "app": app})
    assert r.status_code == 200, r.text
    return r.json()


def test_rankit_yaniti_degismedi_yenileme_anahtari_yalniz_eslik_uygulamasinda(client):
    token, _ = _register(client)
    rk = client.post("/api/auth/mobile-exchange", json={"code": _code(client, token).json()["code"]}).json()
    assert set(rk) == {"token", "user"}
    d = _first(client, token)
    assert set(d) == {"token", "user", "expires_in", "refresh_token", "refresh_expires_in"} and d["expires_in"] == 7 * 86400 and 59 * 86400 < d["refresh_expires_in"] <= 60 * 86400
    from api.db import get_conn
    with get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM companion_refresh_tokens WHERE token_hash=?", (d["refresh_token"],)).fetchone()[0] == 0     # ham değer saklanmaz
        assert conn.execute("SELECT COUNT(*) FROM companion_refresh_tokens").fetchone()[0] >= 1


def test_yenileme_doner_eski_anahtar_ikinci_kez_aileyi_iptal_eder(client):
    token, _ = _register(client)
    d = _first(client, token)
    r1 = client.post("/api/companion/alpha/auth/refresh", json={"refresh_token": d["refresh_token"]})
    assert r1.status_code == 200 and r1.json()["refresh_token"] != d["refresh_token"] and client.get("/api/auth/me", headers=_h(r1.json()["token"])).status_code == 200
    r2 = client.post("/api/companion/alpha/auth/refresh", json={"refresh_token": r1.json()["refresh_token"]})
    assert r2.status_code == 200
    stolen = client.post("/api/companion/alpha/auth/refresh", json={"refresh_token": d["refresh_token"]})            # eski anahtar tekrar
    assert stolen.status_code == 401 and stolen.json()["code"] == "auth.refresh_invalid"
    assert client.post("/api/companion/alpha/auth/refresh", json={"refresh_token": r2.json()["refresh_token"]}).status_code == 401   # aile iptal


def test_baska_uygulama_ve_gecersiz_anahtar_ve_sifre_degisimi(client):
    token, _ = _register(client)
    d = _first(client, token)
    assert client.post("/api/companion/beta/auth/refresh", json={"refresh_token": d["refresh_token"]}).status_code == 401
    assert client.post("/api/companion/alpha/auth/refresh", json={"refresh_token": "x" * 40}).status_code == 401
    assert client.post("/api/companion/alpha/auth/refresh", json={"refresh_token": ""}).status_code == 401
    assert client.post("/api/companion/rankit/auth/refresh", json={"refresh_token": d["refresh_token"]}).status_code == 404     # mevcut uygulamada yenileme yok
    from api.db import get_conn
    d2 = _first(client, token)
    with get_conn() as conn:                                                           # şifre değişimi token_version'ı artırır
        conn.execute("UPDATE users SET token_version=token_version+1 WHERE id=(SELECT user_id FROM companion_refresh_tokens ORDER BY id DESC LIMIT 1)")
    r = client.post("/api/companion/alpha/auth/refresh", json={"refresh_token": d2["refresh_token"]})
    assert r.status_code == 401


def test_cikis_aileyi_iptal_eder_ve_hesap_silinince_anahtarlar_gider(client):
    import api.main as M
    from api.db import get_conn
    token, uid = _register(client)
    d = _first(client, token)
    assert client.post("/api/companion/alpha/auth/logout", json={"refresh_token": d["refresh_token"]}).json() == {"ok": True}
    assert client.post("/api/companion/alpha/auth/refresh", json={"refresh_token": d["refresh_token"]}).status_code == 401
    assert client.post("/api/companion/alpha/auth/logout", json={"refresh_token": "bilinmeyen"}).status_code == 200
    d = _first(client, token)
    _put(client, token, "k", 1)
    with get_conn() as conn:
        M._delete_account(conn, uid)
    with get_conn() as conn:
        for tbl in ("companion_refresh_tokens", "companion_counters", "companion_docs"):
            assert conn.execute(f"SELECT COUNT(*) FROM {tbl} WHERE user_id=?", (uid,)).fetchone()[0] == 0
    assert client.post("/api/companion/alpha/auth/refresh", json={"refresh_token": d["refresh_token"]}).status_code == 401


def test_aile_mutlak_ust_sinir_ve_kayan_sure(client):
    from api.db import get_conn
    token, _ = _register(client)
    d = _first(client, token)
    with get_conn() as conn:
        conn.execute("UPDATE companion_refresh_tokens SET family_expires_at=datetime('now','+2 days')")
    r = client.post("/api/companion/alpha/auth/refresh", json={"refresh_token": d["refresh_token"]}).json()
    assert r["refresh_expires_in"] <= 2 * 86400 + 5                                      # aile sınırı yenileme süresini kısaltır
    with get_conn() as conn:
        conn.execute("UPDATE companion_refresh_tokens SET expires_at=datetime('now','-1 minute')")
    assert client.post("/api/companion/alpha/auth/refresh", json={"refresh_token": r["refresh_token"]}).status_code == 401      # süresi geçmiş


# ── kısa tekrar penceresi (yanıt ağda kaybolursa) ────────────────────────────

def _rf(client, tok, app="alpha"):
    return client.post(f"/api/companion/{app}/auth/refresh", json={"refresh_token": tok})


def _age_used(minutes_sec):
    from api.db import get_conn
    with get_conn() as conn:
        conn.execute("UPDATE companion_refresh_tokens SET used_at=datetime('now', ?) WHERE used_at IS NOT NULL", (f"-{minutes_sec} seconds",))


def test_pencere_icinde_tekrar_kabul_edilir_sonraki_iptal_yenisi_verilir(client):
    token, _ = _register(client)
    d = _first(client, token)
    r1 = _rf(client, d["refresh_token"]).json()                                      # yanıt kayboldu varsay
    r1b = _rf(client, d["refresh_token"])                                            # istemci eski anahtarla yeniden dener
    assert r1b.status_code == 200 and r1b.json()["refresh_token"] not in (r1["refresh_token"], d["refresh_token"])
    assert _rf(client, r1b.json()["refresh_token"]).status_code == 200                # yeni zincir sürüyor (aile iptal olmadı)
    assert _rf(client, r1["refresh_token"]).status_code == 401                       # replay'de iptal edilen anahtar sonradan gelirse: anomali → aile iptal


def test_pencere_disi_aileyi_iptal_eder(client):
    token, _ = _register(client)
    d = _first(client, token)
    r1 = _rf(client, d["refresh_token"]).json()
    _age_used(120)
    assert _rf(client, d["refresh_token"]).status_code == 401
    assert _rf(client, r1["refresh_token"]).status_code == 401                       # aile iptal


def test_sonraki_anahtar_kullanilmissa_aile_iptal(client):
    token, _ = _register(client)
    d = _first(client, token)
    r1 = _rf(client, d["refresh_token"]).json()
    r2 = _rf(client, r1["refresh_token"]).json()                                     # zincirde ilerledi
    assert _rf(client, d["refresh_token"]).status_code == 401                        # pencere içinde olsa da sonraki kullanılmış
    assert _rf(client, r2["refresh_token"]).status_code == 401                       # aile iptal


def test_tekrar_penceresi_aile_suresini_uzatmaz_ve_eszamanli_iki_istek(client):
    import threading
    from api.db import get_conn
    token, _ = _register(client)
    d = _first(client, token)
    with get_conn() as conn:
        conn.execute("UPDATE companion_refresh_tokens SET family_expires_at=datetime('now','+3 days')")
    _rf(client, d["refresh_token"])
    r = _rf(client, d["refresh_token"]).json()
    assert r["refresh_expires_in"] <= 3 * 86400 + 5
    with get_conn() as conn:
        assert conn.execute("SELECT COUNT(DISTINCT family_expires_at) FROM companion_refresh_tokens").fetchone()[0] == 1
    # eşzamanlı iki istek: ikisi de hata vermeden biter; sonuç tutarlı (200/401), ardından en çok bir kullanılabilir anahtar
    d2 = _first(client, token)
    out = []
    th = [threading.Thread(target=lambda: out.append(_rf(client, d2["refresh_token"]))) for _ in range(2)]
    [x.start() for x in th]; [x.join() for x in th]
    assert all(o.status_code in (200, 401) for o in out) and any(o.status_code == 200 for o in out)
    live = [o.json()["refresh_token"] for o in out if o.status_code == 200]
    assert sum(_rf(client, k).status_code == 200 for k in live) <= 1 or len(live) == 1


def test_pencere_icinde_bile_sifre_degisince_reddedilir(client):
    from api.db import get_conn
    token, _ = _register(client)
    d = _first(client, token)
    _rf(client, d["refresh_token"])
    with get_conn() as conn:
        conn.execute("UPDATE users SET token_version=token_version+1")
    assert _rf(client, d["refresh_token"]).status_code == 401


# ── 18 yaş onayı, giriş kartı ve silinen hesaplar ──
def test_companion_sign_in_needs_the_adult_confirmation_once(client):
    t, _ = _register(client)
    _, ch = _pkce()
    for v in (None, False):
        r = _code(client, t, "alpha", ch, adult=v)
        assert r.status_code == 403 and r.json()["code"] == "companion.adult_required"
    me = client.get("/api/companion/alpha/me", headers=_h(t)).json()
    assert me["adult"] is False and set(me) == {"name", "adult"}
    assert client.post("/api/companion/alpha/ticket", headers=_h(t)).status_code == 403
    assert _code(client, t, "alpha", ch, adult=True).status_code == 200
    assert _code(client, t, "alpha", ch, adult=None).status_code == 200          # bir kez sorulur
    assert client.get("/api/companion/alpha/me", headers=_h(t)).json()["adult"] is True
    assert _code(client, t, "beta", ch, adult=None).status_code == 403            # uygulama başına
    assert _code(client, t).status_code == 200                                    # rankit etkilenmez


def test_ticket_is_single_use_bound_to_the_app_and_hides_the_account(client):
    t, uid = _register(client)
    _login(client, t, "alpha")
    _login(client, t, "beta")
    tk = client.post("/api/companion/alpha/ticket", headers=_h(t)).json()["ticket"]
    chk = lambda app, k: client.post(f"/api/companion/{app}/ticket/check", json={"ticket": k})
    assert chk("beta", tk).status_code == 401
    a = chk("alpha", tk)
    assert a.status_code == 200 and set(a.json()) == {"id", "name"} and a.json()["id"] != str(uid)
    assert chk("alpha", tk).status_code == 401 and chk("alpha", "x" * 40).status_code == 401
    again = client.post("/api/companion/alpha/ticket", headers=_h(t)).json()["ticket"]
    assert chk("alpha", again).json()["id"] == a.json()["id"]                     # aynı kişi, aynı kimlik
    other = client.post("/api/companion/beta/ticket", headers=_h(t)).json()["ticket"]
    assert chk("beta", other).json()["id"] != a.json()["id"]                      # uygulamalar arası bağ kurulamaz
    assert client.get("/api/companion/alpha/me").status_code == 401
    assert client.post("/api/companion/rankit/ticket", headers=_h(t)).status_code == 404


def test_expired_ticket_and_deleted_account(client):
    from api.db import get_conn
    t, uid = _register(client)
    _login(client, t)
    pid = client.post("/api/companion/alpha/ticket/check", json={"ticket": client.post("/api/companion/alpha/ticket", headers=_h(t)).json()["ticket"]}).json()["id"]
    old = client.post("/api/companion/alpha/ticket", headers=_h(t)).json()["ticket"]
    with get_conn() as conn:
        conn.execute("UPDATE companion_passes SET expires_at=datetime('now','-1 minute') WHERE user_id=?", (uid,))
    assert client.post("/api/companion/alpha/ticket/check", json={"ticket": old}).status_code == 401
    gone = lambda ids: client.post("/api/companion/alpha/people/gone", json={"ids": ids})
    assert gone([pid, "0" * 32]).json() == {"gone": ["0" * 32]}
    with get_conn() as conn:
        conn.execute("DELETE FROM users WHERE id=?", (uid,))
    assert gone([pid]).json() == {"gone": [pid]}
    assert gone(["nope"]).status_code == 400 and gone([]).json() == {"gone": []}
