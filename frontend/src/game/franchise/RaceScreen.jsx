import { useEffect, useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { StarIcon } from "../GameIcons";
import { arcadeReq, shareText } from "../../lib/arcade";
import { raceUrl } from "./franchiseModel";

/** Yarış karşılaştırması: katılımcılar yan yana (skor, şampiyonluk, sezon dökümü). Skorlar sunucuda replay ile doğrulanmış koşulardan. */
export function RaceTable({ race }) {
  const { t } = useLang();
  if (!race) return null;
  if (race.participants.length === 0) return <p className="ax-note">{t("fr_rc_none")}</p>;
  return (
    <div className="fr-race-grid" role="table" aria-label={t("fr_rc_vs")}>
      {race.participants.map((p) => (
        <div key={p.rank} className="fr-race-col" role="row">
          <p className="ax-eyebrow">#{p.rank}</p>
          <b>{p.name}</b>
          <div className="ax-score">{p.score}</div>
          <small>{t("fr_rc_titles", { n: p.titles })}</small>
          <ol className="fr-race-seasons">{p.seasons.map((s) => <li key={s.season} className={s.title ? "champ" : ""}>{s.record[0]}–{s.record[1]}{s.title ? <> <StarIcon size={12} /></> : null}</li>)}</ol>
        </div>
      ))}
    </div>
  );
}

/** ?race=<kod> ile açılan yarış sayfası: mevcut sonuçlar + "Play this race". */
export function RaceScreen({ code, onPlay, busy, error }) {
  const { t } = useLang();
  const [race, setRace] = useState(null);
  const [bad, setBad] = useState(false);
  useEffect(() => {
    let live = true;
    arcadeReq("GET", `/franchise/race/${encodeURIComponent(code)}`).then((r) => { if (live) setRace(r); }).catch(() => { if (live) setBad(true); });
    return () => { live = false; };
  }, [code]);
  return (
    <section className="ax-result fr-race" aria-label={t("fr_rc_title")}>
      <p className="ax-eyebrow">{t("fr_rc_title")}</p>
      <h2>{t("fr_rc_sub")}</h2>
      {bad ? <p className="duel-err" role="alert">{t("fr_rc_bad")}</p> : (
        <>
          <RaceTable race={race} />
          <div className="ax-actions"><button type="button" className="ax-btn fr-tap" disabled={busy || !race} onClick={() => onPlay(code)}>{t("fr_rc_play")}</button></div>
        </>
      )}
      {error && <p className="duel-err" role="alert">{error}</p>}
    </section>
  );
}

/** Koşu sonu: "Challenge a friend" (kod üretir + bağlantıyı paylaşır) ve varsa yarış karşılaştırması. */
export function RaceEnd({ view, runId, token }) {
  const { t } = useLang();
  const [code, setCode] = useState(view.race_code || "");
  const [race, setRace] = useState(null);
  const [msg, setMsg] = useState("");
  const canRace = ["campaign", "capped"].includes(view.mode) || String(view.mode).startsWith("era-");
  useEffect(() => {
    if (!code) return undefined;
    let live = true;
    arcadeReq("GET", `/franchise/race/${encodeURIComponent(code)}`).then((r) => { if (live) setRace(r); }).catch(() => {});
    return () => { live = false; };
  }, [code]);
  const challenge = async () => {
    try {
      const c = code || (await arcadeReq("POST", `/franchise/${runId}/race`, { body: { token } })).code;
      setCode(c);
      const r = await shareText(raceUrl(c));
      setMsg(r === "copied" ? t("fr_rc_copied") : r === "shared" ? t("fr_rc_shared") : t("fr_rc_fail"));
    } catch { setMsg(t("fr_rc_fail")); }
  };
  if (!canRace && !code) return null;
  return (
    <section className="fr-race" aria-label={t("fr_rc_title")}>
      {canRace && <div className="ax-actions"><button type="button" className="ax-btn ghost fr-tap" onClick={challenge}>{t("fr_rc_challenge")}</button></div>}
      {msg && <p className="ax-note" role="status">{msg}</p>}
      {race && <RaceTable race={race} />}
    </section>
  );
}
