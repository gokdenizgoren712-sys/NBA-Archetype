# -*- coding: utf-8 -*-
"""Eşlik uygulamalarında Google Play aboneliği (api/billing.py): sahte Google ile doğrulama, onay, hesaba bağlama, imzalı hak, bildirim, zamanlanmış iş."""
import base64
import json
import os
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa

os.environ.setdefault("DB_PATH", str(Path(tempfile.mkdtemp()) / "billing.db"))


def _pem(k):
    return k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()


SIGN = ec.generate_private_key(ec.SECP256R1())
SERVICE = rsa.generate_private_key(public_exponent=65537, key_size=2048)
GOOGLE = rsa.generate_private_key(public_exponent=65537, key_size=2048)
ENV = {"COMPANION_APPS": "alpha=alphaapp,beta=betaapp", "BILLING_ON": "1", "BILLING_PACKAGES": "alpha=test.alpha,beta=test.beta", "BILLING_PRODUCTS": "prod_p=premium,prod_c=coach",
       "BILLING_BUYER_SECRET": "x" * 40, "BILLING_SIGN_KEY": _pem(SIGN).replace("\n", "\\n"), "BILLING_SIGN_KID": "k1",
       "GOOGLE_PLAY_SERVICE_ACCOUNT": json.dumps({"client_email": "svc@test.example", "private_key": _pem(SERVICE)}), "RTDN_AUDIENCE": "https://test.example/rtdn", "RTDN_SENDER": "push@test.example"}


class Resp:
    def __init__(self, code, body=None):
        self.status_code, self._b = code, body or {}

    def json(self):
        return self._b


class Play:
    """Sahte Google: abonelikler (paket, token) başına; acks = onaylanan token'lar."""

    def __init__(self):
        self.subs, self.acks, self.voided, self.gets, self.down, self.ack_fail, self.auth = {}, [], [], 0, False, False, 0

    def put(self, tok, state="ACTIVE", days=30, pkg="test.alpha", product="prod_p", renew=True, acked=False, **extra):
        end = datetime.fromtimestamp(time.time() + days * 86400, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.123456Z")
        self.subs[(pkg, tok)] = {"subscriptionState": "SUBSCRIPTION_STATE_" + state, "acknowledgementState": "ACKNOWLEDGEMENT_STATE_" + ("ACKNOWLEDGED" if acked else "PENDING"),
                                 "lineItems": [{"productId": product, "expiryTime": end, "autoRenewingPlan": {"autoRenewEnabled": renew}, "offerDetails": {"basePlanId": "yearly", "offerId": "o1"}}], **extra}
        return tok

    def __call__(self, method, url, **kw):
        from api import billing as B
        if self.down:
            raise B.StoreDown("test")
        if url == B.TOKEN_URL:
            self.auth += 1
            c = jwt.decode(kw["data"]["assertion"], SERVICE.public_key(), algorithms=["RS256"], audience=B.TOKEN_URL)
            assert c["scope"] == B.SCOPE
            return Resp(200, {"access_token": "at", "expires_in": 3600})
        if url == B.CERTS_URL:
            return Resp(200, {"keys": [{**json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(GOOGLE.public_key())), "kid": "g1", "alg": "RS256", "use": "sig"}]})
        assert kw["headers"]["Authorization"] == "Bearer at"
        path = url[len(B.API) + 1:]
        pkg = path.split("/")[0]
        if path.endswith(":acknowledge"):
            if self.ack_fail:
                return Resp(500)
            tok = path.rsplit("/", 1)[1].split(":")[0]
            self.acks.append(tok)
            self.subs[(pkg, tok)]["acknowledgementState"] = "ACKNOWLEDGEMENT_STATE_ACKNOWLEDGED"
            return Resp(200)
        if path.endswith("voidedpurchases"):
            assert kw["params"]["type"] == 1
            return Resp(200, {"voidedPurchases": [{"purchaseToken": t} for p, t in self.voided if p == pkg]})
        self.gets += 1
        s = self.subs.get((pkg, path.rsplit("/", 1)[1]))
        return Resp(200, s) if s else Resp(404)


