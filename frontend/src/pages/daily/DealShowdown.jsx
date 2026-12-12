import { SEO } from "../../hooks/useSEO";
import PlayerCard from "../../components/PlayerCard";
import RoomLobby from "./RoomLobby";
import ConnPill from "./ConnPill";
import "./arcade.css";

const PATH = "/basketball/game/deal";

/** Deal or Dunk Showdown (M4) — herkes aynı tahtayı eşzamanlı oynar. Durum/teklif/skor sunucuda; burada çizim + niyet. */
export default function DealShowdown({ tabs }) {
  return (
    <div className="ax dd">
      <SEO title="Deal or Dunk Showdown — multiplayer NBA game" description="Everyone plays the same 26 boxes. Take the banker's deal or dunk on — the best final player wins." path={PATH} />
      <div className="ax-head">
        <div>
          <p className="ax-eyebrow">Daily games · multiplayer</p>
          <h1>Deal or Dunk Showdown</h1>
          <p className="ax-sub">2–4 players, the same 26 boxes at the same time. You only see your rivals' progress — the winner is whoever ends with the most valuable player.</p>
        </div>
        {tabs}
      </div>
      <RoomLobby game="deal-showdown" title="Deal or Dunk Showdown" path={PATH}>
        {({ room, send, msLeft }) => <Board room={room} send={send} msLeft={msLeft} />}
      </RoomLobby>
    </div>
  );
}

function Box({ b, onClick }) {
  const open = b.state === "opened" || b.value != null;
  return (
    <div className={`dd-slot ${b.state}${open ? " shown" : ""}`} aria-label={`Box ${b.i + 1}: ${b.name}${b.value != null ? `, value ${b.value}` : ", value hidden"}${b.state === "mine" ? ", your box" : ""}`}>
      <PlayerCard size="xs" interactive={false} player={b.card} rank={b.i + 1} hidden={b.card.overall_score == null ? ["rating"] : false}
        selected={b.state === "mine"} onClick={onClick} />
      <span className={`dd-val${b.value == null ? " hid" : ""}`}>{b.value != null ? b.value : "?"}{b.state === "mine" ? " · yours" : ""}</span>
    </div>
  );
}

const STEP = { pick: "choosing a box", open: "opening boxes", offer: "with the banker", final: "last decision", done: "finished" };

function Board({ room, send, msLeft }) {
  const g = room.game_view;
  const v = g.me;
  const names = Object.fromEntries(room.players.map((p) => [p.pid, p.name]));
  const secs = msLeft == null ? null : Math.ceil(msLeft / 1000);
  const act = (a, box) => send({ t: "action", a, box });
  const phase = v.phase;
  const opened = v.boxes.filter((b) => b.state === "opened").length;
  const finished = g.over;
  const results = g.results;
  return (
    <section aria-label="Showdown board">
      <div className="ax-bar" aria-live="polite">
        <span>
          {finished ? "Final results"
            : phase === "pick" ? "Pick your box"
            : phase === "open" ? `Round ${v.round}/${v.rounds} · open ${v.left} more ${v.left === 1 ? "box" : "boxes"}`
            : phase === "offer" ? `Round ${v.round}/${v.rounds} · the banker is calling`
            : phase === "final" ? "Two boxes left"
            : "Locked in — waiting for the others…"}
        </span>
        <span>{!finished && secs != null ? `${Math.floor(secs / 60)}:${String(secs % 60).padStart(2, "0")}` : ""}{!finished ? ` · ${opened} opened` : ""}</span>
      </div>

      {!finished && phase === "offer" && v.offer && (
        <div className="ax-result dd-offer" role="dialog" aria-label="Banker offer">
          <p className="ax-eyebrow">The Banker</p>
          <p className="dd-offer-text">The Banker offers <strong>{v.offer.season} {v.offer.name}</strong> — Deal or Dunk?</p>
          <div className="dd-vault"><PlayerCard size="lg" interactive={false} player={v.offer.card} season={v.offer.season} /></div>
          <div className="ax-score">{v.offer.value}</div>
          <div className="ax-actions">
            <button type="button" className="ax-btn" onClick={() => act("deal")}>Deal</button>
            <button type="button" className="ax-btn ghost" onClick={() => act("dunk")}>Dunk</button>
          </div>
        </div>
      )}
      {!finished && phase === "final" && (
        <div className="ax-result dd-offer">
          <p className="ax-eyebrow">Last decision</p>
          <p className="dd-offer-text">Two boxes left — yours and one more. Swap, or keep yours?</p>
          <div className="ax-actions">
            <button type="button" className="ax-btn" onClick={() => act("swap")}>Swap</button>
            <button type="button" className="ax-btn ghost" onClick={() => act("keep")}>Keep mine</button>
          </div>
        </div>
      )}
      {!finished && phase === "done" && v.result && (
        <div className="ax-result">
          <p className="ax-eyebrow">You finished</p>
          <div className="dd-vault"><PlayerCard size="sm" interactive={false} player={v.result.card} season={v.result.season} /></div>
          <div className="ax-score">{v.result.score}</div>
          <p className="ax-note">The others are still playing — results open when everyone is done.</p>
        </div>
      )}

      <div className="dd-grid" role="group" aria-label="Boxes">
        {v.boxes.map((b) => (
          <Box key={b.i} b={b} onClick={!finished && ((phase === "pick" && b.state === "closed") || (phase === "open" && b.state === "closed")) ? () => act(phase === "pick" ? "pick" : "open", b.i) : undefined} />
        ))}
      </div>

      <ol className="hr-board" aria-label="Players">
        {room.players.map((p) => {
          const o = g.others[p.pid];
          const r = results?.[p.pid];
          return (
            <li key={p.pid} className={r?.winner ? "win" : ""}>
              <strong>{r?.winner ? "👑 " : ""}{names[p.pid]}{p.pid === room.you ? " (you)" : ""}<ConnPill player={p} /></strong>
              <span className="ax-note">
                {r ? `${r.end.season} ${r.end.name} · ${r.end.route === "deal" ? `deal in round ${r.end.round}` : r.end.route}` : p.pid === room.you ? STEP[phase] : o?.done ? "finished ✓" : `${STEP[o?.phase] || ""}${o?.phase === "open" ? ` · ${o.opened} opened` : ""}`}
              </span>
              <span className="hr-pts">{r ? r.score : ""}</span>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
