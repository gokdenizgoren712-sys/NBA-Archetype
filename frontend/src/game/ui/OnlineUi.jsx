import { VersusFrame, TitleBlock } from "./VersusUi";
import { useLang } from "../../contexts/LanguageContext";
import { RulesStrip, WaitLine } from "./RoomUi";
import "./room.css";
import "./online.css";

// Online ekranları (The Board ve Live). Saf sunum: ağ ve WebSocket sayfada kalır.
// Spor bağımsız: basketbol şimdi, futbol aynı bileşenleri kullanabilir (sunucu tarafı hazır olunca).

export function OnlineTabs({ tab, onTab }) {
  const { t } = useLang();
  return (
    <div className="sb-on-tabs" role="group" aria-label={t("gm.on.opp_aria")}>
      <button type="button" aria-pressed={tab === "board"} onClick={() => onTab("board")}>{t("gm.on.board")}<i>{t("gm.on.board_sub")}</i></button>
      <button type="button" aria-pressed={tab === "live"} onClick={() => onTab("live")}>{t("gm.on.live")}<i>{t("gm.on.live_sub")}</i></button>
    </div>
  );
}

/** The Board (6w): ilk 25 + skorla arama + seçili önizleme. */
export function OnlineBoard({
  sport, sportLabel, tab, onTab, lookup, onLookup, entries, loading, isFiltering, selected, onSelect,
  eraLabel, onChallenge, challenging, challengeLabel, roster, blindNote, notice,
}) {
  const { t } = useLang();
  return (
    <VersusFrame sport={sport}>
      <TitleBlock eyebrow={t("gm.on.eyebrow_board", { sport: sportLabel })} title={t("gm.on.pick_a")} accent={t("gm.on.roster")}
        right={<div style={{ display: "flex", gap: 12, flexWrap: "wrap", alignItems: "center" }}>
          <OnlineTabs tab={tab} onTab={onTab} />
          <input className="sb-on-lookup" type="number" min={0} max={100} placeholder={t("gm.on.lookup_ph")} aria-label={t("gm.on.lookup_aria")}
            value={lookup} onChange={(e) => onLookup(e.target.value)} />
        </div>} />
      {notice && <p className="sb-room-err" role="alert" style={{ margin: 0 }}>{notice}</p>}
      <div className="sb-on-grid">
        <section className="sb-panel sb-on-table">
          <div className="sb-on-th"><span>{isFiltering ? "" : "#"}</span><span>{t("gm.on.th_player")}</span><span>{t("gm.on.th_era")}</span><span>{t("gm.on.th_score")}</span></div>
          <div className="sb-on-rows">
            {loading && [...Array(8)].map((_, i) => <div key={i} className="sb-on-skel" />)}
            {!loading && entries.length === 0 && (
              <div className="sb-on-empty">{isFiltering ? t("gm.on.none_exact", { n: lookup }) : t("gm.on.none")}</div>
            )}
            {!loading && entries.map((e, i) => (
              <button key={`${e.id}-${i}`} type="button" className={`sb-on-tr${selected?.i === i ? " on" : ""}`} aria-pressed={selected?.i === i} onClick={() => onSelect({ ...e, i })}>
                <span className="rk">{isFiltering ? "" : i + 1}</span>
                <span className="nm">{e.username}</span>
                <span className="era">{eraLabel(e)}</span>
                <span className="sc">{e.pct}</span>
              </button>
            ))}
          </div>
        </section>
        <aside className={`sb-on-side${selected ? " hot" : ""}`}>
          {selected ? (
            <>
              <span className="k">{t("gm.on.selected")}{!isFiltering ? ` · #${selected.i + 1}` : ""}</span>
              <h2>{selected.username}</h2>
              <div className="sb-on-chips">
                {eraLabel(selected) && <span>{eraLabel(selected)}</span>}
                <span className="mute">{t("gm.on.cap100")}</span>
                {selected.wins != null && <span className="mute">{t("gm.on.wins", { n: selected.wins })}</span>}
                {selected.season_result && <span className="mute">{selected.season_result}</span>}
              </div>
              <div className="sb-on-roster">
                {roster.map((p, i) => <div key={`${p.name}-${i}`}><b>{p.slot}</b><span style={{ color: i < 5 ? "var(--sb-text)" : "var(--sb-text-2)" }}>{p.name}</span></div>)}
              </div>
              <p>{blindNote}</p>
            </>
          ) : (
            <div className="sb-on-roster empty" style={{ flex: 1 }}>{t("gm.on.pick_prompt")}</div>
          )}
          <button type="button" className="sb-btn solid" disabled={!selected || challenging} onClick={onChallenge}>
            {challenging ? t("gm.on.starting") : challengeLabel}
          </button>
        </aside>
      </div>
    </VersusFrame>
  );
}

