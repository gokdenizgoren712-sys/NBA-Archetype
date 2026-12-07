// Admin "Add a match" formunun istek gövdesi (RankItSyncPanel). Ayrı dosya: React bileşen
// dosyası yalnız bileşen export edebilir, bu da testle doğrulanıyor.

const parseRoster = (text) => text.split("\n").map((line) => line.trim()).filter(Boolean).map((line) => {
  const [name, shirt] = line.split(",").map((part) => part.trim());
  return shirt && /^\d+$/.test(shirt) ? { name, shirt_no: Number(shirt) } : { name: line };
});

export function buildImportBody(form, dryRun) {
  const body = { dry_run: dryRun };
  const event = String(form.sofascore_event_id || "").trim();
  if (event) body.sofascore_event_id = Number(event);
  for (const key of ["sport", "competition", "home_team", "away_team", "local_date", "venue"]) {
    if (String(form[key] || "").trim()) body[key] = String(form[key]).trim();
  }
  for (const key of ["home_score", "away_score"]) {
    if (form[key] !== "" && form[key] != null) body[key] = Number(form[key]);
  }
  // Saat verildiyse saat dilimi de gider; saat yoksa yalnız tarih (date_only) kaydedilir.
  if (String(form.local_time || "").trim()) {
    body.local_time = form.local_time.trim();
    body.timezone = String(form.timezone || "").trim();
  }
  const home = parseRoster(form.home_lineup || ""), away = parseRoster(form.away_lineup || "");
  if (home.length || away.length) body.lineup = { home, away };
  return body;
}
