# -*- coding: utf-8 -*-
"""Test oturumu: sunucunun arka plan isleri KAPALI, veritabani GECICI.

1) Arka plan isleri
`api.main` import edilince katalog senkronu, canli skor ve canli olay dongusu
thread'leri basliyordu; 12-20 sn sonra GERCEK saglayicilara (FotMob,
EuroLeague) gidip o an hangi testin gecici veritabani aktifse ona
yaziyorlardi. Suite 20 sn'yi gecince bu rastgele bir fikstürü dusurdu
(UNIQUE constraint failed: rankit_competitions.id, 2026-09-22). Testler canli
servise dokunmamali. Bir gelistirici isterse ortam degiskeniyle acabilir.

2) Veritabani
Test dosyalarinin cogu kendi gecici DB_PATH'ini MODUL ICINDE, import sirasinda
ataniyor. Ama api.db DB_PATH'i ilk import edildiginde bir kez okuyor: toplu
kosuda bir test dosyasi uygulamayi kendininkinden ONCE import ederse DB_PATH
hic atanmamis olur ve api.db varsayilana, yani GELISTIRICININ GERCEK
data/app.db'sine duser. Bu gercekten oldu: tam suite kosulari yerel veritabanina
yuzlerce test kullanicisi yazdi ve bir testin `DELETE FROM saved_rosters`
satirlari oradaki kayitli kadrolari sildi.

Burada, hicbir test modulu import edilmeden ONCE, tum oturum icin gecici bir
dosya atiyoruz. Modullerin kendi atamalari (api.db zaten import edildiyse) etkisiz
kalir, hepsi ayni gecici veritabanini paylasir. Atama KOSULSUZ: ortamda kalmis
bir DB_PATH (ornegin gelistiricinin kabuğunda) testleri gercek veritabanina
yonlendirmesin. Bilerek gercek veritabaniyla kosmak isteyen PYTEST_REAL_DB=1
verir; bunu yapmak icin cok iyi bir sebebin olmali.
"""
import os
import tempfile
from pathlib import Path

os.environ.setdefault("RANKIT_BACKGROUND_JOBS", "0")

if not os.environ.get("PYTEST_REAL_DB"):
    os.environ["DB_PATH"] = str(Path(tempfile.mkdtemp(prefix="pa_pytest_")) / "test.db")


# 3) Hiz siniri
# api.main'deki IP basina hiz siniri (_RL, 120 istek/60 sn) bellekte ve tum
# TestClient istekleri ayni "testclient" IP'sinden gelir: suite buyudukce bir
# dakikada 120'yi asip ilgisiz testler 429 aliyordu (2026-12-07: arcade +
# fantasy assistant testleri eklenince test_fantasy_phase2 dustu). Her testten
# once sayaci sifirla; hiz sinirini test eden bir test kendi icinde yine sayar.
import sys

import pytest


@pytest.fixture(autouse=True)
def _reset_rate_limit():
    main = sys.modules.get("api.main")
    if main is not None and hasattr(main, "_RL"):
        with main._RL_LOCK:
            main._RL.clear()
    yield


# Big Games denge testleri (binlerce bot maçı, dakikalar sürer): yalnız `-m balance` ile ya da
# BIGG_BALANCE=1 ortamında koşar; normal suite'te atlanır.
def pytest_configure(config):
    config.addinivalue_line("markers", "balance: Big Games denge simülasyonu (yavaş; -m balance)")


def pytest_collection_modifyitems(config, items):
    if "balance" in (config.getoption("-m") or "") or os.environ.get("BIGG_BALANCE") == "1":
        return
    skip = pytest.mark.skip(reason="denge testi: -m balance ile koş")
    for it in items:
        if "balance" in it.keywords:
            it.add_marker(skip)
