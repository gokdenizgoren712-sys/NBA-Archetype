// Bakım sayfası kararı (saf, testlenebilir): hangi 503 gerçek bakım?

/** 503 gerçek bakım mı? Bakım yanıtında `code` yoktur (ya da `code:"maintenance"`); kodlu 503'ler
 *  (history.no_data, assistant.unavailable, capspace.board_building…) sayfanın kendi hata/boş durumuna düşer.
 *  Gövde okunamazsa (JSON değil: ara katman/proxy 503'ü) bakım sayılır. */
export function bodyIsMaintenance(body) {
  if (!body || typeof body !== "object") return true;
  const code = body.code ?? (body.detail && typeof body.detail === "object" ? body.detail.code : undefined);
  return code === undefined || code === null || code === "" || code === "maintenance";
}

export async function isMaintenanceResponse(res) {
  if (res.status !== 503) return false;
  let body = null;
  try { body = await res.clone().json(); } catch { /* JSON değil */ }
  return bodyIsMaintenance(body);
}
