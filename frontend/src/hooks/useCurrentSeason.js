// Güncel NBA sezonu backend'den gelir (/api/seasons -> current).
// Eskiden sayfalarda "2025-26" sabit yazılıydı; 2026-27 başlayınca site eski
// sezonda kaldı (2026-12). Backend güncel sezonu "player_scores dosyası olan
// en yeni sezon" olarak seçiyor (api/season_data.py); burada bir kez çekilip
// tüm sayfalar arasında paylaşılır.
import { useEffect, useState } from "react";
import { api } from "../api";

// İstek dönene kadar (ya da hata olursa) gösterilen sezon.
export const FALLBACK_SEASON = "2025-26";

let current = null;
let pending = null;

export function loadCurrentSeason() {
  if (current) return Promise.resolve(current);
  if (!pending) {
    pending = api.seasons()
      .then(d => {
        current = d.current || (d.seasons && d.seasons[0]) || FALLBACK_SEASON;
        return current;
      })
      .catch(() => {
        pending = null;   // bir sonraki çağrı yeniden denesin
        return FALLBACK_SEASON;
      });
  }
  return pending;
}

export function useCurrentSeason() {
  const [season, setSeason] = useState(current || FALLBACK_SEASON);
  useEffect(() => {
    let alive = true;
    loadCurrentSeason().then(s => { if (alive) setSeason(s); });
    return () => { alive = false; };
  }, []);
  return season;
}