@pytest.fixture()
def play(monkeypatch):
    from api import billing as B
    for k, v in ENV.items():
        monkeypatch.setenv(k, v)
    g = Play()
    monkeypatch.setattr(B, "_http", g)
    B._google.update(token="", exp=0.0)
    B._certs.update(keys={}, at=0.0)
    B._hits.clear()
    return g


@pytest.fixture()
def client(play):
    import api.main as M
    M._RL.clear(); M._AUTH_HITS.clear()
    from fastapi.testclient import TestClient
    with TestClient(M.app) as c:
        yield c
    M._RL.clear()


def _user(c):
    tag = uuid.uuid4().hex[:10]
    r = c.post("/api/auth/register", json={"email": f"bl-{tag}@example.test", "username": f"bl{tag}", "password": "correct-horse-1"})
    assert r.status_code == 200, r.text
    return r.json()["token"], r.json()["user"]["id"]


def _tok():
    return "tok." + uuid.uuid4().hex


def _inst():
    return base64.urlsafe_b64encode(os.urandom(32)).rstrip(b"=").decode()


def _ask(c, tokens=(), install=None, app="alpha", token=None, bind=False, code=200):
    from api import billing as B
    B._hits.clear()
    r = c.post(f"/api/companion/{app}/billing/right", json={"install": install or _inst(), "tokens": list(tokens), "bind": bind}, headers={"Authorization": f"Bearer {token}"} if token else {})
    assert r.status_code == code, r.text
    d = r.json()
    if code == 200:
        d["r"] = jwt.decode(d["right"], SIGN.public_key(), algorithms=["ES256"], options={"verify_exp": False, "verify_iat": False})
        d["codes"] = [x["code"] for x in d["refused"]]
    return d


def test_hak_imzali_doner_ve_hemen_onaylanir(client, play):
    t, i = play.put(_tok()), _inst()
    d = _ask(client, [t], i)
    r = d["r"]
    assert (r["plan"], r["state"], r["app"], r["sub"], r["renews"], r["bound"], r["test"], r["v"]) == ("premium", "active", "alpha", i, True, False, False, 1)
    assert r["exp"] - r["iat"] == 30 * 86400 and d["buyer"] is None and d["refused"] == []
    assert play.acks == [t] and jwt.get_unverified_header(d["right"]) == {"alg": "ES256", "kid": "k1", "typ": "JWT"}
    _ask(client, [t], i)
    assert play.acks == [t] and play.auth == 1                         # ikinci kez onay yok, erişim anahtarı saklanır


def test_acik_anahtar_imzayi_dogrular_ve_satis_kapaliyken_de_verilir(client, play, monkeypatch):
    t = play.put(_tok())
    right = _ask(client, [t])["right"]
    monkeypatch.setenv("BILLING_ON", "0")
    k = client.get("/api/companion/billing/keys").json()["keys"]["k1"]
    pub = serialization.load_der_public_key(base64.urlsafe_b64decode(k + "=" * (-len(k) % 4)))
    assert jwt.decode(right, pub, algorithms=["ES256"])["plan"] == "premium"
    assert _ask(client, [t], code=503)["code"] == "billing.off"


@pytest.mark.parametrize("name", ["BILLING_SIGN_KEY", "BILLING_PRODUCTS", "GOOGLE_PLAY_SERVICE_ACCOUNT", "BILLING_BUYER_SECRET"])
def test_eksik_ya_da_bozuk_degiskenle_kapali_kalir_ve_deger_sizmaz(client, play, monkeypatch, name):
    monkeypatch.setenv(name, "bozuk-deger")
    assert _ask(client, [], code=503)["code"] == "billing.off"
    h = client.get("/api/rankit/sync-health").json()["billing"]
    assert h["on"] is False and name in h["missing"] and "bozuk-deger" not in json.dumps(h)


