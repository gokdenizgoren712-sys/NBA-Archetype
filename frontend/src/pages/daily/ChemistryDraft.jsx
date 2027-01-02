import { SEO } from "../../hooks/useSEO";
import { useLang } from "../../contexts/LanguageContext";
import { CrownIcon } from "../../game/GameIcons";
import PlayerCard from "../../components/PlayerCard";
import RoomLobby from "./RoomLobby";
import ConnPill from "./ConnPill";
import "./arcade.css";

const PATH = "/basketball/game/chemistry";

/** Chemistry Draft (M1) — yılan draft. Tüm durum sunucudan; burada yalnızca çizim + "pick" niyeti. */
export default function ChemistryDraft({ tabs }) {
  const { t } = useLang();
  return (
    <div className="ax">
      <SEO title={t("gm.cd.seo_title")} description={t("gm.cd.seo_desc")} path={PATH} />
      <div className="ax-head">
        <div>
          <p className="ax-eyebrow">{t("gm.race.eyebrow")}</p>
          <h1>{t("gm.cd.h1")}</h1>
          <p className="ax-sub">{t("gm.cd.sub")}</p>
        </div>
        {tabs}
      </div>
      <RoomLobby game="chemistry-draft" title={t("gm.cd.h1")} path={PATH}>
        {({ room, send, msLeft }) => <Board room={room} send={send} msLeft={msLeft} />}
      </RoomLobby>
    </div>
  );
}

function Board({ room, send, msLeft }) {
  const { t } = useLang();
  const g = room.game_view;
  const names = Object.fromEntries(room.players.map((p) => [p.pid, p.name]));
  const mine = g.turn === room.you;
  const secs = msLeft == null ? null : Math.ceil(msLeft / 1000);
  const reveal = !!g.results;
  return (
    <section aria-label={t("gm.cd.board")}>
      <div className="ax-bar" aria-live="polite">
        <span>{reveal ? t("gm.cd.final") : g.turn ? (mine ? t("gm.cd.your_pick") : t("gm.cd.is_picking", { name: names[g.turn] })) : ""}</span>
        <span>{reveal ? t("gm.ch.season", { s: g.season }) : `${t("gm.cd.pick_no", { a: g.pick_no + 1, b: g.total_picks })}${secs != null ? ` · ${secs}s` : ""}`}</span>
      </div>

      {!reveal && (
        <div className="ch-grid cd-pool" role="group" aria-label={t("gm.cd.available")}>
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
              <p className="ax-eyebrow">{r?.winner ? <><CrownIcon size={14} /> </> : null}{pl.name}{pl.pid === room.you ? t("gm.race.you") : ""}<ConnPill player={pl} /></p>
              {r && <p className="cd-pct">{Math.round(r.pct)}%<small> · {t("gm.ch.arch_count", { n: r.archetypes })}</small></p>}
              <div className="ch-row">
                {g.teams[pl.pid].map((p) => <PlayerCard key={p.name} size="xs" interactive={false} player={p.card} />)}
                {!reveal && Array.from({ length: Math.max(0, g.per_team - g.teams[pl.pid].length) }, (_, i) => <span key={i} className="cd-slot" aria-hidden="true" />)}
              </div>
              {r && (
                <p className="ax-note">
                  {t("gm.cd.best_fit", { x: r.notes.fits[0] ? `${r.notes.fits[0].a} + ${r.notes.fits[0].b}` : "—" })}
                  {r.notes.clashes[0] ? t("gm.cd.weakest", { x: `${r.notes.clashes[0].a} + ${r.notes.clashes[0].b}` }) : ""}
                </p>
              )}
            </div>
          );
        })}
      </div>

      {reveal && (
        <div className="ax-actions">
          <button type="button" className="ax-btn ghost" onClick={() => send({ t: "leave" })}>{t("gm.cd.leave_room")}</button>
        </div>
      )}
    </section>
  );
}
