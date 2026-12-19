/** Rakibin bağlantısı koptuysa ad yanında küçük rozet (sunucu `connected:false` gönderir; geri dönünce kendiliğinden kalkar). */
import { useLang } from "../../contexts/LanguageContext";

export default function ConnPill({ player }) {
  const { t } = useLang();
  if (player.connected) return null;
  return <em className="conn-pill" title={t("gm.conn.tip")}>{t("gm.conn.off")}</em>;
}
