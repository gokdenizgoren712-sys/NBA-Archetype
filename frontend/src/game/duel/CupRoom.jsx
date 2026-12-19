import { useLang } from "../../contexts/LanguageContext";
import { clearSession } from "../../lib/rooms";
import { OnlineMatch } from "./OnlineDuel";
import { cupStageKey, cupSummary, logLine } from "./duelModel";

/** İzleyici maç görünümü: yalnız herkese açık veri (sunucu `public_view`): açılmış kartlar, skor, log. */
export function SpectatorMatch({ pub }) {
  const { t } = useLang();
  const [a, b] = pub.sides;
  const nameOf = Object.fromEntries(pub.sides.flatMap((x) => x.revealed.map((c) => [c.id, c.name])));
  return (
    <div className="duel-spec" role="group" aria-label={t("duel_cup_watching", { a: a.name, b: b.name })}>
      <p className="duel-spec-score"><b>{a.name}</b> <span>{pub.score[0]} – {pub.score[1]}</span> <b>{b.name}</b></p>
      <p className="ax-note">{pub.phase === "done" ? "" : t("duel_cup_quarter", { q: pub.quarter })}</p>
      <div className="duel-spec-sides">
        {pub.sides.map((s, i) => (
          <div key={i}>
            <p className="ax-eyebrow">{s.name} · {t("duel_cup_revealed")}</p>
            <ul>{s.revealed.map((c) => <li key={c.id}>{c.name} <i>{c.off}/{c.dfn}</i></li>)}</ul>
          </div>
        ))}
      </div>
      {pub.log.length > 0 && <details><summary>{t("duel_cup_log")}</summary><ol className="duel-spec-log">{pub.log.slice(-12).map((l, i) => <li key={i}>{logLine(l, nameOf, 0, t)}</li>)}</ol></details>}
    </div>
  );
}

function Bracket({ view, you }) {
  const { t } = useLang();
  const slot = (e, m) => <span className={`duel-br-slot${e && e.pid === m.winner_pid ? " win" : ""}${e && e.pid === you ? " me" : ""}`}>{e ? e.name : "—"}</span>;
  return (
    <ol className="duel-bracket" aria-label={t("duel_cup_title")}>
      {view.cup.bracket.map((m) => (
        <li key={m.id} className={m.live ? "live" : m.done ? "done" : ""}>
          <em>{t(cupStageKey(m.id))}</em>
          {slot(m.a, m)}<b>{m.score ? `${m.score[0]}–${m.score[1]}` : "vs"}</b>{slot(m.b, m)}
        </li>
      ))}
    </ol>
  );
}

/** Cup oyun içi: üstte ağaç, altta kendi maçım (OnlineMatch) ya da izleyici panelleri. */
export default function CupRoom({ room, send, msLeft, path }) {
  const { t } = useLang();
  const view = room.game_view;
  const s = cupSummary(view);
  const me = room.players.find((p) => p.pid === room.you);
  const champName = s?.champion ? room.players.find((p) => p.pid === s.champion)?.name : null;
  const leave = () => { send({ t: "leave" }); clearSession(room.code); globalThis.location.assign(path); };
  return (
    <section className="duel-cup" aria-label={t("duel_cup_title")}>
      <div className="duel-cup-head">
        <p className="ax-eyebrow">{t("duel_cup_title")} · {t("duel_cup_seed", { n: s?.seedYou })}</p>
        <p role="status" aria-live="polite"><b>{room.state === "finished" ? (s.champion === room.you ? t("duel_cup_won") : t("duel_cup_champion", { name: champName || "?" })) : view.role === "player" ? t("duel_cup_you_play", { stage: t(cupStageKey(view.match.room.match_id)) }) : t("duel_cup_you_watch")}</b>{me && room.state === "finished" ? ` · ${t("duel_cup_pts", { n: me.score })}` : ""}</p>
      </div>
      <Bracket view={view} you={room.you} />
      {view.role === "player" && view.match && <OnlineMatch room={{ ...room, game_view: view.match, ms_left: view.match.room.ms_left, _at: room._at }} send={send} msLeft={msLeft} path={path} />}
      {view.role === "spectator" && view.watch.length === 0 && room.state !== "finished" && <p className="ax-note">{t("duel_cup_waiting")}</p>}
      {(view.role === "spectator" || room.state === "finished") && view.watch.map((w) => <SpectatorMatch key={w.id} pub={w.view} />)}
      <p className="ax-note">{t("duel_cup_points")}</p>
      {room.state === "finished" && <div className="ax-actions"><button type="button" className="ax-btn ghost" onClick={leave}>{t("duel_cup_leave")}</button></div>}
    </section>
  );
}
