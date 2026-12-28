# -*- coding: utf-8 -*-
"""API hata kodları bekçisi (i18n Faz 6): api/error_codes.json ile kaynak koddaki api_error çağrıları birebir tutmalı."""
import ast
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "api"
CODES = json.loads((API / "error_codes.json").read_text(encoding="utf-8"))
PATTERN = re.compile(r"^[a-z]+\.[a-z0-9_]+$")


def _calls():
    """(dosya, satır, kod, kwarg adları) — api/*.py içindeki tüm api_error(...) çağrıları."""
    out = []
    for f in sorted(API.glob("*.py")):
        if f.name == "errors.py":
            continue
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "api_error":
                code = n.args[1] if len(n.args) > 1 else None
                lit = code.value if isinstance(code, ast.Constant) else None
                kws = {k.arg for k in n.keywords if k.arg not in ("headers", None)}
                out.append((f.name, n.lineno, lit, kws, code))
    return out


def test_kod_bicimi_ve_liste_bos_degil():
    assert len(CODES) > 100
    for code, v in CODES.items():
        assert PATTERN.match(code), code
        assert v["detail"] and isinstance(v["params"], list) and v["status"], code


def test_her_api_error_cagrisi_listedeki_bir_kodu_kullanir():
    for fname, line, lit, kws, node in _calls():
        if lit is None:                                  # dinamik kod (wrong_code değişkeni) → elle kontrol edilir
            assert isinstance(node, ast.Name), (fname, line)
            continue
        assert lit in CODES, f"{fname}:{line} kod listede yok: {lit}"


def test_listedeki_her_kod_en_az_bir_yerde_kullanilir():
    used = {lit for _, _, lit, _, _ in _calls() if lit}
    # Motor hata kodları (Big Games) src/arcade/*.py içinde `ec` olarak yazılır; oda kodları `room.<kod>` biçiminde.
    text = "\n".join(p.read_text(encoding="utf-8") for p in [*API.glob("*.py"), *(ROOT / "src" / "arcade").glob("*.py")])
    for code in CODES:
        assert code in used or f'"{code}"' in text, f"kullanılmayan kod: {code}"


def test_params_listesi_cagridaki_kwarglarla_ayni():
    for fname, line, lit, kws, _ in _calls():
        if lit and lit in CODES:
            assert set(CODES[lit]["params"]) == kws, f"{fname}:{line} {lit}: {sorted(kws)} != {CODES[lit]['params']}"


def test_ayni_metin_ayni_kod(tmp_path):
    seen = {}
    for code, v in CODES.items():
        assert v["detail"] not in seen or v["detail"].startswith("("), f"aynı metin iki kodda: {code}, {seen.get(v['detail'])}"
        seen[v["detail"]] = code


def test_kapsam_disi_dosyalarda_api_error_yok():
    for name in ("rankit.py",):
        assert "api_error" not in (API / name).read_text(encoding="utf-8"), name


# ── Davranış ────────────────────────────────────────────────────────────────

def _client():
    from fastapi.testclient import TestClient
    import api.main as m
    return TestClient(m.app, raise_server_exceptions=False)


def test_yanit_govdesi_detail_aynen_code_ve_params_ekler():
    r = _client().get("/api/comparables", params={"name": "X", "league": "mars"})
    assert r.status_code == 400
    body = r.json()
    assert body["detail"] == "Unknown league 'mars'. Use nba|gleague|ncaa|euroleague"
    assert body["code"] == "players.unknown_league" and body["params"] == {"league": "mars"}


def test_dogrulama_hatasi_code_alir_detail_yapisi_ayni():
    r = _client().post("/api/auth/login", json={"email": 123})
    assert r.status_code == 422
    body = r.json()
    assert body["code"] == "validation.invalid_input" and isinstance(body["detail"], list) and body["detail"][0]["loc"]


def test_headers_korunur_ve_paramsiz_hatada_params_yok():
    from api.errors import api_error, install
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    app = FastAPI()
    install(app)

    @app.get("/x")
    def x():
        raise api_error(429, "auth.too_many_sign_ins", "Too many sign-in attempts. Try again in 15 minutes.", headers={"Retry-After": "5"})

    r = TestClient(app).get("/x")
    assert r.status_code == 429 and r.headers["retry-after"] == "5"
    assert r.json() == {"detail": "Too many sign-in attempts. Try again in 15 minutes.", "code": "auth.too_many_sign_ins"}