/** Live: başlangıç, arama, eşleşme bulundu (6j, 6k, 6l). */
export function OnlineLive({ sport, sportLabel, tab, onTab, state, elapsed, queueSize, opponent, me, rulesLine, onFind, onCancel, onAccept, notice, signedIn, onSignIn }) {
  const { t } = useLang();
  const mm = Math.floor(elapsed / 60), ss = String(elapsed % 60).padStart(2, "0");
  if (state === "searching") {
    return (
      <VersusFrame sport={sport}>
        <div className="sb-room sb-on-center">
          <p className="sb-mono eyebrow">{t("gm.on.eyebrow_opp", { sport: sportLabel })}</p>
          <div className="sb-on-ring" aria-hidden="true"><i /><i /><i /><b>{mm}:{ss}</b></div>
          <h1>{t("gm.on.finding_a")} <span className="sb-accent">{t("gm.on.finding_b")}</span></h1>
          <p className="lede">{t("gm.on.matched_next")}</p>
          <div className="sb-on-stats">
            <div className="sb-on-stat"><span>{t("gm.on.in_queue")}</span><b>{queueSize ?? "—"}</b></div>
            <div className="sb-on-stat"><span>{t("gm.on.searching")}</span><b>{mm}:{ss}</b></div>
          </div>
          <RulesStrip>{rulesLine}</RulesStrip>
          <div className="sb-room-actions"><button type="button" className="sb-btn ghost" onClick={onCancel}>{t("gm.on.cancel")}</button></div>
        </div>
      </VersusFrame>
    );
  }
  if (state === "found" && opponent) {
    const rec = [opponent.games != null ? t("gm.on.games", { n: opponent.games }) : t("gm.on.new_challenger"), opponent.best != null ? t("gm.on.best", { n: opponent.best }) : null].filter(Boolean).join(" · ");
    return (
      <VersusFrame sport={sport}>
        <div className="sb-room">
          <p className="sb-mono eyebrow">{t("gm.on.eyebrow_opp", { sport: sportLabel })}</p>
          <h1>{t("gm.on.match")} <span className="sb-accent">{t("gm.on.found")}</span></h1>
          <div className="sb-room-seats">
            <div className="sb-seatcard s1"><span className="av">{(me || "?")[0].toUpperCase()}</span><div><span className="nm">{me} <small>· {t("gm.on.you")}</small></span><span className="st">● {t("gm.room.ready")}</span></div></div>
            <span className="vs">VS</span>
            <div className="sb-seatcard s2"><span className="av">{(opponent.username || "?")[0].toUpperCase()}</span><div style={{ minWidth: 0 }}><span className="nm">{opponent.username}</span><span className="st">● {rec}</span></div></div>
          </div>
          <RulesStrip>{rulesLine}</RulesStrip>
          <div className="sb-room-actions"><button type="button" className="sb-btn solid cta md" onClick={onAccept}>{t("gm.on.enter")}</button><button type="button" className="sb-btn ghost" onClick={onCancel}>{t("gm.on.leave")}</button></div>
        </div>
      </VersusFrame>
    );
  }
  return (
    <VersusFrame sport={sport}>
      <TitleBlock eyebrow={t("gm.on.eyebrow_live", { sport: sportLabel })} title={t("gm.on.play_a")} accent={t("gm.on.real")} right={<OnlineTabs tab={tab} onTab={onTab} />} />
      <div className="sb-room" style={{ justifyContent: "flex-start", margin: 0, maxWidth: 820 }}>
        <p className="lede">{t("gm.on.lede")}</p>
        <RulesStrip>{rulesLine}</RulesStrip>
        {notice && <p className="sb-room-err" role="alert">{notice}</p>}
        <div className="sb-room-actions" style={{ justifyContent: "flex-start" }}>
          {signedIn
            ? <button type="button" className="sb-btn solid cta md" onClick={onFind}>{t("gm.on.find")}</button>
            : <button type="button" className="sb-btn solid cta md" onClick={onSignIn}>{t("gm.on.signin_play")}</button>}
        </div>
        {!signedIn && <WaitLine>{t("gm.on.needs_account")}</WaitLine>}
      </div>
    </VersusFrame>
  );
}