@pytest.mark.parametrize("g,days,plan,state,ack", [("ACTIVE", 5, "premium", "active", 1), ("IN_GRACE_PERIOD", 1, "premium", "grace", 1), ("CANCELED", 5, "premium", "canceled", 1), ("CANCELED", -1, "free", "expired", 0),
                                                   ("ON_HOLD", -1, "free", "hold", 0), ("PAUSED", -1, "free", "paused", 0), ("PENDING", 5, "free", "pending", 0), ("PENDING_PURCHASE_CANCELED", 5, "free", "none", 0),
                                                   ("EXPIRED", -1, "free", "expired", 0), ("SOMETHING_NEW", 5, "free", "none", 0)])
def test_durumdan_hakka(client, play, g, days, plan, state, ack):
    t = play.put(_tok(), g, days, renew=g != "CANCELED")
    r = _ask(client, [t])["r"]
    assert (r["plan"], r["state"]) == (plan, state) and len(play.acks) == ack
    if g == "CANCELED" and days > 0:
        assert r["exp"] == r["until"] and r["renews"] is False            # yenilenmiyorsa internetsiz geçerlilik bitişi aşmaz


def test_taninmayan_token_urun_ve_oteki_uygulama(client, play):
    other, beta = play.put(_tok(), product="baska"), play.put(_tok(), pkg="test.beta")
    d = _ask(client, [_tok(), other, beta, "bo/zuk?x"])
    assert d["codes"] == ["billing.not_valid"] * 4 and d["r"]["plan"] == "free" and d["r"]["state"] == "none" and not play.acks
    assert _ask(client, [beta], app="beta")["r"]["plan"] == "premium"


def test_google_cevap_vermezse_hak_yok_denmez(client, play):
    t = play.put(_tok())
    _ask(client, [t])
    play.down = True
    assert _ask(client, [t], code=503)["code"] == "billing.store_down"


def test_govde_uygulama_ve_oturum_denetimi(client, play):
    assert client.post("/api/companion/alpha/billing/right", json={"install": "kisa", "tokens": []}).status_code == 422
    assert client.post("/api/companion/alpha/billing/right", json={"install": _inst(), "tokens": ["a"] * 6}).status_code == 422
    assert _ask(client, [], app="yok", code=404)["code"] == "auth.unknown_app"
    _ask(client, [], token="bozuk", code=401)
    from api import billing as B
    B._hits.clear()
    i = _inst()
    codes = [client.post("/api/companion/alpha/billing/right", json={"install": i, "tokens": []}).status_code for _ in range(21)]
    assert codes[-1] == 429 and codes[:20] == [200] * 20


def test_hesaba_baglama_kurallari(client, play):
    (ta, ua), (tb, _) = _user(client), _user(client)
    buyer = _ask(client, [], token=ta)["buyer"]
    assert buyer.startswith("a.") and len(buyer) <= 64 and str(ua) != buyer[2:]
    own = play.put(_tok(), externalAccountIdentifiers={"obfuscatedExternalAccountId": buyer})
    assert _ask(client, [own], token=ta)["r"]["bound"] is True              # girişliyken alınan kendiliğinden bağlanır
    assert _ask(client, [], token=ta)["r"]["plan"] == "premium"             # başka cihaz: token yok, hesap yeter
    guest = play.put(_tok(), externalAccountIdentifiers={"obfuscatedExternalAccountId": _inst()})
    d = _ask(client, [guest], token=tb)
    assert d["r"]["plan"] == "premium" and d["r"]["bound"] is False and d["refused"] == []      # hesapsız alınan kendiliğinden bağlanmaz
    assert _ask(client, [], token=tb)["r"]["plan"] == "free"
    assert _ask(client, [guest], token=tb, bind=True)["r"]["bound"] is True
    d = _ask(client, [guest, own], token=ta, bind=True)
    assert d["codes"] == ["billing.other_account"]                          # başkasının satın alması üstüne alınamaz
    assert _ask(client, [own], token=tb, bind=True)["codes"] == ["billing.other_account"]


