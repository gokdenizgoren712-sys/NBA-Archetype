"""Google hesabı bağlama: farklı e-postalı Google, google_sub ile giriş, çakışma, ban/blocked, unlink, eşzamanlılık, geçiş."""
import threading
import uuid

import pytest

from tests.test_ui_v3_backend import M, client, mails, _db, _register, _h  # noqa: F401  (fixture'lar)


def _g(M, monkeypatch, email, sub="s-1"):
    class R:
        status_code = 200
        def json(self):
            d = {"aud": "cid-test", "iss": "https://accounts.google.com", "email_verified": "true", "email": email, "given_name": "Gee"}
            if sub:
                d["sub"] = sub
            return d
    monkeypatch.setattr(M, "GOOGLE_CLIENT_ID", "cid-test")
    monkeypatch.setattr(M.httpx, "get", lambda *a, **k: R())


def _uniq():
    return uuid.uuid4().hex[:8]


def _verified(u):
    with _db() as conn:
        conn.execute("UPDATE users SET email_verified=1 WHERE id=?", (u["id"],))


def _link(client, u, password=None):
    body = {"credential": "t"}
    if password is not None:
        body["password"] = password
    return client.post("/api/account/google/link", json=body, headers=_h(u))


def _row(uid):
    with _db() as conn:
        return dict(conn.execute("SELECT email,email_verified,google_sub,google_email,google_linked,google_blocked FROM users WHERE id=?", (uid,)).fetchone())


def test_farkli_epostali_google_bagla_sifre_ister_eposta_degismez_bildirim_gider(client, M, monkeypatch, mails):
    u = _register(client)
    g, sub = f"other-{_uniq()}@example.test", f"sub-{_uniq()}"
    _g(M, monkeypatch, g, sub)
    r = _link(client, u)
    assert r.status_code == 400 and r.json()["code"] == "account.password_required"
    r = _link(client, u, "yanlis-sifre-9")
    assert r.status_code == 400 and r.json()["code"] == "account.current_password_incorrect"
    assert _row(u["id"])["google_linked"] == 0 and not mails
    r = _link(client, u, u["password"])
    assert r.status_code == 200 and r.json()["google_linked"] is True and r.json()["google_email"] == g and r.json()["email"] == u["email"]
    row = _row(u["id"])
    assert row["email"] == u["email"] and row["email_verified"] == 0 and row["google_sub"] == sub
    assert [m["to"] for m in mails] == [u["email"]]                              # bildirim hesabın e-postasına


def test_iki_yon_giris_sub_ile_ve_eposta_ile(client, M, monkeypatch):
    u = _register(client)
    g, sub = f"other-{_uniq()}@example.test", f"sub-{_uniq()}"
    _g(M, monkeypatch, g, sub)
    assert _link(client, u, u["password"]).status_code == 200
    d = client.post("/api/auth/google", json={"credential": "t"})                # sub ile: hesabın e-postasından farklı Google
    assert d.status_code == 200 and d.json()["user"]["id"] == u["id"]
    assert _row(u["id"])["email_verified"] == 0                                  # sub yolu doğrulamayı değiştirmez, şifre silinmez
    assert client.post("/api/auth/login", json={"email": u["email"], "password": u["password"]}).status_code == 200
    # e-posta yolu: sub'sız eski hesap, ilk girişte sub yazılır
    v = _register(client); _verified(v)
    _g(M, monkeypatch, v["email"], f"sub-{_uniq()}")
    assert client.post("/api/auth/google", json={"credential": "t"}).json()["user"]["id"] == v["id"]
    assert _row(v["id"])["google_sub"] and _row(v["id"])["google_linked"] == 1
    assert client.get("/api/auth/me", headers=_h(v)).json()["google_email"] == v["email"]


def test_ayni_eposta_farkli_sub_girise_izin_vermez(client, M, monkeypatch):
    v = _register(client); _verified(v)
    _g(M, monkeypatch, v["email"], "sub-A")
    assert client.post("/api/auth/google", json={"credential": "t"}).status_code == 200
    _g(M, monkeypatch, v["email"], "sub-B")
    r = client.post("/api/auth/google", json={"credential": "t"})
    assert r.status_code == 403 and r.json()["code"] == "auth.google_account_mismatch"


def test_baska_hesaba_ait_google_reddedilir_birlesme_yok(client, M, monkeypatch):
    a, b = _register(client), _register(client)
    g, sub = f"shared-{_uniq()}@example.test", f"sub-{_uniq()}"
    _g(M, monkeypatch, g, sub)
    assert _link(client, a, a["password"]).status_code == 200
    r = _link(client, b, b["password"])                                          # aynı sub
    assert r.status_code == 409 and r.json()["code"] == "auth.google_in_use"
    _g(M, monkeypatch, g, f"sub-{_uniq()}")                                      # aynı adres, başka sub: yine reddedilir (bağlı adres)
    assert _link(client, b, b["password"]).json()["code"] == "auth.google_in_use"
    _g(M, monkeypatch, a["email"], None)                                         # başka hesabın e-postası
    assert _link(client, b, b["password"]).json()["code"] == "auth.google_in_use"
    assert _row(b["id"])["google_linked"] == 0


