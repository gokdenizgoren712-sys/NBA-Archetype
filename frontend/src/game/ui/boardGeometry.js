// Kort geometrisi (mockup: In Site — viewBox 0 0 100 70). Slot koordinatları kutunun yüzdesi.

export const COURT_LINES = [
  "M1 1H99V69H1Z", "M38 1V26H62V1", "M41 26a9 9 0 1 0 18 0a9 9 0 1 0 -18 0",
  "M48.4 6a1.6 1.6 0 1 0 3.2 0a1.6 1.6 0 1 0 -3.2 0", "M8 1V14A42 42 0 0 0 92 14V1", "M44 1H56",
];

// Basketbol: 5 ilk beş slotu (kortun yüzdesi) + 4 yedek.
export const COURT_SLOTS = [
  { pos: "C", x: 70, y: 30 }, { pos: "PF", x: 30, y: 30 }, { pos: "SF", x: 80, y: 58 },
  { pos: "SG", x: 20, y: 58 }, { pos: "PG", x: 50, y: 82 },
];
export const COURT_BENCH = ["B1", "B2", "B3", "B4"];

// Slot etiketi: pozisyon kodunu gösterir, slot kimliğini değil.
export const slotLabel = (slot) => slot.pos;
