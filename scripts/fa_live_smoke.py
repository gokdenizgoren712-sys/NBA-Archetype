# -*- coding: utf-8 -*-
"""Fantasy Assistant CANLI duman testi (gerçek Anthropic API). Anahtar yoksa net hata ile çıkar.

Kullanım (anahtarı yalnız bu komut için ver, oturuma export etme):
    ANTHROPIC_API_KEY="$FA_TEST_ANTHROPIC_KEY" python scripts/fa_live_smoke.py

Uygulamanın KENDİ yolunu (TestClient -> api/fantasy_assistant.py -> src/fantasy_assistant/llm.py) geçici DB'de
çalıştırır; çağrı başı usage/USD'yi pricing.py ile yazdırır. Bütçe tavanı: BUDGET_USD (varsayılan 0.50).
Anahtar HİÇBİR yere yazdırılmaz/loglanmaz.
"""
from __future__ import annotations

import io
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, ROOT.as_posix())

if not os.environ.get("ANTHROPIC_API_KEY", "").strip():
    sys.exit('HATA: ANTHROPIC_API_KEY yok. Çalıştır: ANTHROPIC_API_KEY="$FA_TEST_ANTHROPIC_KEY" python scripts/fa_live_smoke.py')

_tmp = tempfile.mkdtemp(prefix="fa_smoke_")
os.environ["DB_PATH"] = str(Path(_tmp) / "smoke.db")           # api.db import edilmeden ÖNCE
os.environ.setdefault("MONTHLY_BUDGET_USD", "40")

from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image, ImageDraw, ImageFilter, ImageFont  # noqa: E402

import api.db as DB  # noqa: E402
from api import fantasy_assistant as fa  # noqa: E402
from api.auth import get_current_user, get_optional_user  # noqa: E402
from api.main import app  # noqa: E402

BUDGET_USD = float(os.environ.get("FA_SMOKE_BUDGET", "0.50"))
BASE = "/api/fantasy-assistant"
# (görünen ad, poz) — gerçek havuz adları; biri aksanlı, ikisi kısaltılmış
ROSTER = [("Nikola Jokić", "C"), ("S. Gilgeous-Alexander", "PG"), ("Victor Wembanyama", "C"), ("Tyrese Maxey", "SG"),
          ("Donovan Mitchell", "SG"), ("Scottie Barnes", "SF"), ("Jayson Tatum", "SF"), ("A. Edwards", "SG"),
          ("Cade Cunningham", "PG"), ("Chet Holmgren", "C"), ("Bam Adebayo", "C"), ("Jamal Murray", "PG"),
          ("Evan Mobley", "PF")]
OTHER = ["Luka Dončić", "Stephen Curry", "Jalen Johnson", "Trey Murphy III", "Karl-Anthony Towns", "Tyrese Haliburton"]


def _font(sz, bold=False):
    p = "/usr/share/fonts/truetype/dejavu/DejaVuSans%s.ttf" % ("-Bold" if bold else "")
    try:
        return ImageFont.truetype(p, sz)
    except OSError:
        return ImageFont.load_default()


def make_roster_png(blur: float = 0.0, scale: float = 1.0) -> bytes:
    img = Image.new("RGB", (900, 120 + 44 * len(ROSTER)), "white")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 900, 70], fill="#d00")
    d.text((20, 18), "Team: Hardwood Heroes", font=_font(30, True), fill="white")
    d.text((20, 84), "SLOT   PLAYER                               POS     FPTS", font=_font(14, True), fill="#555")
    for i, (n, pos) in enumerate(ROSTER):
        y = 110 + 44 * i
        d.line([0, y - 4, 900, y - 4], fill="#ddd")
        d.text((20, y + 6), ["PG", "SG", "SF", "PF", "C", "G", "F", "UTIL", "UTIL", "UTIL", "BN", "BN", "IR"][i], font=_font(16), fill="#333")
        d.text((120, y + 4), n, font=_font(22, True), fill="black")
        d.text((560, y + 8), pos, font=_font(16), fill="#333")
        d.text((700, y + 8), f"{58.3 - i * 2.1:.1f}", font=_font(16), fill="#333")
    if scale != 1.0:
        img = img.resize((int(img.width * scale), int(img.height * scale)))
    if blur:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    b = io.BytesIO()
    img.save(b, "PNG")
    return b.getvalue()


def usage_rows():
    with DB.get_conn() as c:
        return [dict(r) for r in c.execute("SELECT * FROM llm_usage ORDER BY id").fetchall()]


_seen = 0


def report(label):
    global _seen
    rows = usage_rows()
    for r in rows[_seen:]:
        print(f"   [{label}] model={r['model']} usd=${r['usd']:.5f} tokens={ {k: r[k] for k in r.keys() if 'token' in k} }")
    _seen = len(rows)
    total = sum(r["usd"] for r in rows)
    print(f"   toplam harcama: ${total:.5f} / ${BUDGET_USD:.2f}")
    if total > BUDGET_USD:
        sys.exit("HATA: bütçe aşıldı, durduruldu")
    return total


