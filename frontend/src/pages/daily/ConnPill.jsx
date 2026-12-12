/** Rakibin bağlantısı koptuysa ad yanında küçük rozet (sunucu `connected:false` gönderir; geri dönünce kendiliğinden kalkar). */
export default function ConnPill({ player }) {
  if (player.connected) return null;
  return <em className="conn-pill" title="Connection lost — waiting for them to reconnect">offline · reconnecting…</em>;
}
