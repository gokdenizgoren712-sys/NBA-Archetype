# -*- coding: utf-8 -*-
"""Content Studio gönderi takvimi: yetki, ekle/düzenle/sil, 409 çakışma, CSV içe aktarma ve tekrar.
Bütün veri UYDURMA (depo herkese açık)."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import api.db as DB
from api import social_posts as SP
from api.auth import require_admin
from api.errors import install
from src.content import posts_csv as pc

HEADER = ("#;Tarih;Post;Format;Süre (sn);İzleyici;Takipçi olmayan;Etkileşim;Gönderme;Geçme oranı;"
          "Ort. izlenme (sn);Beğeni;Yorum;Kaydetme;Profil ziyareti;Takip;Görüntülenme;Kaynak dağılımı;Notlar")
CSV = "\ufeff" + "\r\n".join([
    HEADER,
    '1;05.12.2026;Uydurma gönderi bir;Reels;0:32;1.234;%45,3;6,5%;12;40,1;11,2;100;3;7;25;4;12,5 B;"Keşfet %60; Profil %40";=deneme',
    "2;06.12.2026;İkinci uydurma;Tek görsel;;;;;;;;;;;;;;;",
    "3;32.13.2026;Bozuk tarih;Reels;;;;;;;;;;;;;;;",
    ";;;;;;;;;;;;;;;;;;",
])


@pytest.fixture()
def client():
    DB.init_db()
    with DB.get_conn() as conn:
        conn.execute("DELETE FROM social_posts")
        conn.execute("DELETE FROM social_followers")
        conn.execute("INSERT OR IGNORE INTO users (id,email,username,hashed_password,role) "
                     "VALUES (901,'posts@example.com','poster','!','admin')")
    app = FastAPI()
    install(app)
    app.include_router(SP.router)
    app.dependency_overrides[require_admin] = lambda: {"sub": "901", "role": "admin"}
    return TestClient(app)


def _posts(c):
    return c.get("/api/admin/content/posts").json()["posts"]


def test_every_endpoint_requires_admin():
    app = FastAPI()
    app.include_router(SP.router)
    c = TestClient(app)
    base = "/api/admin/content"
    calls = [("get", "/posts"), ("post", "/posts"), ("put", "/posts/1"), ("delete", "/posts/1?version=1"),
             ("post", "/posts/import"), ("put", "/followers"), ("delete", "/followers/2026-12-01")]
    for method, path in calls:
        assert c.request(method.upper(), base + path, json={}).status_code == 401, path
    # giriş yapmış ama admin olmayan kullanıcı
    from api.auth import get_current_user
    app.dependency_overrides[get_current_user] = lambda: {"sub": "1", "role": "user"}
    for method, path in calls:
        assert c.request(method.upper(), base + path, json={}).status_code == 403, path


def test_create_edit_delete_keeps_empty_results_empty(client):
    r = client.post("/api/admin/content/posts", json={"title": "  Taslak  ", "planned_date": "2026-12-07",
                                                       "planned_time": "9:05", "likes": 0})
    assert r.status_code == 201
    p = r.json()
    assert (p["title"], p["status"], p["version"], p["updated_by"]) == ("Taslak", "idea", 1, "poster")
    assert p["planned_time"] == "09:05" and p["likes"] == 0 and p["views"] is None and p["viewers"] is None
    r = client.put(f"/api/admin/content/posts/{p['id']}", json={**p, "status": "posted", "views": 150,
                                                                 "ig_url": "https://www.instagram.com/p/fake/"})
    assert r.status_code == 200 and r.json()["version"] == 2 and r.json()["views"] == 150
    assert client.delete(f"/api/admin/content/posts/{p['id']}?version=2").status_code == 200
    assert _posts(client) == []


def test_stale_version_gets_409_and_does_not_overwrite(client):
    p = client.post("/api/admin/content/posts", json={"title": "Ortak"}).json()
    assert client.put(f"/api/admin/content/posts/{p['id']}", json={**p, "caption": "first"}).status_code == 200
    r = client.put(f"/api/admin/content/posts/{p['id']}", json={**p, "caption": "second"})
    assert r.status_code == 409
    assert r.json()["current"]["caption"] == "first" and r.json()["current"]["version"] == 2
    assert client.delete(f"/api/admin/content/posts/{p['id']}?version=1").status_code == 409
    assert _posts(client)[0]["caption"] == "first"
    client.delete(f"/api/admin/content/posts/{p['id']}?version=2")
    assert client.put(f"/api/admin/content/posts/{p['id']}", json={**p, "version": 2}).status_code == 404
    assert client.delete(f"/api/admin/content/posts/{p['id']}?version=2").status_code == 404


@pytest.mark.parametrize("bad", [
    {"title": ""}, {"title": "x", "ig_url": "http://instagram.com/p/x"}, {"title": "x", "ig_url": "javascript:alert(1)"},
    {"title": "x", "planned_date": "07.12.2026"}, {"title": "x", "planned_time": "25:00"},
    {"title": "x", "status": "done"}, {"title": "x", "views": -1}, {"title": "x", "non_follower_pct": 101},
])
def test_invalid_input_is_rejected(client, bad):
    assert client.post("/api/admin/content/posts", json=bad).status_code == 422
    assert _posts(client) == []


def test_import_previews_first_then_saves_once(client):
    url = "/api/admin/content/posts/import"
    pre = client.post(url, json={"csv": CSV}).json()
    assert pre["dry_run"] and pre["counts"] == {"new": 2, "update": 0, "same": 0, "error": 1}
    assert _posts(client) == []                                                       # önizleme yazmaz
    done = client.post(url, json={"csv": CSV, "dry_run": False}).json()
    assert done["counts"]["new"] == 2 and len(_posts(client)) == 2
    again = client.post(url, json={"csv": CSV, "dry_run": False}).json()
    assert again["counts"] == {"new": 0, "update": 0, "same": 2, "error": 1}
    posts = {p["ext_no"]: p for p in _posts(client)}
    one = posts["1"]
    assert (one["planned_date"], one["status"], one["format"], one["duration_s"]) == ("2026-12-05", "posted", "Reels", 32)
    assert (one["viewers"], one["non_follower_pct"], one["engagement_pct"], one["views"]) == (1234, 45.3, 6.5, 12500)
    assert one["traffic_sources"] == "Keşfet %60; Profil %40" and one["notes"] == "=deneme" and one["version"] == 1
    two = posts["2"]
    assert two["status"] == "idea" and two["format"] == "Single image" and two["viewers"] is None and two["likes"] is None


def test_import_updates_changed_cells_and_never_blanks(client):
    url = "/api/admin/content/posts/import"
    client.post(url, json={"csv": CSV, "dry_run": False})
    newer = "#,Tarih,Post,Beğeni,Yorum\n1,2026-12-05,Uydurma gönderi bir,150,\n,2026-12-06,İKİNCİ UYDURMA,5,\n"
    r = client.post(url, json={"csv": newer, "dry_run": False}).json()
    assert r["counts"] == {"new": 0, "update": 2, "same": 0, "error": 0}
    posts = _posts(client)
    assert len(posts) == 2
    one = next(p for p in posts if p["ext_no"] == "1")
    assert one["likes"] == 150 and one["comments"] == 3 and one["version"] == 2


def test_import_matches_manual_post_and_keeps_same_day_twins(client):
    url = "/api/admin/content/posts/import"
    client.post("/api/admin/content/posts", json={"title": "Story", "planned_date": "2026-12-08"})
    twins = "Tarih,Post,Format\n08.12.2026,Story,Story\n08.12.2026,Story,Story\n"
    assert client.post(url, json={"csv": twins, "dry_run": False}).json()["counts"]["new"] == 1
    assert client.post(url, json={"csv": twins, "dry_run": False}).json()["counts"]["same"] == 2
    assert len(_posts(client)) == 2


def test_import_rejects_unknown_file(client):
    r = client.post("/api/admin/content/posts/import", json={"csv": "a,b\n1,2\n"})
    assert r.status_code == 422


def test_followers_one_value_per_day(client):
    for n in (10, 12):
        assert client.put("/api/admin/content/followers", json={"day": "2026-12-01", "followers": n}).status_code == 200
    assert client.get("/api/admin/content/posts").json()["followers"] == [{"day": "2026-12-01", "followers": 12}]
    assert client.put("/api/admin/content/followers", json={"day": "bad", "followers": 1}).status_code == 422
    client.delete("/api/admin/content/followers/2026-12-01")
    assert client.get("/api/admin/content/posts").json()["followers"] == []


def test_number_and_date_parsing():
    assert pc.parse_number("views", "1,234") == 1234
    assert pc.parse_number("views", "1.234.567") == 1234567
    assert pc.parse_number("views", "1234.0") == 1234
    assert pc.parse_number("likes", "2K") == 2000
    assert pc.parse_number("engagement_pct", "1.234,5") == 1234.5
    with pytest.raises(ValueError):
        pc.parse_number("likes", "12,5")
    assert pc.parse_date("12/25/2026 14:30") == ("2026-12-25", "14:30")
    assert pc.parse_date("3.4.26") == ("2026-04-03", None)


URL = "/api/admin/content/posts/import"


def test_import_blank_title_keeps_the_real_one(client):
    client.post("/api/admin/content/posts", json={"title": "Gerçek başlık", "ext_no": "5", "planned_date": "2026-12-09"})
    csv_text = "#,Tarih,Post,Beğeni\n5,2026-12-09,,40\n"
    r = client.post(URL, json={"csv": csv_text, "dry_run": False}).json()
    assert r["counts"] == {"new": 0, "update": 1, "same": 0, "error": 0} and r["rows"][0]["changed"] == ["likes"]
    assert [(p["title"], p["likes"]) for p in _posts(client)] == [("Gerçek başlık", 40)]


def test_import_blank_title_gets_placeholder_only_when_new(client):
    csv_text = "#,Tarih,Post\n6,2026-12-10,\n,2026-12-11,\n7,,\n"
    assert client.post(URL, json={"csv": csv_text, "dry_run": False}).json()["counts"]["new"] == 3
    assert sorted(p["title"] for p in _posts(client)) == ["Post 2026-12-11", "Post 6", "Post 7"]
    assert client.post(URL, json={"csv": csv_text, "dry_run": False}).json()["counts"]["same"] == 3


@pytest.mark.parametrize("with_notes_column", [False, True])
def test_import_unknown_format_appends_to_notes_once(client, with_notes_column):
    client.post("/api/admin/content/posts", json={"title": "Notlu", "planned_date": "2026-12-09", "notes": "eski not"})
    csv_text = ("Tarih,Post,Format,Notlar\n2026-12-09,Notlu,Canlı yayın,\n" if with_notes_column
                else "Tarih,Post,Format\n2026-12-09,Notlu,Canlı yayın\n")
    assert client.post(URL, json={"csv": csv_text, "dry_run": False}).json()["counts"]["update"] == 1
    assert _posts(client)[0]["notes"] == "eski not\nFormat: Canlı yayın"
    assert client.post(URL, json={"csv": csv_text, "dry_run": False}).json()["counts"]["same"] == 1
    assert _posts(client)[0]["notes"] == "eski not\nFormat: Canlı yayın"


def test_import_followers_sheet_saves_counts_not_posts(client):
    csv_text = "Tarih;Takipçi;Artış\n06.12.2026;1.200;\n13.12.2026;1.250;50\n20.12.2026;;\n"
    pre = client.post(URL, json={"csv": csv_text}).json()
    assert pre["kind"] == "followers" and pre["counts"] == {"new": 2, "update": 0, "same": 0, "error": 1}
    assert client.get("/api/admin/content/posts").json()["followers"] == []
    client.post(URL, json={"csv": csv_text, "dry_run": False})
    again = client.post(URL, json={"csv": csv_text.replace("1.250", "1.260"), "dry_run": False}).json()
    assert again["counts"] == {"new": 0, "update": 1, "same": 1, "error": 1}
    got = client.get("/api/admin/content/posts").json()
    assert got["posts"] == [] and got["followers"] == [{"day": "2026-12-13", "followers": 1260},
                                                       {"day": "2026-12-06", "followers": 1200}]


def test_import_without_post_column_is_rejected(client):
    r = client.post(URL, json={"csv": "Tarih,Artış\n2026-12-06,5\n", "dry_run": False})
    assert r.status_code == 422 and "Post" in r.json()["detail"]
    assert _posts(client) == []
