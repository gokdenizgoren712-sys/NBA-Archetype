import { SEO } from "../../hooks/useSEO";
import { useLang } from "../../contexts/LanguageContext";
import { CrownIcon } from "../../game/GameIcons";
import PlayerCard from "../../components/PlayerCard";
import RoomLobby from "./RoomLobby";
import ConnPill from "./ConnPill";
import "./arcade.css";

const PATH = "/basketball/game/higher-lower";
const HIDE = { overall: ["rating"], pts: ["pts"] };

/** Higher/Lower Race (M2) — herkes aynı zinciri aynı anda oynar. Durum/puan/süre sunucuda; burada çizim + "answer" niyeti. */
export default function HLRace({ tabs }) {
  const { t } = useLang();
  return (
    <div className="ax">
      <SEO title={t("gm.race.seo_title")} description={t("gm.race.seo_desc")} path={PATH} />
      <div className="ax-head">
        <div>
          <p className="ax-eyebrow">{t("gm.race.eyebrow")}</p>
          <h1>{t("gm.race.h1")}</h1>
          <p className="ax-sub">{t("gm.race.sub")}</p>
        </div>
        {tabs}
      </div>
      <RoomLobby game="hl-race" title={t("gm.race.title")} path={PATH}>
        {({ room, send, msLeft }) => <Board room={room} send={send} msLeft={msLeft} />}
      </RoomLobby>
    </div>
  );
}

function Slot({ c, qtype, side, value, unit, mine, state, onPick }) {
  return (
    <div className={`hl-slot${state ? ` ${state}` : ""}`}>
      <PlayerCard size="sm" interactive={false} player={c.card} hidden={HIDE[qtype] || false} onClick={onPick} selected={mine === side || state === "ok"} />
      <div className="hl-val" aria-live="polite">{value ?? "?"}{value != null && unit ? <small>{unit}</small> : null}</div>
    </div>
  );
}

function Board({ room, send, msLeft }) {
  const { t } = useLang();
  const g = room.game_view;
  const names = Object.fromEntries(room.players.map((p) => [p.pid, p.name]));
  const playing = room.state === "playing";
  const rev = g.reveal;
  const secs = msLeft == null ? null : Math.ceil(msLeft / 1000);
  const mine = g.my_side;
  const lock = (side) => { if (playing && !mine) send({ t: "action", a: "answer", side }); };
  const board = [...room.players].sort((a, b) => (g.scores[b.pid] || 0) - (g.scores[a.pid] || 0));
  const state = (side) => (rev ? (rev.answer === side ? "ok" : "") : "");
  return (
    <section aria-label={t("gm.race.board")}>
      <div className="ax-bar" aria-live="polite">
        <span>{g.final ? t("gm.race.final") : t("gm.race.round", { i: g.i + 1, n: g.total })}</span>
        <span>{playing && secs != null ? `${secs}s` : ""}</span>
      </div>
      {!g.final && (
        <>
          <div className="ax-q" role="heading" aria-level={2}>{g.round.question.text}</div>
          <div className="ax-duel">
            <Slot c={g.round.left} qtype={g.round.question.type} side="left" mine={mine} state={state("left")} value={rev?.left_value} unit={rev?.unit} onPick={playing && !mine ? () => lock("left") : undefined} />
            <Slot c={g.round.right} qtype={g.round.question.type} side="right" mine={mine} state={state("right")} value={rev?.right_value} unit={rev?.unit} onPick={playing && !mine ? () => lock("right") : undefined} />
          </div>
          <p className="hl-hint" aria-live="polite">
            {playing ? (mine ? t("gm.race.locked") : t("gm.hl.tap")) : rev && rev.picks[room.you]?.correct ? t("gm.race.correct_pts", { n: rev.picks[room.you].points }) : t("gm.hl.wrong")}
          </p>
        </>
      )}
      <ol className="hr-board" aria-label={t("gm.race.scoreboard")}>
        {board.map((p) => {
          const pk = rev?.picks[p.pid];
          const done = g.answered.includes(p.pid);
          return (
            <li key={p.pid} className={g.winners?.includes(p.pid) ? "win" : ""}>
              <strong>{g.winners?.includes(p.pid) ? <><CrownIcon size={14} /> </> : null}{names[p.pid]}{p.pid === room.you ? t("gm.race.you") : ""}<ConnPill player={p} /></strong>
              <span className="ax-note">{playing ? (done ? t("gm.race.answered") : t("gm.race.thinking")) : pk ? `${pk.correct ? "✓" : "✗"}${pk.points ? ` +${pk.points}` : ""}` : ""}</span>
              <span className="hr-pts">{g.scores[p.pid] || 0}</span>
            </li>
          );
        })}
      </ol>
      {g.final && g.history && (
        <div className="ax-grid" aria-label={t("gm.res.aria")}>
          {room.players.map((p) => <div key={p.pid}>{g.history.map((h) => (h[p.pid] ? "🟩" : "🟥")).join("")} {names[p.pid]}</div>)}
        </div>
      )}
    </section>
  );
}
