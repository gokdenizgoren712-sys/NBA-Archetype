// Faz 2 (scaling-plan.md): RankIt CSS yazı boyutları rem + --ri-fs-* tokenlarında.
// Testler boyutları px olarak denetler; bu yardımcı CSS'i px'e geri çevirir ki
// "11px altında yazı yok", "Rajdhani 700 11px" gibi kurallar birimden bağımsız kalsın.
const ROLE = { label: 11, body: 12, title: 13, headline: 21, display: 31 };
const fmt = (n) => String(Math.round(n * 1000) / 1000);
export const pxify = (css) =>
  css
    .replace(/var\(--ri-fs-(label|body|title|headline|display)\)/g, (_, r) => `${ROLE[r]}px`)
    .replace(/(^|[^\w.-])(\d*\.?\d+)rem\b/g, (_, pre, v) => `${pre}${fmt(Number(v) * 16)}px`);