def test_baskasinin_kimligiyle_alinan_bagsiz_satir_da_baglanamaz(client, play):
    (ta, _), (tb, _) = _user(client), _user(client)
    buyer = _ask(client, [], token=ta)["buyer"]
    t = play.put(_tok(), externalAccountIdentifiers={"obfuscatedExternalAccountId": buyer})
    d = _ask(client, [t], token=tb, bind=True)                              # bu token'ı ilk yollayan B
    assert d["codes"] == ["billing.other_account"] and d["r"]["bound"] is False
    assert _ask(client, [t], token=ta)["r"]["bound"] is True


def test_her_uygulamanin_premiumu_ayri(client, play):
    ta, _ = _user(client)
    _ask(client, [play.put(_tok())], token=ta, bind=True)
    assert _ask(client, [], token=ta)["r"]["plan"] == "premium"
    assert _ask(client, [], token=ta, app="beta")["r"]["plan"] == "free"


def test_yeni_token_eskisinin_yerine_gecer_ve_bagi_tasir(client, play):
    ta, _ = _user(client)
    old = play.put(_tok())
    _ask(client, [old], token=ta, bind=True)
    new = play.put(_tok(), product="prod_c", linkedPurchaseToken=old)
    assert _ask(client, [new])["r"]["plan"] == "coach"
    r = _ask(client, [], token=ta)["r"]
    assert r["plan"] == "coach" and r["bound"] is True
    assert _ask(client, [old])["r"]["plan"] == "free"                       # yerine geçilen token artık hak vermez
    again = play.put(_tok(), outOfAppPurchaseContext={"expiredPurchaseToken": new})
    assert _ask(client, [again])["r"]["bound"] is True


def test_cok_kurulum(client, play):
    t, first = play.put(_tok()), _inst()
    _ask(client, [t], first)
    for _ in range(9):
        assert _ask(client, [t])["codes"] == []
    d = _ask(client, [t])
    assert d["codes"] == ["billing.too_many"] and d["r"]["plan"] == "free"
    assert _ask(client, [t], first)["r"]["plan"] == "premium"


def test_suresi_gecmis_gorunen_bagli_satir_yeniden_sorulur(client, play):
    from api.db import get_conn
    ta, _ = _user(client)
    t = play.put(_tok())
    _ask(client, [t], token=ta, bind=True)
    with get_conn() as conn:
        conn.execute("UPDATE billing_purchases SET until=? WHERE token=?", (int(time.time()) - 60, t))
    assert _ask(client, [], token=ta)["r"]["until"] > time.time()
    with get_conn() as conn:
        conn.execute("UPDATE billing_purchases SET until=? WHERE token=?", (int(time.time()) - 60, t))
    play.put(t, "EXPIRED", -1)
    assert _ask(client, [], token=ta)["r"]["plan"] == "free"


def test_hesap_silinince_bag_kalkar_satin_alma_calisir(client, play):
    from api.db import get_conn
    import api.main as M
    ta, ua = _user(client)
    t = play.put(_tok())
    _ask(client, [t], token=ta, bind=True)
    assert M._build_export(ua)["subscriptions"][0]["plan"] == "premium" and t not in json.dumps(M._build_export(ua), default=str)
    with get_conn() as conn:
        M._delete_account(conn, ua)
        conn.execute("DELETE FROM users WHERE id=?", (ua,))
    r = _ask(client, [t])["r"]
    assert r["plan"] == "premium" and r["bound"] is False


def _push(c, note, mid=None, key=GOOGLE, code=200, **claims):
    now = int(time.time())
    body = {"iss": "https://accounts.google.com", "aud": ENV["RTDN_AUDIENCE"], "email": ENV["RTDN_SENDER"], "email_verified": True, "iat": now, "exp": now + 600, **claims}
    j = jwt.encode(body, key, algorithm="RS256", headers={"kid": "g1"})
    r = c.post("/api/billing/google/rtdn", headers={"Authorization": "Bearer " + j}, json={"message": {"messageId": mid or uuid.uuid4().hex, "data": base64.b64encode(json.dumps(note).encode()).decode()}})
    assert r.status_code == code, r.text
    return r.json()


