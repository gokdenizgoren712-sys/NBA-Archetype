import { useState } from "react";
import { useLang } from "../contexts/LanguageContext";
import { traitAdj, traitEst } from "../lib/trait";

/* Tahmini özellik işareti (örn. 2025-26 Gravity): renge/hover'a bağlı değil — görünür metin + dokunma/klavye ile açılan açıklama. */
export function EstimatedMark({ open, onToggle }) {
  const { t } = useLang();
  return (
    <button type="button" className="pcard-est" aria-expanded={open} onClick={(e) => { e.stopPropagation(); onToggle(); }} title={t("card.est_note")}>
      {t("card.est_mark")}
    </button>
  );
}

/* Arketip etiketi: "{sıfat} {arketip}" tek ifade (ekran okuyucu tek okur); trait_est ise ayrı "est." işareti (metne gömülü değil).
   Çevreleyen öğenin stilini/lang'ını devralır. interactive: işaret düğme + açıklama; değilse görünür statik "est." (title'lı). */
export default function ArchLabel({ p, arch = p?.primary_arch, interactive = false }) {
  const { t, tl } = useLang();
  const [open, setOpen] = useState(false);
  const adj = traitAdj(p);
  const est = traitEst(p);
  return (
    <>
      {adj ? `${tl(adj)} ${arch ?? ""}` : arch}
      {est && (interactive
        ? <> <EstimatedMark open={open} onToggle={() => setOpen(o => !o)} />{open && <span className="pcard-est-inline" role="note">{t("card.est_note")}</span>}</>
        : <> <abbr className="pcard-est static" title={t("card.est_note")}>{t("card.est_mark")}</abbr></>)}
    </>
  );
}
