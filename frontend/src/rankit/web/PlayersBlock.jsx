/* POTM / respect satırı (Inspector > Community). Sunumsal bileşen: seçici açıksa
   "CHOOSE" düğmesi, değilse BOŞ EKRAN yerine nedenini söyleyen cümle.
   Karar `playerOptions` (votablePlayers) ve `hint` (playersHint) ile dışarıdan gelir. */
export default function PlayersBlock({ playerOptions, potmName, respectCount, hint, onOpen }) {
  if (!playerOptions?.length) return <p className="riw-insp-fine">{hint}</p>;
  return (
    <button type="button" className="riw-insp-players" onClick={onOpen}>
      <span>
        <small>PLAYER OF THE MATCH · RESPECT</small>
        <strong>{potmName || "Choose a player"}{respectCount ? ` · ${respectCount} respect` : ""}</strong>
      </span>
      <b>CHOOSE</b>
    </button>
  );
}
