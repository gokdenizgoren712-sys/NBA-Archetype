import { SEO } from "../../hooks/useSEO";
import PlayerCard from "../../components/PlayerCard";
import RoomLobby from "./RoomLobby";
import ConnPill from "./ConnPill";
import "./arcade.css";

const PATH = "/basketball/game/chemistry";

/** Chemistry Draft (M1) — yılan draft. Tüm durum sunucudan; burada yalnızca çizim + "pick" niyeti. */
export default function ChemistryDraft({ tabs }) {
  return (
    <div className="ax">
      <SEO title="Chemistry Draft — multiplayer NBA game" description="Draft five players against friends. The best archetype chemistry wins." path={PATH} />
      <div className="ax-head">
        <div>
          <p className="ax-eyebrow">Daily games · multiplayer</p>
          <h1>Chemistry Draft</h1>
          <p className="ax-sub">2–4 players take turns drafting five each (snake order, 20 seconds a pick). The best-fitting five wins.</p>
        </div>
        {tabs}
      </div>
      <RoomLobby game="chemistry-draft" title="Chemistry Draft" path={PATH}>
        {({ room, send, msLeft }) => <Board room={room} send={send} msLeft={msLeft} />}
      </RoomLobby>
    </div>
  );
}

function Board({ room, send, msLeft }) {
  const g = room.game_view;
  const names = Object.fromEntries(room.players.map((p) => [p.pid, p.name]));
  const mine = g.turn === room.you;
  const secs = msLeft == null ? null : Math.ceil(msLeft / 1000);
  const reveal = !!g.results;
  return (
    <section aria-label="Draft board">
      <div className="ax-bar" aria-live="polite">
        <span>{reveal ? "Final teams" : g.turn ? (mine ? "Your pick!" : `${names[g.turn]} is picking…`) : ""}</span>
        <span>{reveal ? `${g.season} season` : `Pick ${g.pick_no + 1}/${g.total_picks}${secs != null ? ` · ${secs}s` : ""}`}</span>
      </div>

      {!reveal && (
        <div className="ch-grid cd-pool" role="group" aria-label="Available players">
          {g.pool.map((p) => (
            <PlayerCard key={p.name} size="xs" interactive={false} player={p.card} disabled={!mine}
              onClick={mine ? () => send({ t: "action", a: "pick", name: p.name }) : undefined} />
          ))}
        </div>
      )}

      <div className="cd-teams">
        {room.players.map((pl) => {
          const r = g.results?.[pl.pid];
          return (
            <div key={pl.pid} className={`cd-team${g.turn === pl.pid ? " turn" : ""}${r?.winner ? " win" : ""}`}>
              <p className="ax-eyebrow">{r?.winner ? "👑 " : ""}{pl.name}{pl.pid === room.you ? " (you)" : ""}<ConnPill player={pl} /></p>
              {r && <p className="cd-pct">{Math.round(r.pct)}%<small> · {r.archetypes}/5 archetypes</small></p>}
              <div className="ch-row">
                {g.teams[pl.pid].map((p) => <PlayerCard key={p.name} size="xs" interactive={false} player={p.card} />)}
                {!reveal && Array.from({ length: Math.max(0, g.per_team - g.teams[pl.pid].length) }, (_, i) => <span key={i} className="cd-slot" aria-hidden="true" />)}
              </div>
              {r && (
                <p className="ax-note">
                  Best fit: {r.notes.fits[0] ? `${r.notes.fits[0].a} + ${r.notes.fits[0].b}` : "—"}
                  {r.notes.clashes[0] ? ` · Weakest: ${r.notes.clashes[0].a} + ${r.notes.clashes[0].b}` : ""}
                </p>
              )}
            </div>
          );
        })}
      </div>

      {reveal && (
        <div className="ax-actions">
          <button type="button" className="ax-btn ghost" onClick={() => send({ t: "leave" })}>Leave room</button>
        </div>
      )}
    </section>
  );
}