def _note(t, kind="subscriptionNotification", pkg="test.alpha"):
    return {"version": "1.0", "packageName": pkg, kind: {"purchaseToken": t, "notificationType": 4}}


def test_bildirim_kimligi_dogrulanir(client, play):
    n = _note(play.put(_tok()))
    assert client.post("/api/billing/google/rtdn", json={}).status_code == 401
    for bad in ({"aud": "https://baska.example"}, {"email": "x@test.example"}, {"email_verified": False}, {"iss": "https://kotu.example"}, {"exp": int(time.time()) - 5}):
        _push(client, n, code=401, **bad)
    _push(client, n, key=SERVICE, code=401)
    hs = jwt.encode({"iss": "https://accounts.google.com", "aud": ENV["RTDN_AUDIENCE"], "exp": int(time.time()) + 60}, "x" * 40, algorithm="HS256", headers={"kid": "g1"})
    assert client.post("/api/billing/google/rtdn", json={}, headers={"Authorization": "Bearer " + hs}).status_code == 401
    assert not play.acks


def test_bildirim_onaylar_yinelenmez_ve_dusunce_yeniden_denenir(client, play):
    t = play.put(_tok())
    from api import billing as B
    _push(client, {"packageName": "test.alpha", "testNotification": {"version": "1.0"}})      # anahtarlar okunsun
    play.down = True
    _push(client, _note(t), "m-" + t, code=503)
    play.down = False
    assert _push(client, _note(t), "m-" + t) == {"ok": True} and play.acks == [t]
    n = play.gets
    assert _push(client, _note(t), "m-" + t)["skipped"] == "seen" and play.gets == n
    assert _push(client, _note(t, pkg="yabanci"))["skipped"] and _push(client, _note("bilinmeyen")) == {"ok": True}
    assert B.health()["last_rtdn_at"]


def test_iade_hakki_keser(client, play):
    t = play.put(_tok())
    _ask(client, [t])
    play.put(t, "EXPIRED", -1)
    _push(client, _note(t, "voidedPurchaseNotification"))
    r = _ask(client, [t])["r"]
    assert (r["plan"], r["state"]) == ("free", "revoked")


def test_zamanlanmis_is_onayi_ve_kacan_bildirimi_yakalar(client, play):
    from api import billing as B
    from api.db import get_conn
    with get_conn() as conn:
        conn.execute("DELETE FROM billing_purchases")
    t, u, v = play.put(_tok()), play.put(_tok(), days=.5), play.put(_tok())
    play.ack_fail = True
    assert _ask(client, [t])["r"]["plan"] == "premium" and not play.acks       # onay düşse de hak verilir
    play.ack_fail = False
    B.hourly()
    assert play.acks == [t]
    _ask(client, [u]); _ask(client, [v])
    play.put(u, "ON_HOLD", -1, acked=True); play.put(v, "EXPIRED", -1, acked=True)
    play.voided = [("test.alpha", v)]
    B.daily()
    with get_conn() as conn:
        st = {r["token"]: (r["state"], r["voided"]) for r in conn.execute("SELECT token,state,voided FROM billing_purchases")}
    assert st[u] == ("hold", 0) and st[v] == ("expired", 1) and st[t] == ("active", 0)


def test_ayni_anda_iki_hesap_yalniz_biri_baglar(client, play):
    from concurrent.futures import ThreadPoolExecutor
    from api import billing as B
    (_, a), (_, b) = _user(client), _user(client)
    t = play.put(_tok(), acked=True)
    with ThreadPoolExecutor(2) as ex:
        out = list(ex.map(lambda u: B.settle("alpha", t, u, True), (a, b)))
    assert sorted(out) == [False, True]
