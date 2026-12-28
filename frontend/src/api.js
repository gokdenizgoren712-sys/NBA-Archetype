import { apiUrl } from "./lib/apiOrigin";

// Sitede "/api"; paketlenmiş uygulamada tam adres (bkz. lib/apiOrigin.js).
const BASE = apiUrl("/api");

async function get(path, params = {}) {
  // undefined/null parametreleri AT. URLSearchParams bunları "undefined"
  // STRING'ine çeviriyor: {season: undefined} -> "season=undefined". Sunucu o
  // adda bir sezon arıyor, bulamıyor ve 200 ile boş liste dönüyor — yani hata
  // hiçbir yerde görünmüyor, sadece sonuç gelmiyor. Photo layout'taki arama
  // tam olarak böyle sessizce boş kalıyordu.
  const clean = Object.fromEntries(
    Object.entries(params).filter(([, v]) => v !== undefined && v !== null));
  const q = new URLSearchParams(clean).toString();
  const url = `${BASE}${path}${q ? "?" + q : ""}`;
  // no-store: API yanıtları önbelleğe alınmamalı. Parquet'ler yeniden
  // üretildikçe veri değişiyor; ayrıca geliştirme sırasında henüz eklenmemiş
  // bir uç noktaya istek gidince Vite SPA kabuğunu 200+HTML olarak dönüyor ve
  // tarayıcı onu önbelleğe alıyor — uç nokta sonradan eklendiğinde bile eski
  // HTML servis edilmeye devam ediyordu.
  const res = await fetch(url, { cache: "no-store" });
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
  return res.json();
}

async function post(path, body) {
  const res = await fetch(`${BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
  return res.json();
}

export const api = {
  // Oyuncular
  players:      (p) => get("/players", p),
  playerScores: (name) => get(`/players/${encodeURIComponent(name)}/scores`),

  // 2025-26 uyum
  lineupCompat: (p) => get("/lineup-compat", p),
  customLineup: (players) => post("/lineup-compat/custom", { players }),

  // Arketip matrisi
  playerNames:  () => get("/player-names"),
  affinity:     () => get("/affinity"),
  components:   () => get("/components"),

  // Tarihsel sezonlar
  seasons:         () => get("/seasons"),
  historical:      (season, p) => get(`/historical/${encodeURIComponent(season)}`, p),
  historicalLineup:(season, limit = 30) => get(`/historical/${encodeURIComponent(season)}/lineup-compat`, { limit }),
  historicalPlayer:(season, name)       => get(`/historical/${encodeURIComponent(season)}/player/${encodeURIComponent(name)}/scores`),
  historicalCustomLineup: (season, players) => post(`/historical/${encodeURIComponent(season)}/lineup-compat/custom`, { players }),

  // Benzer oyuncular + kariyer zaman çizelgesi
  similarPlayers: (name, n = 10) => get(`/players/${encodeURIComponent(name)}/similar`, { n }),
  playerCareer:   (name)         => get("/player/career", { name }),

  // Takımlar
  // season verilmezse backend güncel sezonu kullanır (api/season_data.py)
  teams:       (season)       => get("/teams", { season }),
  teamPlayers: (team, season) => get(`/teams/${encodeURIComponent(team)}/players`, { season }),

  // Gerçek oynanmış lineup'lar
  realLineups:     (p) => get("/real-lineups", p),
  affinityLineups: (arch_a, arch_b, limit = 10) => get("/affinity/lineups", { arch_a, arch_b, limit }),

  // G-League
  gleaguePlayers:      (p) => get("/gleague/players", p),
  gleaguePlayerScores: (name, season = "2025-26") => get(`/gleague/players/${encodeURIComponent(name)}/scores`, { season }),
  gleagueSeasons:      () => get("/gleague/seasons"),

  // EuroLeague
  euroleaguePlayers:      (p) => get("/euroleague/players", p),
  euroleaguePlayerScores: (name, season = "2025-26") => get(`/euroleague/players/${encodeURIComponent(name)}/scores`, { season }),
  euroleagueSeasons:      () => get("/euroleague/seasons"),

  // NCAA D-I
  ncaaPlayers:      (p) => get("/ncaa/players", p),
  ncaaPlayerScores: (name, season = "2025-26") => get(`/ncaa/players/${encodeURIComponent(name)}/scores`, { season }),
  ncaaSeasons:      () => get("/ncaa/seasons"),

  // Comparables (bağımsız — herhangi bir ligden herhangi bir oyuncu)
  comparables: (name, league = "nba", p = {}) => get("/comparables", { name, league, ...p }),

  // Meta
  meta: () => get("/meta"),

  // PCA loadings
  pcaLoadings: () => get("/explore/pca"),
};
