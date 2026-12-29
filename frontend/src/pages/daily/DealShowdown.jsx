import { SEO } from "../../hooks/useSEO";
import { useLang } from "../../contexts/LanguageContext";
import { CrownIcon } from "../../game/GameIcons";
import { rich } from "../../i18n/rich";
import PlayerCard from "../../components/PlayerCard";
import RoomLobby from "./RoomLobby";
import ConnPill from "./ConnPill";
import "./arcade.css";

const PATH = "/basketball/game/deal";

/** Deal or Dunk Showdown (M4) — herkes aynı tahtayı eşzamanlı oynar. Durum/teklif/skor sunucuda; burada çizim + niyet. */
export default function DealShowdown({ tabs }) {
  const { t } = useLang();
  return (
    <div className="ax dd">
      <SEO title={t("gm.dsd.seo_title")} description={t("gm.dsd.seo_desc")} path={PATH} />
      <div className="ax-head">
        <div>
          <p className="ax-eyebrow">{t("gm.dsd.eyebrow")}</p>
          <h1>{t("gm.dsd.h1")}</h1>
          <p className="ax-sub">{t("gm.dsd.sub")}</p>
        </div>
        {tabs}
      </div>
      <RoomLobby game="deal-showdown" title={t("gm.dsd.h1")} path={PATH}>
        {({ room, send, msLeft }) => <Board room={room} send={send} msLeft={msLeft} />}
      </RoomLobby>
    </div>
  );
}

function Box({ b, onClick }) {
  const { t } = useLang();
  const open = b.state === "opened" || b.value != null;
  return (
    <div className={`dd-slot ${b.state}${open ? " shown" : ""}`} aria-label={t("gm.dd.box_aria", { n: b.i + 1, name: b.name, val: b.value != null ? t("gm.dd.box_val", { v: b.value }) : t("gm.dd.box_hidden"), mine: b.state === "mine" ? t("gm.dd.box_mine") : "" })}>
      <PlayerCard size="xs" interactive={false} player={b.card} rank={b.i + 1} hidden={b.card.overall_score == null ? ["rating"] : false}
        selected={b.state === "mine"} onClick={onClick} />
      <span className={`dd-val${b.value == null ? " hid" : ""}`}>{b.value != null ? b.value : "?"}{b.state === "mine" ? t("gm.dd.yours") : ""}</span>
    </div>
  );
}

const STEP_KEYS = ["pick", "open", "offer", "final", "done"];

function Board({ room, send, msLeft }) {
  const { t, tp } = useLang();
  const step = (p) => (STEP_KEYS.includes(p) ? t(`gm.dsd.step.${p}`) : "");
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
    <section aria-label={t("gm.dsd.board_aria")}>
      <div className="ax-bar" aria-live="polite">
        <span>
          {finished ? t("gm.dsd.final")
            : phase === "pick" ? t("gm.dd.pick")
            : phase === "open" ? tp("gm.dd.open", v.left, { round: v.round, rounds: v.rounds, left: v.left })
            : phase === "offer" ? t("gm.dd.calling", { round: v.round, rounds: v.rounds })
            : phase === "final" ? t("gm.dd.two_left")
            : t("gm.dsd.locked_wait")}
        </span>
        <span>{!finished && secs != null ? `${Math.floor(secs / 60)}:${String(secs % 60).padStart(2, "0")}` : ""}{!finished ? ` · ${t("gm.dd.opened", { n: opened })}` : ""}</span>
      </div>

      {!finished && phase === "offer" && v.offer && (
        <div className="ax-result dd-offer" role="dialog" aria-label={t("gm.dd.offer_aria")}>
          <p className="ax-eyebrow">{t("gm.dd.banker")}</p>
          <p className="dd-offer-text">{rich(t("gm.dd.offers"), { player: <strong>{v.offer.season} {v.offer.name}</strong> })}</p>
          <div className="dd-vault"><PlayerCard size="lg" interactive={false} player={v.offer.card} season={v.offer.season} /></div>
          <div className="ax-score">{v.offer.value}</div>
          <div className="ax-actions">
            <button type="button" className="ax-btn" onClick={() => act("deal")}>{t("gm.dd.deal")}</button>
            <button type="button" className="ax-btn ghost" onClick={() => act("dunk")}>{t("gm.dd.dunk")}</button>
          </div>
        </div>
      )}
      {!finished && phase === "final" && (
        <div className="ax-result dd-offer">
          <p className="ax-eyebrow">{t("gm.dd.last")}</p>
          <p className="dd-offer-text">{t("gm.dd.last_text")}</p>
          <div className="ax-actions">
            <button type="button" className="ax-btn" onClick={() => act("swap")}>{t("gm.dd.swap")}</button>
            <button type="button" className="ax-btn ghost" onClick={() => act("keep")}>{t("gm.dd.keep")}</button>
          </div>
        </div>
      )}
      {!finished && phase === "done" && v.result && (
        <div className="ax-result">
          <p className="ax-eyebrow">{t("gm.dsd.finished")}</p>
          <div className="dd-vault"><PlayerCard size="sm" interactive={false} player={v.result.card} season={v.result.season} /></div>
          <div className="ax-score">{v.result.score}</div>
          <p className="ax-note">{t("gm.dsd.others_playing")}</p>
        </div>
      )}

      <div className="dd-grid" role="group" aria-label={t("gm.dd.boxes_aria")}>
        {v.boxes.map((b) => (
          <Box key={b.i} b={b} onClick={!finished && ((phase === "pick" && b.state === "closed") || (phase === "open" && b.state === "closed")) ? () => act(phase === "pick" ? "pick" : "open", b.i) : undefined} />
        ))}
      </div>

      <ol className="hr-board" aria-label={t("gm.dsd.players_aria")}>
        {room.players.map((p) => {
          const o = g.others[p.pid];
          const r = results?.[p.pid];
          return (
            <li key={p.pid} className={r?.winner ? "win" : ""}>
              <strong>{r?.winner ? <><CrownIcon size={14} /> </> : null}{names[p.pid]}{p.pid === room.you ? ` ${t("gm.dsd.you")}` : ""}<ConnPill player={p} /></strong>
              <span className="ax-note">
                {r ? t("gm.dsd.end_line", { season: r.end.season, name: r.end.name, route: r.end.route === "deal" ? t("gm.dsd.end_deal", { r: r.end.round }) : r.end.route === "swap" ? t("gm.dsd.end_swap") : r.end.route === "keep" ? t("gm.dsd.end_keep") : r.end.route }) : p.pid === room.you ? step(phase) : o?.done ? t("gm.dsd.o_done") : o?.phase === "open" ? t("gm.dsd.o_open", { step: step(o.phase), n: o.opened }) : step(o?.phase)}
              </span>
              <span className="hr-pts">{r ? r.score : ""}</span>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
