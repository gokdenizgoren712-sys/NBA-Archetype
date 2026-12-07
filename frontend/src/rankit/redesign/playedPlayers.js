/* BUILD §10.2 / 15b / 15y: oy seçicisi sezon kadrosunu değil, bu maçta
   gerçekten sahaya çıkan ve API'de kimliği doğrulanmış oyuncuları kullanır. */
/* Seçicinin bölümleri. votablePlayers'ın üretebildiği HER role burada yer almalı:
   ROSTER eksikti, sezon kadrosu yolunda seçici açılıyor ama liste BOŞ görünüyordu
   (ba29f3b'nin kaçırdığı asıl hata). Test bu değişmezi kilitler. */
export const PICKER_ROLES = ["STARTED", "CAME ON", "ROSTER"];

export function playedPlayers(lineups) {
  if (!Array.isArray(lineups)) return [];
  const result = [];
  const seen = new Set();
  for (const side of lineups) {
    for (const [role, rows] of [["STARTED", side.starters], ["CAME ON", side.bench]]) {
      for (const player of Array.isArray(rows) ? rows : []) {
        const id = Number(player.player_id);
        if (!Number.isSafeInteger(id) || id <= 0 || player.played !== true || seen.has(id)) continue;
        seen.add(id);
        result.push({
          id, name: player.name, shirt_no: player.shirt_no,
          position: player.position, sub_in: player.sub_in,
          replaced: player.replaced, role,
          team: side.team, team_id: side.team_id, side: side.side,
        });
      }
    }
  }
  return result;
}

/* Oy verilebilecek oyuncular: doğrulanmış kadro varsa yalnız oynayanlar; kadro
   yoksa ama API sezon kadrosunu verdiyse (players_state "roster", basketbol /
   elle eklenen maç) o liste — API de bu durumda oyu kabul ediyor. Kadro "kadro"
   gibi sunulmaz: role "ROSTER". */
export function votablePlayers(match) {
  const played = playedPlayers(match?.lineups);
  if (played.length) return played;
  if (match?.players_state !== "roster" || !Array.isArray(match.players)) return [];
  return match.players
    .filter((p) => Number.isSafeInteger(Number(p.id)) && Number(p.id) > 0)
    .map((p) => ({ id: Number(p.id), name: p.name, shirt_no: p.shirt_no, role: "ROSTER",
                   team: p.team, team_id: p.team_id }));
}

/* Seçici kapalıyken boş ekran yerine NEDENİ söyleyen cümle. */
export function playersHint(match) {
  if (match?.lineups?.length) return "Player picks open once this lineup is linked to players.";
  if (match?.status && match.status !== "finished")
    return "Player picks open after the match, once there is a rating.";
  return "No players are listed for this match yet, so there is nobody to pick. They open as soon as a lineup or roster is added.";
}

/* Puan kaydedildikten sonraki sonuç ekranında POTM'a giden yol. Hızlı puanlama
   (QuickRate) oyuncu sormuyor; kullanıcı POTM'un varlığını hiç görmüyordu. Oy
   zaten verilmişse söylenmez. */
export function potmNudge(entry) {
  return entry?.potmId ? "" : "Player of the match and respect are under Edit.";
}
