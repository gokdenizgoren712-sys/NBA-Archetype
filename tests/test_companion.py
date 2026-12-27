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


def _code(client, token, app=None, challenge=None):
    body = {k: v for k, v in (("app", app), ("challenge", challenge)) if v is not None}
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
    r = client.post("/api/auth/mobile-code", json={"app": "alpha", "challenge": ch, "scheme": "evil", "deep_link": "evil://x"}, headers=_h(token))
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
    assert r2.json()["rev"] == 2
    _put(client, t, "other", 5)
    lst = client.get("/api/companion/alpha/docs", headers=_h(t)).json()
    assert {d["id"] for d in lst["docs"]} == {"notes", "other"} and set(lst["docs"][0]) == {"id", "rev", "updated_at", "size", "deleted", "seq"}
    cur = lst["cursor"]
    _put(client, t, "notes", "v3", base=2)
    inc = client.get(f"/api/companion/alpha/docs?since={cur}", headers=_h(t)).json()
    assert [d["id"] for d in inc["docs"]] == ["notes"] and inc["docs"][0]["rev"] == 3


def test_rev_cakismasi_409_sessiz_ezme_yok(client):
    t, _ = _register(client)
    _put(client, t, "d", 1)
    _put(client, t, "d", 2, base=1)
    r = _put(client, t, "d", "ezme", base=1)
    assert r.status_code == 409 and r.json()["code"] == "companion.rev_conflict" and r.json()["params"]["rev"] == 2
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
    assert r.status_code == 200 and r.json()["deleted"] is True and r.json()["rev"] == 2
    assert client.get("/api/companion/alpha/docs/d", headers=_h(t)).status_code == 404
    lst = client.get("/api/companion/alpha/docs", headers=_h(t)).json()["docs"]
    assert lst[0]["deleted"] is True and lst[0]["size"] == 0
    assert client.delete("/api/companion/alpha/docs/d", headers=_h(t)).status_code == 404
    assert _put(client, t, "d", "geri", base=2).json()["rev"] == 3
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
    assert _put(client, t, "d0", "güncelleme", base=1).status_code == 200              # mevcut belge güncellenebilir
    client.delete("/api/companion/alpha/docs/d1", headers=_h(t))
    assert _put(client, t, "d3", 3).status_code == 200                                  # silinen sayıdan düşer
    monkeypatch.setattr(C, "MAX_DOCS", 500)
    monkeypatch.setattr(C, "MAX_TOTAL_BYTES", 100)
    r = _put(client, t, "d4", "y" * 200)
    assert r.status_code == 413 and r.json()["code"] == "companion.storage_limit"
    assert _put(client, t, "d0", "k", base=2).status_code == 200                        # kendi eski boyutu sayılmaz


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
