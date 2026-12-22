// Kanıt rozeti (A3): API `evidence` alanı yoksa ya da bilinmeyen değerse null → rozet gösterilmez.
export const EVIDENCE_LEVELS = ["low", "med", "high"];
export const evidenceLevel = (v) => (EVIDENCE_LEVELS.includes(v) ? v : null);