def main():
    DB.init_db()
    with DB.get_conn() as c:
        c.execute("INSERT OR IGNORE INTO users(id,email,username,hashed_password) VALUES(9001,'smoke@x.io','smoke','x')")
        c.commit()
    app.dependency_overrides[get_current_user] = lambda: {"sub": "9001", "role": "user"}
    app.dependency_overrides[get_optional_user] = lambda: {"sub": "9001", "role": "user"}
    cl = TestClient(app)
    ok = True

    lid = cl.post(f"{BASE}/leagues", json={"name": "Smoke", "platform": "espn", "scoring": "9-cat"}).json()["id"]

    print("a1) Net ekran görüntüsü (Haiku yolu)")
    r = cl.post(f"{BASE}/screenshot", data={"league_id": str(lid)}, files={"file": ("s.png", make_roster_png(), "image/png")})
    print("   HTTP", r.status_code, (r.text[:300] if r.status_code != 200 else ""))
    if r.status_code == 200:
        j = r.json()
        print(f"   model={j['model']} retried={j['retried']} match_rate={j['match_rate']} team={j.get('team_name')!r} n={len(j['players'])}")
        for p in j["players"]:
            print("    ", p)
        ok &= j["match_rate"] >= 0.9
        mine_players = [{"raw_name": p["raw_name"], "player_id": p["player_id"]} for p in j["players"]]
    else:
        ok = False
        mine_players = [{"raw_name": n} for n, _ in ROSTER]
    report("a1")

    print("a2) Bulanık/küçük görsel (Sonnet yeniden deneme yolunu zorla)")
    r = cl.post(f"{BASE}/screenshot", data={"league_id": str(lid)},
                files={"file": ("s.png", make_roster_png(blur=1.2, scale=0.13), "image/png")})
    print("   HTTP", r.status_code, (r.text[:300] if r.status_code != 200 else ""))
    if r.status_code == 200:
        j = r.json()
        print(f"   model={j['model']} retried={j['retried']} match_rate={j['match_rate']} n={len(j['players'])}")
    report("a2")

    print("b) Chat — 2 takımlı lig")
    # Gerçekçi trade adayı çıksın: bizim takım orta sıra derinlik, rakip üst sıra yıldızlar (2-for-1 konsolidasyon)
    pool = fa._pool_df("9-cat").sort_values("RANK")["PLAYER_NAME"].tolist()
    cl.put(f"{BASE}/leagues/{lid}/team", json={"name": "Hardwood Heroes", "is_mine": True,
                                                "players": [{"raw_name": n} for n in pool[10:23]]})
    cl.put(f"{BASE}/leagues/{lid}/team", json={"name": "Rival", "is_mine": False, "players": [{"raw_name": n} for n in pool[0:8]]})
    for q in ("who should I pick up?", "give me a trade idea"):
        r = cl.post(f"{BASE}/chat", json={"league_id": lid, "message": q})
        print(f"   Q: {q} -> HTTP {r.status_code}")
        if r.status_code == 200:
            print("   A:", r.json()["answer"][:500].replace("\n", " "))
        else:
            print("  ", r.text[:300]); ok = False
        report("chat")
    print("c) Takas araçları (evaluate_trade / find_trades) — kabul edilebilirlik")
    mine_best, rival_best, rival2 = pool[10], pool[0], pool[1]
    qs = (f"Would the other manager accept my {mine_best} for their {rival_best}? Evaluate that trade.",
          f"Find me a trade for {rival2} that the other side would actually accept.",
          "Evaluate: I give Zzzq Wxyzz, I get Jokic.")                      # eşleşmeyen isim: model hangi oyuncuyu kastettiğini sormalı
    n_before = len(usage_rows())
    for q in qs:
        r = cl.post(f"{BASE}/chat", json={"league_id": lid, "message": q})
        print(f"   Q: {q} -> HTTP {r.status_code}")
        if r.status_code == 200:
            print("   A:", r.json()["answer"][:600].replace("\n", " "))
        else:
            print("  ", r.text[:300]); ok = False
        report("tools")
    rows = usage_rows()[n_before:]
    print(f"   API çağrısı sayısı (3 soru): {len(rows)} (tool turu varsa > 3), kota sayan: {sum(x['counts'] for x in rows)}")
    ok &= len(rows) > 3
    chat_rows = [x for x in usage_rows() if x["kind"] == "chat"][:2]
    cr = [x.get("cache_read_tokens", 0) for x in chat_rows]
    print("   chat cache_read_tokens:", cr)
    if len(cr) >= 2 and cr[1] <= 0:
        print("   UYARI: ikinci çağrıda cache_read == 0"); ok = False
    print("SONUÇ:", "TAMAM" if ok else "SORUN VAR")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
