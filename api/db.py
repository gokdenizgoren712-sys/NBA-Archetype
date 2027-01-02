"""SQLite veritabanı kurulumu."""
import sqlite3, os
from pathlib import Path

DB_PATH = Path(os.environ.get("DB_PATH", str(Path(__file__).parent.parent / "data" / "app.db")))

def get_conn():
    # timeout + busy_timeout: bir yazici baskasini beklerken HEMEN hata vermesin.
    # Varsayilan 5sn yeterli gorunuyordu ama rollback-journal modunda OKUYAN bir
    # baglanti YAZANI blokluyor ve SQLite kilitlenme ihtimalinde beklemeden
    # SQLITE_BUSY donuyor -- bu yuzden WAL de sart (init_db).
    conn = sqlite3.connect(str(DB_PATH), timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 15000")
    return conn

RANKIT_SPORTS = ("Basketball", "Football", "Olympics", "Volleyball")


def _migrate_competition_sports() -> None:
    """rankit_competitions.sport CHECK'ine yeni spor (Volleyball, 2026-10).

    SQLite bir CHECK kisitini ALTER edemiyor; belgelenen yol tabloyu yeni
    adla kurmak, veriyi kopyalamak, eskisini dusurup yenisini yeniden
    adlandirmak. Yabanci anahtarlar ADLA baglandigi icin (rankit_matches,
    koleksiyonlar...) yeniden adlandirmadan sonra yeni tabloyu gosterir;
    islem foreign_keys KAPALIYKEN ve tek transaction icinde yapilir, kimlikler
    aynen kopyalanir. Idempotent: kisit zaten genisse hicbir sey yapmaz."""
    if not DB_PATH.exists():
        return
    conn = sqlite3.connect(str(DB_PATH), timeout=15, isolation_level=None)
    try:
        row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='rankit_competitions'").fetchone()
        if not row or "Volleyball" in row[0]:
            return
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(f"""CREATE TABLE rankit_competitions__new (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            sport       TEXT NOT NULL CHECK(sport IN ({",".join(repr(x) for x in RANKIT_SPORTS)})),
            name        TEXT NOT NULL,
            country     TEXT,
            season      TEXT NOT NULL,
            UNIQUE(sport, name, season))""")
        conn.execute("""INSERT INTO rankit_competitions__new(id,sport,name,country,season)
                        SELECT id,sport,name,country,season FROM rankit_competitions""")
        conn.execute("DROP TABLE rankit_competitions")
        conn.execute("ALTER TABLE rankit_competitions__new RENAME TO rankit_competitions")
        broken = conn.execute("PRAGMA foreign_key_check").fetchall()
        if broken:
            conn.execute("ROLLBACK")
            raise RuntimeError(f"rankit_competitions migration left {len(broken)} broken references")
        conn.execute("COMMIT")
    finally:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.close()


def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    _migrate_competition_sports()
    with get_conn() as conn:
        # WAL: okuyanlar yazani bloklamiyor. Bu bir DOSYA ayari, bir kez
        # yazilir ve kalir. Gerekcesi olculdu (2026-09-23): `GET /collections`
        # koleksiyonlari TEMBEL olusturuyor (INSERT OR IGNORE) ve iki istek
        # ust uste gelince -- React StrictMode'un cift cagrisi bile yetiyor --
        # "database is locked" ile **500** donuyordu. Ekran o yuzden bos kaldi.
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            email            TEXT UNIQUE NOT NULL,
            username         TEXT UNIQUE NOT NULL,
            hashed_password  TEXT NOT NULL,
            role             TEXT NOT NULL DEFAULT 'user',
            is_banned        INTEGER NOT NULL DEFAULT 0,
            reset_token      TEXT,
            reset_expires    TEXT,
            created_at       TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS articles (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            title            TEXT NOT NULL,
            slug             TEXT UNIQUE NOT NULL,
            content          TEXT NOT NULL DEFAULT '',
            cover_image_url  TEXT,
            author_id        INTEGER REFERENCES users(id),
            status           TEXT NOT NULL DEFAULT 'draft',
            created_at       TEXT DEFAULT (datetime('now')),
            updated_at       TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS comments (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            article_id  INTEGER REFERENCES articles(id) ON DELETE CASCADE,
            user_id     INTEGER REFERENCES users(id) ON DELETE CASCADE,
            content     TEXT NOT NULL,
            created_at  TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS saved_players (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id      INTEGER REFERENCES users(id) ON DELETE CASCADE,
            player_name  TEXT NOT NULL,
            season       TEXT NOT NULL DEFAULT '2025-26',
            created_at   TEXT DEFAULT (datetime('now')),
            UNIQUE(user_id, player_name, season)
        );

        CREATE TABLE IF NOT EXISTS saved_lineups (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER REFERENCES users(id) ON DELETE CASCADE,
            players     TEXT NOT NULL,
            score       REAL,
            grade       TEXT,
            pct         REAL,
            label       TEXT,
            created_at  TEXT DEFAULT (datetime('now'))
        );

        -- Games bölümü (Higher/Lower, Chemistry, Daily hidden player, Deal or Dunk): src/arcade + api/arcade.py.
        -- Günlük modda (mode='daily') aynı kullanıcı + oyun + gün için TEK kayıt (kısmi benzersiz dizin);
        -- Practice / endless koşuları her seferinde yeni satır. score sunucuda doğrulanmış sonuçtur.
        CREATE TABLE IF NOT EXISTS arcade_runs (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            game        TEXT NOT NULL,
            day         TEXT NOT NULL,
            mode        TEXT NOT NULL,
            score       REAL NOT NULL,
            detail_json TEXT,
            created_at  TEXT DEFAULT (datetime('now'))
        );
        CREATE UNIQUE INDEX IF NOT EXISTS ux_arcade_daily ON arcade_runs(user_id, game, day) WHERE mode = 'daily';
        CREATE INDEX IF NOT EXISTS ix_arcade_board ON arcade_runs(game, mode, day, score DESC);

        -- Kart Düellosu dereceli (src/arcade/duel_rank.py + api/arcade_rooms.py): mevsim (takvim çeyreği) başına Elo. Sonuç sunucu motorundan.
        CREATE TABLE IF NOT EXISTS duel_ratings (
            user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            season_key TEXT NOT NULL,
            rating     INTEGER NOT NULL DEFAULT 1000,
            games      INTEGER NOT NULL DEFAULT 0,
            wins       INTEGER NOT NULL DEFAULT 0,
            updated    TEXT DEFAULT (datetime('now')),
            PRIMARY KEY (user_id, season_key)
        );
        CREATE INDEX IF NOT EXISTS ix_duel_ratings_board ON duel_ratings(season_key, rating DESC);

        -- Franchise Roguelike koşuları (src/arcade/franchise.py + api/arcade.py /franchise/*): durum düz JSON, sunucu-otoriter.
        -- Girişsiz de oynanır: koşu id'si + gizli token (yalnız SHA-256 özeti saklanır). Tohum bitene dek istemciye gitmez.
        CREATE TABLE IF NOT EXISTS franchise_runs (
            id          TEXT PRIMARY KEY,
            user_id     INTEGER REFERENCES users(id) ON DELETE SET NULL,
            token_hash  TEXT NOT NULL,
            seed        TEXT NOT NULL,
            state_json  TEXT NOT NULL,
            created     TEXT DEFAULT (datetime('now')),
            updated     TEXT DEFAULT (datetime('now')),
            finished    INTEGER NOT NULL DEFAULT 0,
            score       REAL NOT NULL DEFAULT 0
        );
        CREATE INDEX IF NOT EXISTS ix_franchise_user ON franchise_runs(user_id, finished);
        -- Cap Space (günlük bütçe-beşli): gün tahtası + aralığı bir kez hesaplanıp saklanır (hesap 3–40 sn; yeniden başlatmada kaybolmasın).
        -- capspace_entries: günde TEK gönderim — girişlide kullanıcı, misafirde imzalı çerez kimliği. Girişliler ayrıca arcade_runs'a yazılır.
        CREATE TABLE IF NOT EXISTS capspace_days (
            day        TEXT PRIMARY KEY,
            season     TEXT NOT NULL,
            board_json TEXT NOT NULL,
            lo         REAL NOT NULL,
            hi         REAL NOT NULL,
            created_at TEXT DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS capspace_entries (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            day        TEXT NOT NULL,
            user_id    INTEGER REFERENCES users(id) ON DELETE CASCADE,
            guest_id   TEXT,
            ip_hash    TEXT,
            ids_json   TEXT NOT NULL,
            score      INTEGER NOT NULL,
            detail_json TEXT,
            created_at TEXT DEFAULT (datetime('now'))
        );
        CREATE UNIQUE INDEX IF NOT EXISTS ux_capspace_user ON capspace_entries(user_id, day) WHERE user_id IS NOT NULL;
        CREATE UNIQUE INDEX IF NOT EXISTS ux_capspace_guest ON capspace_entries(guest_id, day) WHERE guest_id IS NOT NULL;
        CREATE INDEX IF NOT EXISTS ix_capspace_ip ON capspace_entries(ip_hash, day);

        -- Kart Düellosu günlük meydan okuma (D3b): günde TEK deneme — girişlide kullanıcı, misafirde imzalı çerez kimliği.
        -- finished=0: deneme başladı (maç bellekte; sunucu yeniden başlarsa aynı tohumla yeniden kurulur). score = sayı farkı (replay ile doğrulanmış).
        CREATE TABLE IF NOT EXISTS duel_daily (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            day        TEXT NOT NULL,
            user_id    INTEGER REFERENCES users(id) ON DELETE CASCADE,
            guest_id   TEXT,
            ip_hash    TEXT,
            match_id   TEXT,
            finished   INTEGER NOT NULL DEFAULT 0,
            score      INTEGER,
            detail_json TEXT,
            created_at TEXT DEFAULT (datetime('now'))
        );
        CREATE UNIQUE INDEX IF NOT EXISTS ux_duel_daily_user ON duel_daily(user_id, day) WHERE user_id IS NOT NULL;
        CREATE UNIQUE INDEX IF NOT EXISTS ux_duel_daily_guest ON duel_daily(guest_id, day) WHERE guest_id IS NOT NULL;
        CREATE INDEX IF NOT EXISTS ix_duel_daily_board ON duel_daily(day, finished, score);
        -- Tarih modu merdiveni (yalnız girişliler kalıcı): rung = açılan en yüksek basamak (10 = bitti), ladder_seed kullanıcıya kalıcı.
        CREATE TABLE IF NOT EXISTS duel_ladder (
            user_id     INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            rung        INTEGER NOT NULL DEFAULT 0,
            ladder_seed TEXT NOT NULL,
            updated     TEXT DEFAULT (datetime('now'))
        );

        -- Franchise R3: meta ağaç "Front Office" (koşular arası, yalnız girişli) + günlük koşu (günde TEK deneme; girişli user_id / misafir imzalı çerez).
        CREATE TABLE IF NOT EXISTS franchise_meta (
            user_id     INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            points      INTEGER NOT NULL DEFAULT 0,
            unlocks_json TEXT NOT NULL DEFAULT '[]',
            updated     TEXT DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS franchise_daily (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            day        TEXT NOT NULL,
            user_id    INTEGER REFERENCES users(id) ON DELETE CASCADE,
            guest_id   TEXT,
            ip_hash    TEXT,
            run_id     TEXT,
            finished   INTEGER NOT NULL DEFAULT 0,
            score      INTEGER,
            detail_json TEXT,
            created_at TEXT DEFAULT (datetime('now'))
        );
        CREATE UNIQUE INDEX IF NOT EXISTS ux_fr_daily_user ON franchise_daily(user_id, day) WHERE user_id IS NOT NULL;
        CREATE UNIQUE INDEX IF NOT EXISTS ux_fr_daily_guest ON franchise_daily(guest_id, day) WHERE guest_id IS NOT NULL;
        CREATE INDEX IF NOT EXISTS ix_fr_daily_board ON franchise_daily(day, finished, score);

        -- Franchise R4: Aynı Tohum Yarışı katılımcıları (replay ile doğrulanmış sonuçlar). Kod jeton (imzalı+gizli); tohum DB'de değil jetonda/koşuda.
        CREATE TABLE IF NOT EXISTS franchise_races (
            code        TEXT NOT NULL,
            run_id      TEXT NOT NULL,
            user_id     INTEGER REFERENCES users(id) ON DELETE CASCADE,
            score       INTEGER NOT NULL,
            summary_json TEXT NOT NULL,
            created     TEXT DEFAULT (datetime('now')),
            PRIMARY KEY (code, run_id)
        );
        CREATE INDEX IF NOT EXISTS ix_fr_race_code ON franchise_races(code, score);

        -- Çok oyunculu oda özetleri (api/arcade_rooms.py): canlı durum bellekte, burası yalnız denetim/anlık görüntü.
        -- Token ve gizli oyun verisi BURAYA YAZILMAZ. Sunucu açılışında bitmemiş odalar 'abandoned' olur.
        CREATE TABLE IF NOT EXISTS arcade_rooms (
            code        TEXT PRIMARY KEY,
            game        TEXT NOT NULL,
            state       TEXT NOT NULL,
            players     INTEGER NOT NULL DEFAULT 0,
            round       INTEGER NOT NULL DEFAULT 0,
            data_json   TEXT,
            created_at  TEXT DEFAULT (datetime('now')),
            updated_at  TEXT DEFAULT (datetime('now'))
        );
        UPDATE arcade_rooms SET state = 'abandoned' WHERE state IN ('lobby', 'playing', 'round_reveal');

        -- Oda KURTARMA kaydı (api/arcade_rooms.py): sunucu yeniden başlayınca (Railway deploy) odalar geri yüklensin.
        -- Token'lar ve gizli sürücü verisi İÇERİR → yalnız sunucu içi; hiçbir endpoint bunu dönmez. Oda silinince satır da silinir.
        CREATE TABLE IF NOT EXISTS arcade_room_state (
            code        TEXT PRIMARY KEY,
            state_json  TEXT NOT NULL,
            saved_at    REAL NOT NULL,
            updated_at  TEXT DEFAULT (datetime('now'))
        );

        -- Predictions: MVP merdiveni günlük anlık görüntü (yükselen/düşen oklar için). api/predictions.py.
        CREATE TABLE IF NOT EXISTS user_predictions (
            user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            kind         TEXT NOT NULL,
            season       TEXT NOT NULL,
            payload      TEXT NOT NULL,
            updated_at   TEXT DEFAULT (datetime('now')),
            PRIMARY KEY (user_id, kind, season)
        );
        CREATE INDEX IF NOT EXISTS idx_user_predictions_ks ON user_predictions(kind, season);

        CREATE TABLE IF NOT EXISTS prediction_snapshots (
            kind         TEXT NOT NULL,
            season       TEXT NOT NULL,
            day          TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            created_at   TEXT DEFAULT (datetime('now')),
            PRIMARY KEY (kind, season, day)
        );

        -- Daily Player tahmin token'ı için tek kullanımlık nonce (api/arcade.py): eski token tekrar gönderilip
        -- fazladan tahmin alınmasın. Tüketilince silinir; kullanılmayanlar 2 gün sonra temizlenir.
        CREATE TABLE IF NOT EXISTS dp_nonces (
            nonce       TEXT PRIMARY KEY,
            created_at  TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS ix_dp_nonces_age ON dp_nonces(created_at);

        -- Deal or Dunk oturumları (api/arcade.py): kutu içerikleri ve durum SUNUCUDA. Misafir = user_id NULL, id rastgele
        -- bir sır (istemci yalnızca bunu tutar). Girişli günlük oyun için (user_id, game, key) tek oturum.
        CREATE TABLE IF NOT EXISTS deal_sessions (
            id          TEXT PRIMARY KEY,
            user_id     INTEGER REFERENCES users(id) ON DELETE CASCADE,
            game        TEXT NOT NULL,
            mode        TEXT NOT NULL,
            day         TEXT NOT NULL,
            key         TEXT NOT NULL,
            state_json  TEXT NOT NULL,
            done        INTEGER NOT NULL DEFAULT 0,
            created_at  TEXT DEFAULT (datetime('now')),
            updated_at  TEXT DEFAULT (datetime('now'))
        );
        CREATE UNIQUE INDEX IF NOT EXISTS ux_deal_daily ON deal_sessions(user_id, game, key) WHERE mode = 'daily' AND user_id IS NOT NULL;
        CREATE INDEX IF NOT EXISTS ix_deal_sessions_age ON deal_sessions(updated_at);

        -- Fantasy Assistant (api/fantasy_assistant.py): kullanicinin GERCEK ligi. Gorsel saklanmaz, yalniz cikarilan kadro.
        CREATE TABLE IF NOT EXISTS fa_leagues (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            name        TEXT NOT NULL,
            platform    TEXT NOT NULL DEFAULT 'other',
            scoring     TEXT NOT NULL DEFAULT '9-cat',
            created_at  TEXT DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS fa_teams (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            league_id  INTEGER NOT NULL REFERENCES fa_leagues(id) ON DELETE CASCADE,
            name       TEXT NOT NULL,
            is_mine    INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS fa_roster (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            team_id    INTEGER NOT NULL REFERENCES fa_teams(id) ON DELETE CASCADE,
            raw_name   TEXT NOT NULL,
            player_id  INTEGER
        );
        -- Paylasilan lig: uyelik (owner|member). my_team_id = bu uyenin sahiplendigi takim (is_mine'in uye bazli hali).
        CREATE TABLE IF NOT EXISTS fa_league_members (
            league_id  INTEGER NOT NULL REFERENCES fa_leagues(id) ON DELETE CASCADE,
            user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            role       TEXT NOT NULL DEFAULT 'member',
            my_team_id INTEGER REFERENCES fa_teams(id) ON DELETE SET NULL,
            joined_at  TEXT DEFAULT (datetime('now')),
            PRIMARY KEY (league_id, user_id)
        );
        CREATE INDEX IF NOT EXISTS ix_fa_members_user ON fa_league_members(user_id);
        CREATE INDEX IF NOT EXISTS ix_fa_teams_league ON fa_teams(league_id);
        CREATE INDEX IF NOT EXISTS ix_fa_roster_team ON fa_roster(team_id);
        -- LLM harcamasi (USD response.usage'dan). counts=0: kota saymayan yeniden deneme (Haiku -> Sonnet).
        CREATE TABLE IF NOT EXISTS llm_usage (
            id                 INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id            INTEGER REFERENCES users(id) ON DELETE SET NULL,
            kind               TEXT NOT NULL,            -- screenshot | chat
            model              TEXT NOT NULL,
            input_tokens       INTEGER NOT NULL DEFAULT 0,
            output_tokens      INTEGER NOT NULL DEFAULT 0,
            cache_read_tokens  INTEGER NOT NULL DEFAULT 0,
            cache_write_tokens INTEGER NOT NULL DEFAULT 0,
            usd                REAL NOT NULL DEFAULT 0,
            counts             INTEGER NOT NULL DEFAULT 1,
            created_at         TEXT NOT NULL
        );
        -- Fantasy "geçen hafta" tablosu anlık görüntüleri (admin Content Studio; her Pazartesi otomatik): api/fantasy_week.py
        CREATE TABLE IF NOT EXISTS fantasy_week_snapshots (
            week_label   TEXT NOT NULL,
            season       TEXT NOT NULL,
            payload      TEXT NOT NULL,
            generated_at TEXT NOT NULL,
            PRIMARY KEY (season, week_label)
        );
        -- Content Studio gönderi takvimi ve takipçi kaydı (api/social_posts.py). version: araya giren düzenleme ezilmesin.
        -- Sonuç alanları boşsa NULL kalır (0 değil).
        CREATE TABLE IF NOT EXISTS social_posts (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            version           INTEGER NOT NULL DEFAULT 1,
            status            TEXT NOT NULL DEFAULT 'idea',
            ext_no            TEXT NOT NULL DEFAULT '',
            planned_date      TEXT,
            planned_time      TEXT,
            title             TEXT NOT NULL,
            caption           TEXT NOT NULL DEFAULT '',
            format            TEXT NOT NULL DEFAULT '',
            owner             TEXT NOT NULL DEFAULT '',
            ig_url            TEXT NOT NULL DEFAULT '',
            link_tab          TEXT NOT NULL DEFAULT '',
            link_table        TEXT NOT NULL DEFAULT '',
            link_period       TEXT NOT NULL DEFAULT '',
            link_player       TEXT NOT NULL DEFAULT '',
            notes             TEXT NOT NULL DEFAULT '',
            duration_s        REAL,
            viewers           INTEGER,
            non_follower_pct  REAL,
            engagement_pct    REAL,
            sends             INTEGER,
            skip_pct          REAL,
            avg_watch_s       REAL,
            likes             INTEGER,
            comments          INTEGER,
            saves             INTEGER,
            profile_visits    INTEGER,
            follows           INTEGER,
            views             INTEGER,
            traffic_sources   TEXT NOT NULL DEFAULT '',
            created_at        TEXT NOT NULL,
            updated_at        TEXT NOT NULL,
            updated_by        TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS social_followers (
            day        TEXT PRIMARY KEY,
            followers  INTEGER NOT NULL
        );
        -- Yahoo Fantasy bağlantısı (api/fantasy_yahoo.py): token'lar FERNET ile şifreli (anahtar sunucu sırrından türetilir)
        CREATE TABLE IF NOT EXISTS yahoo_connections (
            user_id      INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            guid         TEXT,
            access_enc   TEXT NOT NULL,
            refresh_enc  TEXT NOT NULL,
            expires_at   INTEGER NOT NULL,
            connected_at TEXT DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS yahoo_oauth_pending (
            nonce      TEXT PRIMARY KEY,
            user_id    INTEGER NOT NULL,
            verifier   TEXT NOT NULL,
            expires_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS yahoo_pct_owned (
            player_id INTEGER NOT NULL,
            day       TEXT NOT NULL,
            pct       REAL NOT NULL,
            PRIMARY KEY (player_id, day)
        );
        CREATE TABLE IF NOT EXISTS yahoo_league_data (
            league_id  INTEGER NOT NULL REFERENCES fa_leagues(id) ON DELETE CASCADE,
            kind       TEXT NOT NULL,
            payload    TEXT NOT NULL,
            fetched_at TEXT NOT NULL,
            PRIMARY KEY (league_id, kind)
        );
        CREATE INDEX IF NOT EXISTS ix_llm_usage_time ON llm_usage(created_at);
        CREATE INDEX IF NOT EXISTS ix_llm_usage_user ON llm_usage(user_id, kind, created_at);

        CREATE TABLE IF NOT EXISTS lineup_games (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER REFERENCES users(id) ON DELETE CASCADE,
            pct         INTEGER NOT NULL,
            grade       TEXT NOT NULL,
            lineup_json TEXT,
            created_at  TEXT DEFAULT (datetime('now'))
        );

        -- "Kadro Kaydetme" (bkz. docs/online-architecture-review-and-roadmap.md Faz 1).
        -- roster_json BİLEREK lineup_json (sadece isim) ile AYNI ŞEKİL DEĞİL — Board
        -- Challenge'da (lineup_games.roster_json) yaşanan "sadece isimle headToHead.js
        -- çalışmaz" hatasına tekrar düşmemek için tam oyuncu satırı (PLAYER_NAME,
        -- primary_arch, overall_score, score_*, _season, _cost, _posPenalty) taşır —
        -- aynı şekli _backfill_roster_json_once() (api/main.py) zaten üretiyor.
        CREATE TABLE IF NOT EXISTS saved_rosters (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id      INTEGER REFERENCES users(id) ON DELETE CASCADE,
            name         TEXT NOT NULL,
            source_mode  TEXT NOT NULL DEFAULT 'single',   -- 'single' | 'same_screen' | 'with_a_friend'
            mode         TEXT NOT NULL DEFAULT 'classic',  -- 'classic' | 'salarycap'
            sim_era      TEXT,
            roster_json  TEXT NOT NULL,
            overall_pct  REAL,
            grade        TEXT,
            -- Futbol kadrolari 18 kisi ve dizilis kodlu ('4-3-3'); basketbol
            -- 9 kisi ve 'classic'/'salarycap'. Tek tabloyu ikisi paylasiyor,
            -- ayrimi bu kolon tutuyor. Eski satirlar basketbol.
            sport        TEXT NOT NULL DEFAULT 'basketball',
            created_at   TEXT DEFAULT (datetime('now')),
            UNIQUE(user_id, name)
        );

        CREATE TABLE IF NOT EXISTS challenge_results (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            challenger_id  INTEGER REFERENCES users(id) ON DELETE CASCADE,
            entry_id       INTEGER REFERENCES lineup_games(id) ON DELETE CASCADE,
            won            INTEGER NOT NULL,
            series_score   TEXT,
            created_at     TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS tag_corrections (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id         INTEGER REFERENCES users(id) ON DELETE CASCADE,
            player_name     TEXT NOT NULL,
            season          TEXT NOT NULL DEFAULT '2025-26',
            current_arch    TEXT NOT NULL,
            suggested_arch  TEXT NOT NULL,
            note            TEXT,
            status          TEXT NOT NULL DEFAULT 'pending',
            created_at      TEXT DEFAULT (datetime('now'))
        );

        -- Futbol arketip sözlüğü geri bildirimi (2026-08). Basketboldaki
        -- tag_corrections'tan AYRI ve farklı şekilli: orada bir OYUNCUnun
        -- etiketi düzeltiliyor, burada henüz oyuncu yok — sözlüğün KENDİSİ
        -- (isim değişikliği ya da eksik arketip) tartışılıyor.
        -- phase: gk | def | mid | fwd   ·   kind: rename | add | other
        -- Oyuncu fotografinin kartta nasil oturdugu. Cutout'lar farkli en/boy
        -- oranlarinda cikiyor (kimi omuzdan, kimi belden); tek bir CSS kurali
        -- hepsine uymuyor. Admin bunlari tek tek duzeltebilsin diye kalici
        -- olarak burada. Kayit YOKSA kart varsayilan yerlesimi kullanir.
        -- Futbol kafa kafaya odalari. Basketbolun game_rooms'undan AYRI:
        -- orada iki NBA takimindan canli sirayla draft ediliyor, burada her
        -- oyuncu kendi XI'ini kurup GONDERIYOR ve iki taraf da gonderince
        -- eslesme SUNUCUDA cozuluyor. Sonucu istemciye birakmak, oyuncunun
        -- kendi skorunu bildirmesi demek olurdu.
        CREATE TABLE IF NOT EXISTS football_h2h_rooms (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            room_code     TEXT UNIQUE NOT NULL,
            mode          TEXT NOT NULL DEFAULT 'friend',   -- friend | online
            status        TEXT NOT NULL DEFAULT 'waiting',  -- waiting|building|resolved|abandoned
            season        TEXT,
            p1_user_id    INTEGER REFERENCES users(id) ON DELETE SET NULL,
            p2_user_id    INTEGER REFERENCES users(id) ON DELETE SET NULL,
            p1_squad_json TEXT,      -- [{PLAYER_ID, SEASON}] — 11 ilk 11
            p2_squad_json TEXT,
            p1_name       TEXT,
            p2_name       TEXT,
            result_json   TEXT,      -- sunucuda cozulen eslesme
            created_at    TEXT DEFAULT (datetime('now')),
            updated_at    TEXT DEFAULT (datetime('now'))
        );

        -- Biten her kafa kafaya elemenin KALICI kaydı. football_h2h_rooms'taki
        -- result_json yalnız SON elemeyi tutuyor (rövanş üzerine yazıyor), o
        -- yüzden galibiyet/mağlubiyet oradan sayılamaz. Eşleşme kartındaki
        -- rakip rekoru bu tablodan geliyor.
        CREATE TABLE IF NOT EXISTS football_h2h_results (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            room_code      TEXT NOT NULL,
            -- ON DELETE SET NULL: hesap silinince bu satırlardaki kimlik boşalır
            -- (tests/test_security_hardening.py şemadan denetliyor). Silinen
            -- kullanıcı anonimleşir; sağ kalan oyuncunun p?_user_id'si ve
            -- galibiyeti yerinde kaldığı için REKORU bozulmaz.
            p1_user_id     INTEGER REFERENCES users(id) ON DELETE SET NULL,
            p2_user_id     INTEGER REFERENCES users(id) ON DELETE SET NULL,
            winner_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            decided_by     TEXT,
            created_at     TEXT DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS idx_fb_h2h_res_p1 ON football_h2h_results(p1_user_id);
        CREATE INDEX IF NOT EXISTS idx_fb_h2h_res_p2 ON football_h2h_results(p2_user_id);
        CREATE INDEX IF NOT EXISTS idx_fb_h2h_res_win ON football_h2h_results(winner_user_id);

        -- Board meydan okumaları. H2H sonuçlarından AYRI: rakip (kadronun sahibi)
        -- oyunda yoktu, onun rekoruna ne galibiyet ne mağlubiyet yazılmamalı.
        -- Basketbolun challenge_results'ının karşılığı.
        CREATE TABLE IF NOT EXISTS football_challenge_results (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            challenger_id  INTEGER REFERENCES users(id) ON DELETE CASCADE,
            entry_id       INTEGER REFERENCES saved_rosters(id) ON DELETE CASCADE,
            room_code      TEXT,
            won            INTEGER NOT NULL,          -- 1: meydan okuyan kazandı
            decided_by     TEXT,
            agg            TEXT,                      -- "3-2" (meydan okuyan - kadro)
            created_at     TEXT DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS idx_fb_chal_entry ON football_challenge_results(entry_id);

        CREATE TABLE IF NOT EXISTS football_photo_layout (
            player_id  INTEGER PRIMARY KEY,
            scale      REAL NOT NULL DEFAULT 1.0,   -- 0.6 .. 2.0
            offset_x   REAL NOT NULL DEFAULT 50.0,  -- object-position %
            offset_y   REAL NOT NULL DEFAULT 100.0, -- 100 = alta hizali
            updated_at TEXT DEFAULT (datetime('now')),
            updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS football_archetype_feedback (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id      INTEGER REFERENCES users(id) ON DELETE CASCADE,
            phase        TEXT NOT NULL,
            kind         TEXT NOT NULL DEFAULT 'other',
            archetype    TEXT,
            suggestion   TEXT NOT NULL,
            note         TEXT,
            status       TEXT NOT NULL DEFAULT 'pending',
            created_at   TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS game_rooms (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            room_code        TEXT UNIQUE NOT NULL,
            mode             TEXT NOT NULL,                     -- 'friend' | 'online'
            status           TEXT NOT NULL DEFAULT 'waiting',   -- waiting|drafting|complete|abandoned
            season           TEXT NOT NULL,
            team_a           TEXT NOT NULL,
            team_b           TEXT NOT NULL,
            pool_json        TEXT,
            player1_user_id  INTEGER REFERENCES users(id),
            player2_user_id  INTEGER REFERENCES users(id),
            turn_user_id     INTEGER,
            pick_number      INTEGER NOT NULL DEFAULT 0,
            created_at       TEXT DEFAULT (datetime('now')),
            updated_at       TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS game_room_picks (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            room_id      INTEGER REFERENCES game_rooms(id) ON DELETE CASCADE,
            user_id      INTEGER REFERENCES users(id),
            player_id    TEXT NOT NULL,
            slot_index   INTEGER NOT NULL,
            pick_number  INTEGER NOT NULL,
            created_at   TEXT DEFAULT (datetime('now'))
        );

        -- RankIt by Primary Arch: scouting verisinden tamamen bagimsiz sosyal
        -- mac gunlugu. Tum tablolar rankit_ prefix'iyle izole tutulur.
        CREATE TABLE IF NOT EXISTS rankit_competitions (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            sport       TEXT NOT NULL CHECK(sport IN ('Basketball','Football','Olympics','Volleyball')),
            name        TEXT NOT NULL,
            country     TEXT,
            season      TEXT NOT NULL,
            UNIQUE(sport, name, season)
        );

        CREATE TABLE IF NOT EXISTS rankit_teams (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            sport       TEXT NOT NULL,
            name        TEXT NOT NULL,
            short_name  TEXT NOT NULL,
            color       TEXT NOT NULL DEFAULT '#FFB11B',
            crest_url   TEXT,
            country     TEXT,
            UNIQUE(sport, name)
        );

        -- Kulup armaları maç/kullanıcı verisinden bağımsız yönetilir. Aynı
        -- takım için kaynak ve güncelleme zamanı ayrıca izlenebilir.
        CREATE TABLE IF NOT EXISTS rankit_team_logos (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            team_id     INTEGER NOT NULL UNIQUE REFERENCES rankit_teams(id) ON DELETE CASCADE,
            logo_url    TEXT NOT NULL,
            source      TEXT NOT NULL DEFAULT 'provider',
            updated_at  TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS rankit_sync_state (
            job_name         TEXT PRIMARY KEY,
            last_attempt     TEXT,
            last_success     TEXT,
            last_error       TEXT,
            updated_matches  INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS rankit_players (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            sport       TEXT NOT NULL,
            team_id     INTEGER REFERENCES rankit_teams(id) ON DELETE SET NULL,
            name        TEXT NOT NULL,
            shirt_no    TEXT,
            image_url   TEXT,
            UNIQUE(sport, name)
        );

        CREATE TABLE IF NOT EXISTS rankit_matches (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            sport           TEXT NOT NULL,
            competition_id  INTEGER REFERENCES rankit_competitions(id),
            season          TEXT NOT NULL,
            starts_at       TEXT NOT NULL,
            status          TEXT NOT NULL DEFAULT 'upcoming',
            home_team_id    INTEGER REFERENCES rankit_teams(id),
            away_team_id    INTEGER REFERENCES rankit_teams(id),
            home_score      INTEGER,
            away_score      INTEGER,
            broadcaster     TEXT,
            editorial       INTEGER NOT NULL DEFAULT 0,
            summary         TEXT,
            cover_variant   TEXT,
            provider        TEXT,
            provider_match_id TEXT,
            stage           TEXT,
            created_at      TEXT DEFAULT (datetime('now')),
            UNIQUE(competition_id, starts_at, home_team_id, away_team_id)
        );

        CREATE TABLE IF NOT EXISTS rankit_match_players (
            match_id    INTEGER REFERENCES rankit_matches(id) ON DELETE CASCADE,
            player_id   INTEGER REFERENCES rankit_players(id) ON DELETE CASCADE,
            team_id     INTEGER REFERENCES rankit_teams(id),
            starter     INTEGER NOT NULL DEFAULT 1,
            PRIMARY KEY(match_id, player_id)
        );

        CREATE TABLE IF NOT EXISTS rankit_diary_entries (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id       INTEGER REFERENCES users(id) ON DELETE CASCADE,
            match_id      INTEGER REFERENCES rankit_matches(id) ON DELETE CASCADE,
            watched_date  TEXT NOT NULL,
            rating        REAL CHECK(rating IS NULL OR (rating >= 0.5 AND rating <= 5.0)),
            review        TEXT,
            is_rewatch    INTEGER NOT NULL DEFAULT 0,
            visibility    TEXT NOT NULL DEFAULT 'public' CHECK(visibility IN ('public','followers','private')),
            classic       INTEGER NOT NULL DEFAULT 0,
            spoiler       INTEGER NOT NULL DEFAULT 0,
            created_at    TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS rankit_entry_tags (
            entry_id    INTEGER REFERENCES rankit_diary_entries(id) ON DELETE CASCADE,
            tag         TEXT NOT NULL,
            PRIMARY KEY(entry_id, tag)
        );

        CREATE TABLE IF NOT EXISTS rankit_potm_votes (
            user_id     INTEGER REFERENCES users(id) ON DELETE CASCADE,
            match_id    INTEGER REFERENCES rankit_matches(id) ON DELETE CASCADE,
            player_id   INTEGER REFERENCES rankit_players(id) ON DELETE CASCADE,
            updated_at  TEXT DEFAULT (datetime('now')),
            PRIMARY KEY(user_id, match_id)
        );

        CREATE TABLE IF NOT EXISTS rankit_respect_votes (
            user_id     INTEGER REFERENCES users(id) ON DELETE CASCADE,
            match_id    INTEGER REFERENCES rankit_matches(id) ON DELETE CASCADE,
            player_id   INTEGER REFERENCES rankit_players(id) ON DELETE CASCADE,
            created_at  TEXT DEFAULT (datetime('now')),
            PRIMARY KEY(user_id, match_id, player_id)
        );

        CREATE TABLE IF NOT EXISTS rankit_review_likes (
            user_id     INTEGER REFERENCES users(id) ON DELETE CASCADE,
            entry_id    INTEGER REFERENCES rankit_diary_entries(id) ON DELETE CASCADE,
            created_at  TEXT DEFAULT (datetime('now')),
            PRIMARY KEY(user_id, entry_id)
        );

        CREATE TABLE IF NOT EXISTS rankit_review_comments (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER REFERENCES users(id) ON DELETE CASCADE,
            entry_id    INTEGER REFERENCES rankit_diary_entries(id) ON DELETE CASCADE,
            content     TEXT NOT NULL,
            created_at  TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS rankit_follows (
            user_id      INTEGER REFERENCES users(id) ON DELETE CASCADE,
            target_type  TEXT NOT NULL CHECK(target_type IN ('user','team','player','competition')),
            target_id    INTEGER NOT NULL,
            notify       INTEGER NOT NULL DEFAULT 0,
            created_at   TEXT DEFAULT (datetime('now')),
            PRIMARY KEY(user_id, target_type, target_id)
        );

        CREATE TABLE IF NOT EXISTS rankit_lists (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER REFERENCES users(id) ON DELETE CASCADE,
            title       TEXT NOT NULL,
            description TEXT,
            ranked      INTEGER NOT NULL DEFAULT 0,
            visibility  TEXT NOT NULL DEFAULT 'public',
            created_at  TEXT DEFAULT (datetime('now')),
            updated_at  TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS rankit_list_items (
            list_id     INTEGER REFERENCES rankit_lists(id) ON DELETE CASCADE,
            match_id    INTEGER REFERENCES rankit_matches(id) ON DELETE CASCADE,
            position    INTEGER NOT NULL,
            note        TEXT,
            PRIMARY KEY(list_id, match_id),
            UNIQUE(list_id, position)
        );

        CREATE TABLE IF NOT EXISTS rankit_watchlist (
            user_id     INTEGER REFERENCES users(id) ON DELETE CASCADE,
            match_id    INTEGER REFERENCES rankit_matches(id) ON DELETE CASCADE,
            created_at  TEXT DEFAULT (datetime('now')),
            PRIMARY KEY(user_id, match_id)
        );

        CREATE TABLE IF NOT EXISTS rankit_favorites (
            user_id      INTEGER REFERENCES users(id) ON DELETE CASCADE,
            target_type  TEXT NOT NULL CHECK(target_type IN ('match','team','player','competition')),
            target_id    INTEGER NOT NULL,
            created_at   TEXT DEFAULT (datetime('now')),
            PRIMARY KEY(user_id, target_type, target_id)
        );

        CREATE TABLE IF NOT EXISTS rankit_watchalong_messages (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            match_id    INTEGER REFERENCES rankit_matches(id) ON DELETE CASCADE,
            user_id     INTEGER REFERENCES users(id) ON DELETE CASCADE,
            room        TEXT NOT NULL DEFAULT 'community',
            content     TEXT NOT NULL,
            created_at  TEXT DEFAULT (datetime('now'))
        );

        -- ── Yayıncı katmanı (TASLAK) ────────────────────────────────────────
        -- "Bu maçı bende hangi kanaldan izlerim?" — İLK KAPSAM: GB, US, TR.
        --
        -- İKİ KATMAN, bilinçli. Maç başına elle kayıt girmek 3000 maç × 3 ülke
        -- demek, kimse sürdüremez. Bu yüzden turnuva+ülke düzeyinde bir KURAL
        -- ("Premier League, GB, Sky Sports") ve onu ezen maç başına KESİN kayıt
        -- var. Ayrımı gizlemiyoruz: kural 'typical', maç kaydı 'confirmed'
        -- olarak işaretleniyor ve arayüz ikisini aynı dille sunmamalı —
        -- yanlış kanal göstermek, hiç göstermemekten kötü.
        --
        -- Hiçbiri yoksa cevap BOŞ. Tahmin üretmiyoruz.
        CREATE TABLE IF NOT EXISTS rankit_broadcasters (
            id       INTEGER PRIMARY KEY AUTOINCREMENT,
            country  TEXT NOT NULL,              -- ISO 3166-1 alpha-2: GB, US, TR
            name     TEXT NOT NULL,              -- "Sky Sports", "beIN SPORTS"
            kind     TEXT NOT NULL DEFAULT 'tv'  -- tv | streaming
                     CHECK(kind IN ('tv','streaming')),
            url      TEXT,
            UNIQUE(country, name)
        );

        -- Turnuva+ülke varsayılanı. Aynı turnuvada birden fazla yayıncı olabilir
        -- (GB'de Premier League hem Sky hem TNT), o yüzden satır başına bir
        -- yayıncı ve UNIQUE üçlü.
        CREATE TABLE IF NOT EXISTS rankit_broadcast_rules (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            competition_id INTEGER NOT NULL REFERENCES rankit_competitions(id) ON DELETE CASCADE,
            country        TEXT NOT NULL,
            broadcaster_id INTEGER NOT NULL REFERENCES rankit_broadcasters(id) ON DELETE CASCADE,
            note           TEXT,                 -- "seçili maçlar" gibi kısıt
            updated_by     INTEGER REFERENCES users(id) ON DELETE SET NULL,
            updated_at     TEXT DEFAULT (datetime('now')),
            UNIQUE(competition_id, country, broadcaster_id)
        );

        -- Maç başına kesin kayıt. Kuralı EZER.
        CREATE TABLE IF NOT EXISTS rankit_broadcasts (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            match_id       INTEGER NOT NULL REFERENCES rankit_matches(id) ON DELETE CASCADE,
            country        TEXT NOT NULL,
            broadcaster_id INTEGER NOT NULL REFERENCES rankit_broadcasters(id) ON DELETE CASCADE,
            -- Nereden geldiği ve NE ZAMAN doğrulandığı: yayın hakları sezon
            -- içinde değişiyor, tarihsiz bir kayıt bir süre sonra yalan olur.
            source         TEXT NOT NULL DEFAULT 'editorial'
                           CHECK(source IN ('editorial','provider')),
            verified_at    TEXT,
            updated_by     INTEGER REFERENCES users(id) ON DELETE SET NULL,
            updated_at     TEXT DEFAULT (datetime('now')),
            UNIQUE(match_id, country, broadcaster_id)
        );

        -- RankIt Android yayinlari. Dagitim su an sideload: derleme tek
        -- makinede birikiyordu (8 APK, kayit yok, sagalama yok, "guncel olan
        -- hangisi" sorusunun cevabi yok). Dosya Railway volume'unda durur,
        -- burada yalnizca kaydi tutulur.
        -- version_code Android'in tamsayisi: guncelleme icin artmak ZORUNDA,
        -- o yuzden benzersiz.
        -- Katalog senkronizasyon gunlugu. Sync elle calistirilan bir script'ti
        -- ve zamanlanmis hale gelince tek soru onemli oluyor: "en son ne zaman
        -- basariyla calisti ve kac mac guncellendi?" Bunu disaridan gormenin
        -- hicbir yolu yoktu; sessizce bozulan bir job ile hic kurulmamis bir
        -- job ayirt edilemiyordu. Her calisma -- basarili ya da degil -- buraya
        -- bir satir birakir; /api/rankit/sync-health bunu okur.
        CREATE TABLE IF NOT EXISTS rankit_sync_runs (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            provider     TEXT NOT NULL,          -- nba | euroleague | football
            season       TEXT NOT NULL,
            ok           INTEGER NOT NULL,       -- 0/1
            matches      INTEGER NOT NULL DEFAULT 0,
            players      INTEGER NOT NULL DEFAULT 0,
            links        INTEGER NOT NULL DEFAULT 0,
            pruned       INTEGER NOT NULL DEFAULT 0,
            stale        INTEGER NOT NULL DEFAULT 0,   -- saglayici bos dondu, cache kullanildi
            error        TEXT NOT NULL DEFAULT '',
            duration_ms  INTEGER NOT NULL DEFAULT 0,
            created_at   TEXT DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS idx_rankit_sync_runs_lookup
            ON rankit_sync_runs(provider, created_at DESC);

        CREATE TABLE IF NOT EXISTS rankit_app_releases (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            version_name  TEXT NOT NULL,
            version_code  INTEGER NOT NULL UNIQUE,
            channel       TEXT NOT NULL DEFAULT 'alpha',
            notes         TEXT NOT NULL DEFAULT '',
            file_name     TEXT NOT NULL,
            size_bytes    INTEGER NOT NULL,
            sha256        TEXT NOT NULL,
            uploaded_by   INTEGER REFERENCES users(id) ON DELETE SET NULL,
            created_at    TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS mobile_auth_codes (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            code_hash   TEXT UNIQUE NOT NULL,
            user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            expires_at  TEXT NOT NULL,
            used_at     TEXT,
            created_at  TEXT DEFAULT (datetime('now'))
        );

        -- Eşlik (companion) uygulama belgeleri: hesaba bağlı, hesap silinince CASCADE ile gider (api/companion.py)
        CREATE TABLE IF NOT EXISTS companion_docs (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            app         TEXT NOT NULL,
            doc_id      TEXT NOT NULL,
            rev         INTEGER NOT NULL DEFAULT 1,
            body        TEXT,
            size        INTEGER NOT NULL DEFAULT 0,
            deleted     INTEGER NOT NULL DEFAULT 0,
            deleted_at  TEXT,
            seq         INTEGER NOT NULL DEFAULT 0,
            updated_at  TEXT DEFAULT (datetime('now')),
            UNIQUE(user_id, app, doc_id)
        );
        CREATE INDEX IF NOT EXISTS idx_companion_docs_seq ON companion_docs(user_id, app, seq);

        -- Hesap+uygulama başına HİÇ GERİ GİTMEYEN sayaç (rev ve seq buradan verilir); purged_through = silme izi temizliğiyle kaybolan en yüksek seq.
        CREATE TABLE IF NOT EXISTS companion_counters (
            user_id        INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            app            TEXT NOT NULL,
            counter        INTEGER NOT NULL DEFAULT 0,
            purged_through INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (user_id, app)
        );

        -- Eşlik uygulamaları için yenileme anahtarı: yalnız SHA-256 özeti; kullanılınca döner (aile = zincir); ikinci kullanım aileyi iptal eder.
        CREATE TABLE IF NOT EXISTS companion_refresh_tokens (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id           INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            app               TEXT NOT NULL,
            family            TEXT NOT NULL,
            token_hash        TEXT UNIQUE NOT NULL,
            tv                INTEGER NOT NULL DEFAULT 0,
            expires_at        TEXT NOT NULL,
            family_expires_at TEXT NOT NULL,
            used_at           TEXT,
            revoked           INTEGER NOT NULL DEFAULT 0,
            created_at        TEXT DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS idx_companion_refresh_family ON companion_refresh_tokens(family);
        CREATE INDEX IF NOT EXISTS idx_companion_refresh_user ON companion_refresh_tokens(user_id, app);

        -- Eşlik uygulamasındaki kişi: dış sunucuya yalnız rastgele kimlik (pid) verilir; adult_at = 18 yaş onayının zamanı. Hesap silinince CASCADE.
        CREATE TABLE IF NOT EXISTS companion_people (
            user_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            app       TEXT NOT NULL,
            pid       TEXT UNIQUE NOT NULL,
            adult_at  TEXT,
            PRIMARY KEY (user_id, app)
        );
        -- Tek kullanımlık giriş kartı (2 dk): uygulama alır, eşlik sunucusu siteye doğrulatır. Yalnız SHA-256 özeti.
        CREATE TABLE IF NOT EXISTS companion_passes (
            pass_hash  TEXT PRIMARY KEY,
            user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            app        TEXT NOT NULL,
            expires_at TEXT NOT NULL
        );

        -- Eşlik uygulamalarında Google Play aboneliği (api/billing.py). Hesap silinince bağ kalkar, satın alma satırı kalır (abonelik Google'da sürer).
        CREATE TABLE IF NOT EXISTS billing_purchases (
            token_hash   TEXT PRIMARY KEY,
            token        TEXT NOT NULL,
            app          TEXT NOT NULL,
            product_id   TEXT NOT NULL,
            base_plan_id TEXT,
            offer_id     TEXT,
            plan         TEXT NOT NULL,
            user_id      INTEGER REFERENCES users(id) ON DELETE SET NULL,
            state        TEXT NOT NULL,
            until        INTEGER NOT NULL DEFAULT 0,
            renews       INTEGER NOT NULL DEFAULT 0,
            acknowledged INTEGER NOT NULL DEFAULT 0,
            voided       INTEGER NOT NULL DEFAULT 0,
            is_test      INTEGER NOT NULL DEFAULT 0,
            replaced_by  TEXT,
            checked_at   INTEGER NOT NULL,
            created_at   INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_billing_purchases_user ON billing_purchases(user_id);
        CREATE INDEX IF NOT EXISTS idx_billing_purchases_until ON billing_purchases(until);
        CREATE TABLE IF NOT EXISTS billing_installs (
            token_hash   TEXT NOT NULL,
            install_hash TEXT NOT NULL,
            seen_at      INTEGER NOT NULL,
            PRIMARY KEY (token_hash, install_hash)
        );
        CREATE TABLE IF NOT EXISTS billing_events (
            message_id TEXT PRIMARY KEY,
            type       TEXT,
            token_hash TEXT,
            at         INTEGER NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_rankit_matches_start ON rankit_matches(starts_at);
        CREATE INDEX IF NOT EXISTS idx_rankit_matches_comp_status_start
            ON rankit_matches(competition_id,status,starts_at);
        CREATE INDEX IF NOT EXISTS idx_rankit_matches_provider_status_start
            ON rankit_matches(provider,status,starts_at);
        CREATE INDEX IF NOT EXISTS idx_rankit_diary_user ON rankit_diary_entries(user_id, watched_date DESC);
        CREATE INDEX IF NOT EXISTS idx_rankit_diary_match ON rankit_diary_entries(match_id);
        -- ── Doğrulanmış maç kadrosu ──────────────────────────────────────────
        -- rankit_match_players SEZON kadrosunu tutuyor (243k satırın hepsinde
        -- starter=1, yani o bayrak anlamsız). Bunlar AYRI: sağlayıcının o maça
        -- özel açıkladığı 11 + yedekler, diziliş ve teknik direktörle birlikte.
        -- Ayrı durmalarının sebebi arayüzün "sezon kadrosu mu, gerçek 11 mi"
        -- sorusunu dürüstçe cevaplayabilmesi — kullanıcının şikayeti buydu.
        CREATE TABLE IF NOT EXISTS rankit_match_lineups (
            match_id     INTEGER NOT NULL REFERENCES rankit_matches(id) ON DELETE CASCADE,
            team_id      INTEGER NOT NULL REFERENCES rankit_teams(id) ON DELETE CASCADE,
            side         TEXT NOT NULL CHECK(side IN ('home','away')),
            formation    TEXT,                 -- "4-2-3-1"
            coach_name   TEXT,
            source       TEXT NOT NULL DEFAULT 'provider',
            confirmed_at TEXT,                 -- ne zaman doğrulandı: kadro maç
                                               -- saatine kadar değişebilir
            PRIMARY KEY (match_id, team_id)
        );

        CREATE TABLE IF NOT EXISTS rankit_match_lineup_players (
            id                 INTEGER PRIMARY KEY AUTOINCREMENT,
            match_id           INTEGER NOT NULL REFERENCES rankit_matches(id) ON DELETE CASCADE,
            team_id            INTEGER NOT NULL REFERENCES rankit_teams(id) ON DELETE CASCADE,
            provider_player_id INTEGER,
            name               TEXT NOT NULL,
            shirt_no           INTEGER,
            role               TEXT NOT NULL CHECK(role IN ('start','bench')),
            -- Diziliş sırası: FotMob 11'i formasyon düzeninde veriyor (0=kaleci),
            -- yani sıra bilgi taşıyor, korunuyor.
            ord                INTEGER NOT NULL DEFAULT 0,
            UNIQUE(match_id, team_id, role, ord)
        );

        -- ── Rank: kazanilmis konum (HANDOFF §7.1) ────────────────────────────
        -- DEFTER, toplam degil. Her odul bir satir; kullanicinin puani her zaman
        -- SUM() ile turetilir. Sebep: §7.1 "puan mac basina BIR KEZ odenir,
        -- kayit silinirse geri alinir" diyor. Tek bir toplam sutunu bunu
        -- denetlenebilir kilmiyor -- yanlis giden bir odulu geri almak icin
        -- hangi odulun ne zaman verildigini bilmek gerekiyor.
        --
        -- UNIQUE(user, kind, subject) idempotensi ZORLAR: puani duzenlemek
        -- ikinci kez odeme yapamaz, cunku ayni satir iki kez yazilamaz.
        CREATE TABLE IF NOT EXISTS rankit_points (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            kind         TEXT NOT NULL,
            points       INTEGER NOT NULL,
            subject_type TEXT NOT NULL,
            subject_id   INTEGER NOT NULL,
            variant      TEXT NOT NULL DEFAULT 'A',
            created_at   TEXT DEFAULT (datetime('now')),
            UNIQUE(user_id, kind, subject_type, subject_id)
        );

        -- Puan degerleri KODDA SABIT DEGIL: sahibi "uygun puani A/B testing ile
        -- belirleriz" dedi. Kol basina bir satir; kullanici id'sinden deterministik
        -- olarak kola atanir, yani ayni kullanici hep ayni kolu gorur.
        CREATE TABLE IF NOT EXISTS rankit_point_rules (
            kind    TEXT NOT NULL,
            variant TEXT NOT NULL DEFAULT 'A',
            points  INTEGER NOT NULL,
            note    TEXT,
            PRIMARY KEY (kind, variant)
        );

        -- Companion varliği (§7.1'in en yuksek tek odulu, o yuzden istismara
        -- en acik olani). Sahibin kurali: futbolda 45 dakika, baskette iki
        -- ceyrek. Sure BIRIKIR; esik gecilince bir kez odenir.
        CREATE TABLE IF NOT EXISTS rankit_companion_presence (
            user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            match_id   INTEGER NOT NULL REFERENCES rankit_matches(id) ON DELETE CASCADE,
            seconds    INTEGER NOT NULL DEFAULT 0,
            awarded_at TEXT,
            updated_at TEXT DEFAULT (datetime('now')),
            PRIMARY KEY (user_id, match_id)
        );

        -- ── Companion: canli nabiz (ekran 5b "CROWD PULSE") ──────────────────
        -- Bu SAGLAYICININ momentum verisi DEGIL. Sahibin tanimi: "companion
        -- uzerindeki pulse mac canliyken verilen spektrum" — yani izleyenlerin
        -- o an verdigi COLD..HOT okumasi. FotMob'un momentum'u ayri bir sey
        -- ve karistirilirsa "kalabaligin nabzi" saglayicinin istatistigine
        -- donusur.
        --
        -- Her ORNEK saklanir, kullanici basina tek satir degil: 73'te verilen
        -- okuma 30'un ortalamasina girmemeli, yoksa zaman cizelgesi duzlesir.
        CREATE TABLE IF NOT EXISTS rankit_pulse_reads (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            match_id   INTEGER NOT NULL REFERENCES rankit_matches(id) ON DELETE CASCADE,
            user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            value      REAL NOT NULL,      -- 0..5, ısı rampasıyla ayni olcek
            minute     INTEGER NOT NULL,   -- mac dakikasi
            created_at TEXT DEFAULT (datetime('now'))
        );

        -- Anlar (ekran 5b "MOMENTS"). Saglayicidan geliyor; kadro icin zaten
        -- cagrilan matchDetails ayni yanitta tasiyor, ek istek yok.
        CREATE TABLE IF NOT EXISTS rankit_moments (
            id       INTEGER PRIMARY KEY AUTOINCREMENT,
            match_id INTEGER NOT NULL REFERENCES rankit_matches(id) ON DELETE CASCADE,
            minute   INTEGER NOT NULL,
            kind     TEXT NOT NULL,        -- goal | card | own_goal
            label    TEXT NOT NULL,
            detail   TEXT,
            UNIQUE(match_id, minute, kind, label)
        );

        -- "148 marked this" — bir ani isaretleyenler.
        CREATE TABLE IF NOT EXISTS rankit_moment_marks (
            moment_id INTEGER NOT NULL REFERENCES rankit_moments(id) ON DELETE CASCADE,
            user_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            PRIMARY KEY (moment_id, user_id)
        );

        -- Yanitlara respect (§6.1: "Respect replaces likes"). Incelemenin
        -- kendi respect'i rankit_review_likes'ta; yanitlarinki ayri, cunku
        -- ikisi ayri nesne ve §7.1'in 50 puanlik tavani yalnizca INCELEME
        -- icin gecerli.
        CREATE TABLE IF NOT EXISTS rankit_comment_respect (
            comment_id INTEGER NOT NULL REFERENCES rankit_review_comments(id) ON DELETE CASCADE,
            user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            PRIMARY KEY (comment_id, user_id)
        );

        -- Sezon siralamalari (ekran 3d). Bunlar BIZIM verimiz DEGIL: saglayicinin
        -- yayimladigi lig cetveli. rankit_match_players sezon kadrosu, oradan
        -- gol/asist cikmiyor; rankit_moments'ta gol var ama yalnizca olay
        -- yoklamasi yapilmis maclar icin ve oyuncuya bagli degil, isim olarak.
        -- Bu yuzden ayri bir tablo: cetvel dogrudan kaynaktan aliniyor.
        --
        -- Tazeleme SIL-VE-YAZ: bir oyuncu ilk 40'tan dusebilir ve UPSERT onu
        -- listede birakirdi.
        CREATE TABLE IF NOT EXISTS rankit_player_stats (
            competition_id     INTEGER NOT NULL REFERENCES rankit_competitions(id) ON DELETE CASCADE,
            season             TEXT NOT NULL,
            stat               TEXT NOT NULL,   -- goals | assists | minutes
            rank               INTEGER NOT NULL,
            name               TEXT NOT NULL,
            provider_player_id INTEGER,
            team_name          TEXT,
            team_id            INTEGER REFERENCES rankit_teams(id) ON DELETE SET NULL,
            position           TEXT,
            value              REAL NOT NULL,
            matches            INTEGER,
            minutes            INTEGER,
            updated_at         TEXT DEFAULT (datetime('now')),
            PRIMARY KEY (competition_id, season, stat, name)
        );

        -- Bildirimler (ekran 3f). Burada YALNIZCA OLAYLAR duruyor: biri
        -- respect verdi, biri yanitladi, biri takip etti. DURUMLAR (bu gece
        -- puanlanmamis sicak mac, bir mac kala kapanacak koleksiyon)
        -- yazilmiyor, okuma aninda turetiliyor -- cunku dogruluklari zamana
        -- bagli: "gece yarisindan once puanla" yarin yalan olur.
        --
        -- Metin de yazilmiyor, yalnizca REFERANS. Cumleyi arayuz kuruyor;
        -- kayitli ingilizce cumleler ifadeyi dondurur ve veri degisince
        -- (kulup adi, puan) sessizce eskir.
        CREATE TABLE IF NOT EXISTS rankit_notifications (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            kind       TEXT NOT NULL,   -- respect|reply|classic|follow|broadcast
            actor_id   INTEGER REFERENCES users(id) ON DELETE CASCADE,
            match_id   INTEGER REFERENCES rankit_matches(id) ON DELETE CASCADE,
            entry_id   INTEGER REFERENCES rankit_diary_entries(id) ON DELETE CASCADE,
            list_id    INTEGER REFERENCES rankit_lists(id) ON DELETE CASCADE,
            detail     TEXT,            -- yayinci adi gibi tek parca veri
            created_at TEXT DEFAULT (datetime('now')),
            read_at    TEXT
        );

        -- Ayni olay iki kez bildirilmez: respect geri alinip tekrar verilirse
        -- yeni bir satir dogmamali.
        --
        -- Sutun UNIQUE'i BU ISI YAPMIYOR: SQLite'ta NULL'lar birbirinden
        -- FARKLI sayilir, ve bir respect bildiriminin match_id/list_id'si
        -- NULL. Iki ayni satir sorunsuz giriyordu (test yakaladi). COALESCE'li
        -- ifade indeksi NULL'lari tek bir degere indiriyor.
        CREATE UNIQUE INDEX IF NOT EXISTS idx_rankit_notify_once ON rankit_notifications(
            user_id, kind, COALESCE(actor_id,-1), COALESCE(entry_id,-1),
            COALESCE(match_id,-1), COALESCE(list_id,-1));
        -- Hesaba bagli ayarlar (ekran 3g). Burada YALNIZCA sunucunun
        -- davrandigi ayarlar duruyor. Cihaza bagli olanlar (skor gizleme,
        -- hareket azaltma, yayin ulkesi) localStorage'da kaliyor ve orada
        -- kalmalari kasitli: ayni hesapla telefonda skorlari gizleyip webde
        -- gostermek mesru bir istek (bkz. rankitPrefs.js).
        --
        -- Anahtar/deger, sabit sutunlar degil: her yeni ayar bir migration
        -- getirseydi 3g'yi genisletmek pahali olurdu.
        CREATE TABLE IF NOT EXISTS rankit_user_settings (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            key     TEXT NOT NULL,
            value   TEXT NOT NULL,
            PRIMARY KEY (user_id, key)
        );

        -- Listeye respect (ekran 3h). Tasarim burada kalp ve isi rengi ciziyor;
        -- ikisi de kendi kurallarini ciğniyor: §6.1 "Respect replaces likes"
        -- ve §1 "isi asla bir CTA degil". Bir liste de bir GORUS -- fiil
        -- respect, kontrol RankIt elmasi. Inceleme respect'inin tablosuyla
        -- ayni sekil.
        -- Listeyi kaydetmek (3h "38 saved"). rankit_follows DEGIL: onun CHECK
        -- kisiti hedefi user/team/player/competition ile sinirliyor ve SQLite
        -- CHECK'i ALTER edemiyor -- gercek takipleri tasiyan tabloyu yeniden
        -- kurmak yerine ayri tablo.
        CREATE TABLE IF NOT EXISTS rankit_list_saves (
            list_id    INTEGER NOT NULL REFERENCES rankit_lists(id) ON DELETE CASCADE,
            user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_at TEXT DEFAULT (datetime('now')),
            PRIMARY KEY (list_id, user_id)
        );

        CREATE TABLE IF NOT EXISTS rankit_list_respect (
            list_id    INTEGER NOT NULL REFERENCES rankit_lists(id) ON DELETE CASCADE,
            user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_at TEXT DEFAULT (datetime('now')),
            PRIMARY KEY (list_id, user_id)
        );

        -- The Hunt (2m / 2n): koleksiyonlar URUNUN (§24), listeler kullanicinin.
        -- curated: sahibin admin ucundan kurdugu secki (maclar elle,
        -- declared_total tarihi aciklanmamis fiksturu de sayar). club_season /
        -- classics_year: veriden kurulan kural koleksiyonlari, satir yalnizca
        -- kimlik icin (uyeleri sorgudan). Bkz. api/rankit_hunt.py.
        CREATE TABLE IF NOT EXISTS rankit_collections (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            kind           TEXT NOT NULL CHECK(kind IN ('curated','club_season','classics_year')),
            title          TEXT,
            subtitle       TEXT,
            sport          TEXT,
            season         TEXT,
            competition_id INTEGER REFERENCES rankit_competitions(id) ON DELETE CASCADE,
            team_id        INTEGER REFERENCES rankit_teams(id) ON DELETE CASCADE,
            year           INTEGER,
            declared_total INTEGER,
            opens_note     TEXT,
            reward         TEXT,
            active         INTEGER NOT NULL DEFAULT 1,
            updated_by     INTEGER REFERENCES users(id) ON DELETE SET NULL,
            created_at     TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS rankit_collection_items (
            collection_id INTEGER NOT NULL REFERENCES rankit_collections(id) ON DELETE CASCADE,
            match_id      INTEGER NOT NULL REFERENCES rankit_matches(id) ON DELETE CASCADE,
            PRIMARY KEY (collection_id, match_id)
        );

        CREATE UNIQUE INDEX IF NOT EXISTS idx_rankit_collection_club
            ON rankit_collections(competition_id, team_id) WHERE kind='club_season';
        CREATE UNIQUE INDEX IF NOT EXISTS idx_rankit_collection_year
            ON rankit_collections(year) WHERE kind='classics_year';
        CREATE INDEX IF NOT EXISTS idx_rankit_collection_match ON rankit_collection_items(match_id);

        -- "@mara closed a collection" (7a / 2q): bir kullanicinin bir
        -- koleksiyonu tamamladigi an. Puan kaldirilip koleksiyon eksik kalirsa
        -- satir silinir (bkz. rankit_hunt.sync_completions).
        CREATE TABLE IF NOT EXISTS rankit_collection_completions (
            user_id       INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            collection_id INTEGER NOT NULL REFERENCES rankit_collections(id) ON DELETE CASCADE,
            completed_at  TEXT DEFAULT (datetime('now')),
            PRIMARY KEY (user_id, collection_id)
        );

        CREATE INDEX IF NOT EXISTS idx_rankit_notify ON rankit_notifications(user_id, read_at, created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_rankit_player_stats ON rankit_player_stats(competition_id, season, stat, rank);
        CREATE INDEX IF NOT EXISTS idx_rankit_comments_entry ON rankit_review_comments(entry_id, created_at);
        CREATE INDEX IF NOT EXISTS idx_rankit_watchalong_match ON rankit_watchalong_messages(match_id, room, id);
        CREATE INDEX IF NOT EXISTS idx_mobile_auth_code ON mobile_auth_codes(code_hash, expires_at);
        CREATE INDEX IF NOT EXISTS idx_rankit_release_code ON rankit_app_releases(version_code DESC);
        CREATE INDEX IF NOT EXISTS idx_rankit_bcast_match ON rankit_broadcasts(match_id, country);
        CREATE INDEX IF NOT EXISTS idx_rankit_bcast_rule ON rankit_broadcast_rules(competition_id, country);
        CREATE INDEX IF NOT EXISTS idx_rankit_lineup_match ON rankit_match_lineup_players(match_id, team_id, role, ord);
        CREATE INDEX IF NOT EXISTS idx_rankit_points_user ON rankit_points(user_id, created_at);
        CREATE INDEX IF NOT EXISTS idx_rankit_pulse ON rankit_pulse_reads(match_id, minute);
        CREATE INDEX IF NOT EXISTS idx_rankit_team_logo ON rankit_team_logos(team_id);
        """)
        # Puan kollarini tohumla. INSERT OR IGNORE, yani A/B testi sirasinda
        # elle degistirilmis bir deger her acilista geri alinmaz.
        from .rankit_rank import seed_rules
        seed_rules(conn)
        # Deal or Dunk misafir günlük tek oturum: imzalı çerez kimliği (guest_id) + IP özeti (ip_hash, ham IP saklanmaz).
        for col in ("guest_id", "ip_hash"):
            try:
                conn.execute(f"ALTER TABLE deal_sessions ADD COLUMN {col} TEXT")
            except Exception:
                pass
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_deal_daily_guest ON deal_sessions(guest_id, game, key) WHERE mode = 'daily' AND guest_id IS NOT NULL")
        conn.execute("CREATE INDEX IF NOT EXISTS ix_deal_daily_ip ON deal_sessions(ip_hash, game, key)")
        # RankIt katalog senkronizasyonu: dis veri kaynagindaki mac kimligi
        # tekrar calistirmalarda ayni maci gunceller, kopya uretmez.
        # events_polled_at: canli olay yoklamasinda SIRA icin. En eski
        # yoklanan once gelir, boylece cok sayida canli macta hicbiri ac
        # kalmaz (bkz. rankit_live_sync.refresh_live_events).
        for col, dfn in [("provider", "TEXT"), ("provider_match_id", "TEXT"),
                         ("events_polled_at", "TEXT"), ("live_minute", "TEXT")]:
            try:
                conn.execute(f"ALTER TABLE rankit_matches ADD COLUMN {col} {dfn}")
            except Exception:
                pass
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_rankit_provider_match ON rankit_matches(provider, provider_match_id)")
        # 2f "result + events": golun / kartin hangi takima ait oldugu. Eski
        # satirlarda NULL; bir sonraki yoklamada saglayicinin isHome'uyla dolar.
        try:
            conn.execute("ALTER TABLE rankit_moments ADD COLUMN side TEXT")
        except Exception:
            pass
        # Fantasy Assistant paylasilan lig: davet kodu + takim guncelleme izi (idempotent ALTER).
        for tbl, col, dfn in [("fa_leagues", "invite_code", "TEXT"), ("fa_teams", "updated_by", "INTEGER"),
                              ("fa_teams", "updated_at", "TEXT")]:
            try:
                conn.execute(f"ALTER TABLE {tbl} ADD COLUMN {col} {dfn}")
            except Exception:
                pass
        for tbl, col, dfn in [("fa_leagues", "yahoo_league_key", "TEXT"), ("fa_leagues", "yahoo_user_id", "INTEGER"),
                              ("fa_leagues", "yahoo_synced_at", "TEXT"), ("fa_leagues", "yahoo_settings", "TEXT"), ("fa_teams", "yahoo_team_key", "TEXT")]:
            try:
                conn.execute(f"ALTER TABLE {tbl} ADD COLUMN {col} {dfn}")
            except Exception:
                pass
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_yahoo_guid ON yahoo_connections(guid) WHERE guid IS NOT NULL")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_fa_yahoo ON fa_leagues(yahoo_user_id, yahoo_league_key) WHERE yahoo_user_id IS NOT NULL AND yahoo_league_key IS NOT NULL")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_fa_invite ON fa_leagues(invite_code) WHERE invite_code IS NOT NULL")
        # Eski tek-kullanicili ligler: sahibi owner uyeligine, is_mine takimi my_team_id'ye. Yalniz uyeligi OLMAYAN
        # ligler icin (INSERT ... WHERE NOT EXISTS) -> tekrar calistirmada kullanicinin sonraki secimini ezmez.
        conn.execute("""INSERT INTO fa_league_members (league_id, user_id, role, my_team_id)
            SELECT l.id, l.user_id, 'owner',
                   (SELECT t.id FROM fa_teams t WHERE t.league_id = l.id AND t.is_mine = 1 ORDER BY t.id LIMIT 1)
            FROM fa_leagues l
            WHERE NOT EXISTS (SELECT 1 FROM fa_league_members m WHERE m.league_id = l.id AND m.user_id = l.user_id)""")
        # Beklenen isi (2h/16c): izleme listesine ekleyenin "bunu ne kadar
        # istiyorsun" okumasi, 1-5 isi basamagi. NULL = okuma vermedi; listede
        # olmak tek basina okuma degil. Bkz. rankit.set_appetite. Ekleme
        # idempotent: sutun varsa ALTER sessizce atlanir.
        try:
            conn.execute("ALTER TABLE rankit_watchlist ADD COLUMN appetite INTEGER")
        except Exception:
            pass
        # Kart basina toplam (izleyen/okuma) mac uzerinden sayiliyor; birincil
        # anahtar (user_id, match_id) bu sorguya yaramaz.
        conn.execute("CREATE INDEX IF NOT EXISTS idx_rankit_watchlist_match ON rankit_watchlist(match_id)")
        # Uydurma kulup renklerini yeni palete tasi (sahibin karari, 2026-09-21).
        # Katalog senkronu yalnizca guncel sezonu taradigi icin, yalniz gecen
        # sezonda kalan kulupler (kume dusenler) eski -- bazilari altin --
        # rengini koruyordu. YALNIZCA rengi eski hash paletinin o ada verdigi
        # renk olan takimlar: gercek renkler (NBA_COLORS, elle girilenler)
        # eslesmez, dokunulmaz. Idempotent: tasindiktan sonra eslesme kalmaz.
        # Puanlamanin ANI ve istemcinin kayit kimligi. rated_at: yildiz ilk
        # verildiginde yazilir, kaldirilinca NULL; seri buna bakar (bkz.
        # rankit_rank.streak_for). Eski satirlara dokunulmaz -- NULL iken seri
        # onceki gibi created_at'i kullanir, kimsenin serisi degismez.
        # client_entry_id: cevrimdisi kuyrugun tekrar gonderdigi kayit ikinci
        # satir dogurmasin (HANDOFF §4.10). Kullanici basina tekil.
        # skin: kaydin koleksiyon kartini ve paylasim gorselini boyayan skin
        # (BUILD §4.2); NULL = Default.
        for col in ("rated_at", "client_entry_id", "skin"):
            try:
                conn.execute(f"ALTER TABLE rankit_diary_entries ADD COLUMN {col} TEXT")
            except Exception:
                pass
        conn.execute("""CREATE UNIQUE INDEX IF NOT EXISTS idx_rankit_diary_client
            ON rankit_diary_entries(user_id, client_entry_id) WHERE client_entry_id IS NOT NULL""")
        # Kadro satirlari (15d / 15b): oyuncu kimligi (POTM/respect oyu),
        # mevki, oyuna giris/cikis dakikasi, kimin yerine girdigi. Eski
        # satirlarda NULL; bir sonraki kadro yenilemesinde dolar.
        for col, dfn in [("player_id", "INTEGER"), ("position", "TEXT"),
                         ("position_code", "INTEGER"), ("sub_in", "INTEGER"),
                         ("sub_out", "INTEGER"), ("replaced", "TEXT")]:
            try:
                conn.execute(f"ALTER TABLE rankit_match_lineup_players ADD COLUMN {col} {dfn}")
            except Exception:
                pass
        from .rankit_colors import club_color, legacy_club_color
        for team_id, team_name, team_color in conn.execute(
                "SELECT id,name,color FROM rankit_teams").fetchall():
            if team_color and team_color.upper() == legacy_club_color(team_name):
                conn.execute("UPDATE rankit_teams SET color=? WHERE id=?",
                             (club_color(team_name), team_id))
        # Eski crest_url verisini yeni bağımsız logo tablosuna bir kez taşı.
        conn.execute("""INSERT OR IGNORE INTO rankit_team_logos(team_id,logo_url,source)
            SELECT id,crest_url,'legacy' FROM rankit_teams
            WHERE crest_url IS NOT NULL AND trim(crest_url)<>''""")
        # Migration: add columns to existing DBs that predate these fields
        # §6.1: bir yanit BIR KISIYE yoneliktir ve o handle yaziyla degil
        # yanit EYLEMIYLE uretilir. Yuvalama tek seviye, o yuzden agac
        # degil duz liste + "kime" sutunu.
        # client_id: istemcinin yanita verdigi kimlik -- sonucu belirsiz bir
        # gonderimin tekrari ikinci yanit dogurmasin (§5.4, HANDOFF §4.10).
        for col, dfn in [("reply_to_user_id", "INTEGER"), ("client_id", "TEXT")]:
            try:
                conn.execute(f"ALTER TABLE rankit_review_comments ADD COLUMN {col} {dfn}")
            except Exception:
                pass
        conn.execute("""CREATE UNIQUE INDEX IF NOT EXISTS idx_rankit_comment_client
            ON rankit_review_comments(user_id, client_id) WHERE client_id IS NOT NULL""")
        # SIRA ONEMLI: bu doldurma ALTER'DAN SONRA. Once yazilmisti ve TEMIZ
        # bir veritabaninda init_db "no such column: reply_to_user_id" ile
        # patliyordu -- gelistirme veritabaninda sutun zaten vardi, o yuzden
        # gorunmedi; testler yakaladi.
        #
        # §6.1 geriye donuk: sutun eklenmeden once yazilmis yorumlarin adresi
        # yok. Anlamca hepsi INCELEMENIN YAZARINA yazilmisti (bir incelemenin
        # altina yorum birakmak buydu), o yuzden oraya baglaniyorlar.
        # Adressiz bir yanit arayuzde yarim gorunur.
        conn.execute("""UPDATE rankit_review_comments
                        SET reply_to_user_id=(SELECT e.user_id FROM rankit_diary_entries e
                                              WHERE e.id=rankit_review_comments.entry_id)
                        WHERE reply_to_user_id IS NULL""")
        for col, dfn in [
            ("is_banned",     "INTEGER NOT NULL DEFAULT 0"),
            ("reset_token",   "TEXT"),
            ("reset_expires", "TEXT"),
            # 2026-09 güvenlik: şifre değişince artar, eski JWT'ler düşer
            ("token_version", "INTEGER NOT NULL DEFAULT 0"),
            # E-postanın sahibi kanıtlandı mı (Google ya da sıfırlama bağlantısı)
            ("email_verified", "INTEGER NOT NULL DEFAULT 0"),
            # Kabul edilen kullanım şartları sürümü (main.TERMS_VERSION); NULL = eski hesap
            ("terms_version", "TEXT"),
            # UI v3 hesap ayarları (docs/BACKEND_PROMPT_UI_V3_BASKETBALL.md): şartların kabul zamanı,
            # onay bekleyen e-posta değişikliği (token yalnız SHA-256 özetiyle), Google bağlantı durumu, son veri dışa aktarma isteği.
            ("terms_accepted_at", "TEXT"),
            ("pending_email", "TEXT"),
            ("email_change_token", "TEXT"),
            ("email_change_expires", "TEXT"),
            ("google_linked", "INTEGER NOT NULL DEFAULT 0"),
            ("google_blocked", "INTEGER NOT NULL DEFAULT 0"),
            ("last_export_at", "TEXT"),
            # Google hesabı kimliği (tokeninfo 'sub'; e-posta değişse de sabit) ve bağlı Google adresi. Benzersiz (aşağıdaki kısmi indeks), NULL olabilir.
            ("google_sub", "TEXT"),
            ("google_email", "TEXT"),
        ]:
            try:
                conn.execute(f"ALTER TABLE users ADD COLUMN {col} {dfn}")
            except Exception:
                pass
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_google_sub ON users(google_sub) WHERE google_sub IS NOT NULL")
        # Google'la açılan hesaplar (şifresiz) zaten Google'a bağlı.
        conn.execute("UPDATE users SET google_linked=1 WHERE hashed_password='' AND google_linked=0")
        # PKCE (2026-09): uygulamanın gönderdiği doğrulayıcı özeti. Doluysa kod
        # yalnız o doğrulayıcıyla takas edilir (rankit:// bağlantısını yakalayan
        # başka bir uygulama kodu kullanamaz).
        try:
            conn.execute("ALTER TABLE mobile_auth_codes ADD COLUMN challenge TEXT")
        except Exception:
            pass
        # Eşlik belge sayacı geçişi (İDEMPOTENT, her açılışta): mevcut satırların en yüksek rev/seq'inden başlatır; sayaç asla düşürülmez.
        conn.execute("""INSERT INTO companion_counters(user_id, app, counter)
                        SELECT user_id, app, MAX(MAX(seq), MAX(rev)) FROM companion_docs GROUP BY user_id, app
                        ON CONFLICT(user_id, app) DO UPDATE SET counter = MAX(counter, excluded.counter)""")
        # Yenileme anahtarı zinciri: harcanan anahtarın yerine verilen SONRAKİ anahtar (ağda kaybolan yanıt için kısa tekrar penceresi).
        try:
            conn.execute("ALTER TABLE companion_refresh_tokens ADD COLUMN next_id INTEGER")
        except Exception:
            pass
        # Eşlik uygulamaları: kod üretildiği uygulamaya bağlanır (NULL = rankit, eski satırlar).
        try:
            conn.execute("ALTER TABLE mobile_auth_codes ADD COLUMN app TEXT")
        except Exception:
            pass
        # Google'la açılan hesapların şifresi yok; e-postaları Google'ca doğrulanmış.
        conn.execute("UPDATE users SET email_verified=1 WHERE hashed_password='' AND email_verified=0")
        # Sıfırlama token'ı artık yalnız SHA-256 özetiyle (64 hex) saklanıyor;
        # eskiden düz metin yazılmış olanlar geçersiz — temizle.
        conn.execute("""UPDATE users SET reset_token=NULL, reset_expires=NULL
                        WHERE reset_token IS NOT NULL AND length(reset_token) != 64""")
        # v3.5: sezon simülasyonu sonuçları + oyun modu
        for col, dfn in [
            ("wins",          "INTEGER"),
            ("season_result", "TEXT"),
            ("sim_era",       "TEXT"),
            ("mode",          "TEXT"),
        ]:
            try:
                conn.execute(f"ALTER TABLE lineup_games ADD COLUMN {col} {dfn}")
            except Exception:
                pass
        # Faz 3: With a Friend — round-bazlı/pick-bazlı çark alt-modu odaya kayıtlı
        try:
            conn.execute("ALTER TABLE game_rooms ADD COLUMN wheel_mode TEXT NOT NULL DEFAULT 'round'")
        except Exception:
            pass
        # RankIt 0.4: Avrupa kupalarında ön eleme, play-off ve ana aşama
        # maçlarını aynı turnuva altında ayrıştırır.
        try:
            conn.execute("ALTER TABLE rankit_matches ADD COLUMN stage TEXT")
        except Exception:
            pass
        conn.execute("CREATE INDEX IF NOT EXISTS idx_rankit_matches_comp_stage ON rankit_matches(competition_id,stage)")
        # Elle / tek tek eklenen eski maçlarda başlama SAATİ bilinmeyebilir. date_only=1:
        # starts_at öğlen UTC'ye sabitlenir ve arayüz YALNIZCA tarihi (UTC takvim günü,
        # yani arenanın günü) gösterir; saat dilimi kaymasıyla gün değişmez, sahte saat
        # de yazılmaz.
        try:
            conn.execute("ALTER TABLE rankit_matches ADD COLUMN date_only INTEGER NOT NULL DEFAULT 0")
        except Exception:
            pass
        # Tarihsel NBA: dönemin adıyla ayrı takım satırı (Seattle SuperSonics) bugünkü
        # franchise satırına (OKC) franchise_id ile bağlanır; takım sayfası tüm geçmişi
        # gösterir. Bugünkü takım satırlarında NULL.
        try:
            conn.execute("ALTER TABLE rankit_teams ADD COLUMN franchise_id INTEGER REFERENCES rankit_teams(id)")
        except Exception:
            pass
        # Tarihsel maçlarda sezon kadrosu: maç başına satır yazmak ~1 milyon satır
        # demek; (sezon, takım, oyuncu) ~16 bin satır ve POTM için yeterli.
        conn.execute("""CREATE TABLE IF NOT EXISTS rankit_season_rosters (
            season    TEXT NOT NULL,
            team_id   INTEGER NOT NULL REFERENCES rankit_teams(id) ON DELETE CASCADE,
            player_id INTEGER NOT NULL REFERENCES rankit_players(id) ON DELETE CASCADE,
            PRIMARY KEY(season, team_id, player_id))""")
        # 2026-07 dayanıklılık: canlı oyun state'i (ROOM_STATES, önceden sadece
        # bellekte) her değişiklikte buraya JSON olarak yazılır — sunucu restart
        # olursa (deploy/crash) aktif maçlar artık kaybolmuyor, DB'den geri
        # yükleniyor (bkz. api/game_ws.py _save_state/_restore_state).
        try:
            conn.execute("ALTER TABLE game_rooms ADD COLUMN state_json TEXT")
        except Exception:
            pass
        # Faz 4 (Online Opponent — Board Challenge): tam oyuncu satırlarını
        # (arketip skorları dahil) tutar, lineup_json (sadece isim) yetersiz
        # kalıyordu — bkz. docs/online-mode-backend-prompt.md "Yapılacak 2".
        # NULL = eski kayıt, board listesine hiç girmez (isim eşleştirmeye
        # düşmeden sessizce dışlanır).
        try:
            conn.execute("ALTER TABLE lineup_games ADD COLUMN roster_json TEXT")
        except Exception:
            pass
        # Rewrite History → Board Challenge: bir Single Player koşusu gerçek
        # bir sezon/takımın yerine geçtiyse burada saklanır (NULL = Quick Sim,
        # normal davranış). Board Challenge'da bu bilgi meydan okuyana taşınır
        # — o da AYNI sezondan FARKLI bir takımı kendi bonus koşusu için seçer.
        for col, dfn in [
            ("real_season", "TEXT"),
            ("real_team",   "TEXT"),
        ]:
            try:
                conn.execute(f"ALTER TABLE lineup_games ADD COLUMN {col} {dfn}")
            except Exception:
                pass

        # saved_rosters.sport — futbol kadrolari (18 kisi, dizilis kodu) ile
        # basketbol kadrolari (9 kisi, classic/salarycap) ayni tabloyu
        # paylasiyor. Mevcut satirlarin hepsi basketbol.
        try:
            conn.execute("ALTER TABLE saved_rosters ADD COLUMN "
                         "sport TEXT NOT NULL DEFAULT 'basketball'")
        except Exception:
            pass

        # football_h2h_rooms.draft_state_json — oda içi canlı draft durumu
        # (sıra, havuz, iki kadro). Basketbolun game_rooms.state_json'ıyla aynı
        # gerekçe: durum yalnız bellekte dururken deploy/çökme aktif draftı
        # siliyordu. Her seçimde buraya yazılıyor, bağlantı yeniden kurulunca
        # buradan geri yükleniyordu (api/football_ws.py, 2026-12 kaldırıldı; tablo eski veri için duruyor).
        try:
            conn.execute("ALTER TABLE football_h2h_rooms ADD COLUMN draft_state_json TEXT")
        except Exception:
            pass
        # Draft uzunluğu: "xi" (yalnız ilk 11) | "squad" (11 + 7 yedek). Odayı açan
        # seçer. Varsayılan "xi": mevcut odalar ve eski istemciler değişmez.
        try:
            conn.execute("ALTER TABLE football_h2h_rooms ADD COLUMN "
                         "length TEXT NOT NULL DEFAULT 'xi'")
        except Exception:
            pass
        # Karşı-jokerler + 15 sn pencere. Varsayılan KAPALI: pencereyi bilmeyen
        # istemci her seçimde 15 sn takılırdı.
        try:
            conn.execute("ALTER TABLE football_h2h_rooms ADD COLUMN "
                         "counters INTEGER NOT NULL DEFAULT 0")
        except Exception:
            pass
        # Board meydan okuması: hangi kayıtlı kadroya karşı oynanıyor.
        try:
            conn.execute("ALTER TABLE football_h2h_rooms ADD COLUMN challenge_entry_id INTEGER")
        except Exception:
            pass
        # Oda hangi akışta: 'submit' = bitmiş XI gönder (eski yol),
        # 'draft' = odada sırayla draft. Eski satırlar submit.
        try:
            conn.execute("ALTER TABLE football_h2h_rooms ADD COLUMN "
                         "flow TEXT NOT NULL DEFAULT 'submit'")
        except Exception:
            pass

        # ── RankIt moderasyonu (mağaza şartı, docs/RANKIT_STORE_BLOCKERS_PLAN.md B1) ──
        # Şikâyet: aynı kişi aynı şeyi bir kez şikâyet eder. target_user_id
        # içeriğin sahibi (gruplama ve ban için); snapshot şikâyet anındaki
        # metin — içerik sonradan değişse de admin neyin şikâyet edildiğini görür.
        # İçerik sahibi hesabını silerse şikâyetleri de gider (CASCADE).
        conn.execute("""CREATE TABLE IF NOT EXISTS rankit_reports (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            reporter_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            target_type    TEXT NOT NULL CHECK(target_type IN ('review','comment','list','message','user')),
            target_id      INTEGER NOT NULL,
            target_user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
            reason         TEXT NOT NULL CHECK(reason IN ('spam','harassment','hate','sexual','spoiler','other')),
            note           TEXT,
            snapshot       TEXT,
            status         TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','actioned','dismissed')),
            created_at     TEXT DEFAULT (datetime('now')),
            handled_by     INTEGER REFERENCES users(id) ON DELETE SET NULL,
            handled_at     TEXT,
            UNIQUE(reporter_id, target_type, target_id)
        )""")
        conn.execute("""CREATE INDEX IF NOT EXISTS idx_rankit_reports_target
            ON rankit_reports(target_type, target_id, status)""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_rankit_reports_status ON rankit_reports(status, created_at)")
        # Engel iki yönlü okunur (ben onu ya da o beni engellediyse birbirimizi
        # görmeyiz); satır tek yönlü yazılır.
        conn.execute("""CREATE TABLE IF NOT EXISTS rankit_blocks (
            blocker_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            blocked_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_at TEXT DEFAULT (datetime('now')),
            PRIMARY KEY(blocker_id, blocked_id)
        )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_rankit_blocks_blocked ON rankit_blocks(blocked_id)")
        # Gizleme: içerik silinmez, görünmez olur (admin geri açabilir).
        # İncelemede yalnız METİN gizlenir, puan istatistiklerde kalır.
        for table in ("rankit_diary_entries", "rankit_review_comments",
                      "rankit_lists", "rankit_watchalong_messages"):
            for col in ("hidden_at", "hidden_reason"):
                try:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} TEXT")
                except Exception:
                    pass
        # İnceleme metninin İLK yayımlandığı an: yeni inceleme hız sınırı buna
        # bakar (yazarken otomatik kayıt / düzenleme sayılmaz).
        try:
            conn.execute("ALTER TABLE rankit_diary_entries ADD COLUMN reviewed_at TEXT")
        except Exception:
            pass
        # Basketbol fantezi: kullanıcının kaydettiği mock draftlar, canlı draft
        # asistanı oturumları ve ligleri (api/fantasy_draft.py). ON DELETE
        # CASCADE: hesap silinince kendiliğinden gider (_delete_account'a ek
        # satır gerekmez). state_json istemcinin yeniden kurabileceği her şeyi
        # taşır (pickler, seçili/alınan oyuncular, tohum, bot stilleri).
        conn.execute("""CREATE TABLE IF NOT EXISTS fantasy_drafts (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            kind        TEXT NOT NULL,          -- 'mock' | 'assistant' | 'league'
            name        TEXT NOT NULL,
            season      TEXT NOT NULL,
            format_json TEXT NOT NULL,
            teams       INTEGER NOT NULL,
            slot        INTEGER,
            state_json  TEXT NOT NULL,
            result_json TEXT,
            created_at  TEXT DEFAULT (datetime('now')),
            updated_at  TEXT DEFAULT (datetime('now'))
        )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_fantasy_drafts_user ON fantasy_drafts(user_id, updated_at)")
