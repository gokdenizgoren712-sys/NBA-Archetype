// Predictions — API istemcisi + saf biçim yardımcıları (node:test ile test edilir).
import { apiUrl } from "./apiOrigin.js";

export const KINDS = [["mvp", "MVP Ladder"], ["all-star", "All-Star"], ["all-nba", "All-NBA"], ["awards", "Awards"]];

export async function getPrediction(kind) {
  const res = await fetch(apiUrl(`/api/predictions/${kind}`), { cache: "no-store" });
  if (!res.ok) throw new Error(`Could not load predictions (${res.status})`);
  return res.json();
}

/** Merdiven hareketi: + yükseldi, − düştü, 0 aynı, null (önceki yok) / yeni. */
export function moveLabel(item) {
  if (item.is_new) return { text: "NEW", tone: "new" };
  if (item.move == null) return { text: "–", tone: "flat" };
  if (item.move > 0) return { text: `▲ ${item.move}`, tone: "up" };
  if (item.move < 0) return { text: `▼ ${-item.move}`, tone: "down" };
  return { text: "–", tone: "flat" };
}
