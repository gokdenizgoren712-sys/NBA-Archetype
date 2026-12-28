// Kanıt rozeti (A3): API `evidence` alanı yoksa ya da bilinmeyen değerse null → rozet gösterilmez.
export const EVIDENCE_LEVELS = ["low", "med", "high"];
export const evidenceLevel = (v) => (EVIDENCE_LEVELS.includes(v) ? v : null);

// Savunma puanı satırı (genel puandan AYRI). API bayrağı kapalıyken alan yanıtta yok → null (satır yok).
// score sayıysa gösterilir (early_season ek etiketle); score null + low_minutes → "yeterli dakika yok"; diğer nedenle null → satır yok.
export function defenseView(d) {
  if (!d || typeof d !== "object") return null;
  const num = (v) => (typeof v === "number" && Number.isFinite(v) ? Math.round(v) : null);
  const score = num(d.defense_score);
  const note = typeof d.defense_note === "string" ? d.defense_note : null;
  if (score != null) return { score, pos: num(d.defense_score_pos), early: note === "early_season", lowMinutes: false };
  if (note === "low_minutes") return { score: null, pos: null, early: false, lowMinutes: true };
  return null;
}
