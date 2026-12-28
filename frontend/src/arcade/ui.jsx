// Games modülünün ortak parçaları (RankIt Games v3): başlık, ilerleme şeridi,
// alt panel, onay, oyuncu avatarı.
import { useEffect, useRef, useState } from "react";
import { ChevronLeft, X } from "lucide-react";
import { initials } from "./format";


/** Başlık (56px): sol geri, başlık + altında mono alt satır, sağda ek. */
export function Head({ title, sub, subColor, onBack, backLabel = "Back", right }) {
  return (
    <header className="arc-head">
      {onBack && (
        <button type="button" className="arc-icon-btn" onClick={onBack} aria-label={backLabel}><ChevronLeft size={22} /></button>
      )}
      <div className="arc-head-text" style={onBack ? undefined : { paddingLeft: 10 }}>
        <strong className="arc-head-title">{title}</strong>
        {sub && <small className="arc-label" style={subColor ? { color: subColor } : undefined}>{sub}</small>}
      </div>
      {right}
    </header>
  );
}

export function CloseButton({ onClose, label = "Close games" }) {
  return <button type="button" className="arc-icon-btn" onClick={onClose} aria-label={label}><X size={20} /></button>;
}

/** Dokuz seçimlik ilerleme şeridi. onOpen verilirse kadroyu açan düğme olur. */
export function Pips({ filled, next = false, onOpen }) {
  const bars = Array.from({ length: 9 }, (_, i) => (
    <i key={i} className={i < filled ? "on" : i === filled && next ? "on is-next" : ""} />
  ));
  if (!onOpen) return <div className="arc-pips" aria-hidden="true">{bars}</div>;
  return (
    <button type="button" className="arc-pips is-button" onClick={onOpen} aria-label={`Your roster, ${filled} of 9. Open`}>
      {bars}
    </button>
  );
}

/** Alttan açılan panel. Dış alana dokununca kapanır; geri tuşu yüzeyden gelir. */
export function Sheet({ label, onClose, children }) {
  const ref = useRef(null);
  useEffect(() => { ref.current?.focus(); }, []);
  return (
    <div className="arc-sheet-wrap" onClick={onClose}>
      <section ref={ref} tabIndex={-1} role="dialog" aria-modal="true" aria-label={label} className="arc-sheet" onClick={(e) => e.stopPropagation()}>
        <span className="arc-handle" aria-hidden="true" />
        {children}
      </section>
    </div>
  );
}

/** Onay (tuval 16): iki eşit düğme, vazgeç solda ve odakta, tehlikeli eylem kırmızı çerçeve. */
export function Confirm({ title, body, confirmLabel, cancelLabel = "Keep going", onConfirm, onCancel }) {
  const ref = useRef(null);
  useEffect(() => { ref.current?.focus(); }, []);
  return (
    <div className="arc-dialog-wrap" onClick={onCancel}>
      <section role="alertdialog" aria-modal="true" aria-labelledby="arc-confirm-title" className="arc-dialog" onClick={(e) => e.stopPropagation()}>
        <h2 id="arc-confirm-title" className="arc-h2">{title}</h2>
        {body && <p className="arc-body">{body}</p>}
        <div className="arc-grid-2">
          <button ref={ref} type="button" className="arc-ghost" onClick={onCancel}>{cancelLabel}</button>
          <button type="button" className="arc-ghost is-danger" onClick={onConfirm}>{confirmLabel}</button>
        </div>
      </section>
    </div>
  );
}

/** Oyuncu fotoğrafı (NBA CDN); yüklenemezse baş harfler. */
export function Avatar({ player, size = 44 }) {
  const [ok, setOk] = useState(true);
  const id = player?.PLAYER_ID;
  return (
    <span className="arc-avatar" style={{ width: size, height: size }}>
      {id && ok
        ? <img src={`https://cdn.nba.com/headshots/nba/latest/260x190/${id}.png`} alt="" loading="lazy" onError={() => setOk(false)} />
        : initials(player?.PLAYER_NAME)}
    </span>
  );
}