def test_ban_ve_blocked_her_iki_yolda(client, M, monkeypatch):
    u = _register(client)
    g, sub = f"other-{_uniq()}@example.test", f"sub-{_uniq()}"
    _g(M, monkeypatch, g, sub)
    _link(client, u, u["password"])
    with _db() as conn:
        conn.execute("UPDATE users SET is_banned=1 WHERE id=?", (u["id"],))
    assert client.post("/api/auth/google", json={"credential": "t"}).status_code == 403          # sub yolu
    with _db() as conn:
        conn.execute("UPDATE users SET is_banned=0, google_blocked=1 WHERE id=?", (u["id"],))
    assert client.post("/api/auth/google", json={"credential": "t"}).json()["code"] == "auth.google_disabled"
    v = _register(client); _verified(v)                                           # e-posta yolu
    with _db() as conn:
        conn.execute("UPDATE users SET google_blocked=1 WHERE id=?", (v["id"],))
    _g(M, monkeypatch, v["email"], f"sub-{_uniq()}")
    assert client.post("/api/auth/google", json={"credential": "t"}).json()["code"] == "auth.google_disabled"


def test_unlink_sub_temizler_blocked_yalniz_eposta_eslesmesini_engeller_yeniden_baglama(client, M, monkeypatch):
    u = _register(client)
    g, sub = f"other-{_uniq()}@example.test", f"sub-{_uniq()}"
    _g(M, monkeypatch, g, sub)
    _link(client, u, u["password"])
    off = client.post("/api/account/google/unlink", headers=_h(u))
    assert off.status_code == 200 and off.json()["google_linked"] is False and off.json()["google_email"] is None
    row = _row(u["id"])
    assert row["google_sub"] is None and row["google_email"] is None and row["google_blocked"] == 1
    r = client.post("/api/auth/google", json={"credential": "t"})                 # sub artık yok, e-posta eşleşmez → yeni hesap açılır (bu hesap değil)
    assert r.status_code == 200 and r.json()["user"]["id"] != u["id"]
    # başka biri o Google ile açılmış hesap sahibi oldu: yeniden bağlama reddedilir
    assert _link(client, u, u["password"]).json()["code"] == "auth.google_in_use"
    # temiz bir Google ile yeniden bağlama çalışır ve blocked kalkar
    _g(M, monkeypatch, f"new-{_uniq()}@example.test", f"sub-{_uniq()}")
    assert _link(client, u, u["password"]).status_code == 200 and _row(u["id"])["google_blocked"] == 0


def test_sifresiz_hesap_farkli_eposta_baglayamaz_ve_ayni_eposta_dogrular(client, M, monkeypatch):
    u = _register(client)
    with _db() as conn:
        conn.execute("UPDATE users SET hashed_password='', google_linked=0 WHERE id=?", (u["id"],))
    _g(M, monkeypatch, f"x-{_uniq()}@example.test", "sub-x")
    assert _link(client, u).json()["code"] == "auth.google_email_mismatch"
    _g(M, monkeypatch, u["email"], "sub-same")
    r = _link(client, u)
    assert r.status_code == 200 and _row(u["id"])["email_verified"] == 1 and _row(u["id"])["google_sub"] == "sub-same"


def test_bagli_baska_google_varken_ikincisi_once_cozulmeli(client, M, monkeypatch):
    u = _register(client)
    _g(M, monkeypatch, f"a-{_uniq()}@example.test", "sub-1"); _link(client, u, u["password"])
    _g(M, monkeypatch, f"b-{_uniq()}@example.test", "sub-2")
    r = _link(client, u, u["password"])
    assert r.status_code == 409 and r.json()["code"] == "auth.google_already_linked"


def test_eszamanli_iki_baglama_tek_kazanan(client, M, monkeypatch):
    a, b = _register(client), _register(client)
    _g(M, monkeypatch, f"race-{_uniq()}@example.test", "sub-race")
    res = []
    th = [threading.Thread(target=lambda u=u: res.append(_link(client, u, u["password"]).status_code)) for u in (a, b)]
    [t.start() for t in th]; [t.join() for t in th]
    assert sorted(res) == [200, 409]
    with _db() as conn:
        assert conn.execute("SELECT COUNT(*) FROM users WHERE google_sub='sub-race'").fetchone()[0] == 1


def test_gecis_iki_kez_calisir_hesap_silme_ve_veri_disa_aktarma(client, M, monkeypatch):
    from api import db
    u = _register(client)
    _g(M, monkeypatch, f"o-{_uniq()}@example.test", f"sub-{_uniq()}")
    _link(client, u, u["password"])
    db.init_db(); db.init_db()
    row = _row(u["id"])
    assert row["google_sub"] and row["google_linked"] == 1                       # veri korunur
    with _db() as conn:
        assert conn.execute("SELECT COUNT(*) FROM pragma_index_list('users') WHERE name='idx_users_google_sub'").fetchone()[0] == 1
        ids = [r[0] for r in conn.execute("SELECT id FROM users")]
    exp = M._build_export(u["id"])["profile"]
    assert exp["google_email"] == row["google_email"] and exp["google_linked"] == 1 and "google_sub" not in exp
    with _db() as conn:
        M._delete_account(conn, u["id"])
    with _db() as conn:
        assert conn.execute("SELECT COUNT(*) FROM users WHERE id=?", (u["id"],)).fetchone()[0] == 0
    _g(M, monkeypatch, row["google_email"], row["google_sub"])                   # sub boşa çıktı: bir daha bağlanabilir
    v = _register(client)
    assert _link(client, v, v["password"]).status_code == 200


def test_sifreli_hesapta_sifre_denemesi_hiz_siniri(client, M, monkeypatch):
    u = _register(client)
    _g(M, monkeypatch, f"o-{_uniq()}@example.test", f"sub-{_uniq()}")
    codes = [_link(client, u, f"yanlis-{i}-xx").status_code for i in range(M.LOGIN_FAIL_LIMIT + 1)]
    assert codes[-1] == 429
