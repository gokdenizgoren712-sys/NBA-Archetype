// Özellik bayrakları (sürüm kesimi). Franchise Roguelike kodu duruyor ama canlıda KAPALI (2026-12-19, Gökdeniz):
// menü, rota ve kartlar gizli; backend uçları da FRANCHISE_ENABLED=1 olmadan 404. Açmak için ikisini birlikte aç.
// Geliştirme/test: derleme/dev sunucu ortamında VITE_FRANCHISE=1 ile açılır (varsayılan KAPALI; node testinde import.meta.env yok → false).
export const FRANCHISE_ENABLED = import.meta.env?.VITE_FRANCHISE === "1";
