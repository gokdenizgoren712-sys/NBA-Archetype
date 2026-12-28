import { useState } from "react";
import GameStage from "./GameStage";
import { useLang } from "../../contexts/LanguageContext";
import { rich } from "../../i18n/rich";
import { tEngine } from "../engineText";
import PlayoffBracket from "../PlayoffBracketView";
import { computeLeagueAwards } from "../seasonSim";
import { buildConferenceStandings, computeUserPlayoffStatLines } from "../playoffBracket";
import "./result.css";
import "./season.css";

// Sezon sonucu (mockup 3f): "FINAL RECORD · #n SEED" + büyük rekor + playoff'lara geçiş,
// altında puan durumu | playoff ağacı. Quick Sim'de lig kurulmaz: sol panel playoff merdiveni,
// sağ panel sezon ödülleri ve kadro istatistikleri olur. Mantık useSeasonSim'den gelir.
export default function SeasonResult({ sim, players, bench, noSave, onReset, extra = null }) {
  const { t } = useLang();
  const {
    result, revealGames, revealRounds, stage, dynasty, league, leagueWarning, leagueLoading, bracket, rhTitleWon,
    rhActive, rhSchedule, shownWins, shownLosses, shownRealWins, shownRealLosses, month,
    run, defend, startBracket, updateBracket,
  } = sim;
  const [statView, setStatView] = useState("regular");
  const [confTab, setConfTab] = useState(null);
  if (!result) return null;

  const nGames = result.gameLog.length;
  const halfway = Math.ceil(nGames / 2);
  const done = stage === "done";
  const leagueReady = !!(league && rhSchedule && league.teamsBuilt >= 20);
  const standings = leagueReady ? buildConferenceStandings(league.teamSeasons, rhSchedule.team, result.wins, result.losses) : null;
  // RH'de seed gerçek konferans sıralamasından türer; lig kurulmadıysa hiç seed gösterme.
  const displaySeed = rhActive
    ? (standings ? [...standings.East, ...standings.West].find((e) => e.isUser)?.seed ?? null : null)
    : result.seed;

  // Verdict (Rewrite History): nihai rekor, gerçek takımın gerçek sezonuyla.
  let verdict = null;
  if (done && result.gameSchedule?.length > 0) {
    const realWins = result.gameSchedule.filter((g) => g.realTeamPts > g.realOppPts).length;
    const realLosses = result.gameSchedule.length - realWins;
    const delta = result.wins - realWins;
    verdict = {
      tone: delta > 0 ? "good" : delta < 0 ? "bad" : "even",
      word: delta > 0 ? t("gm.sr.v.up") : delta < 0 ? t("gm.sr.v.down") : t("gm.sr.v.even"),
      real: t("gm.sr.v.real", { team: result.realTeam, w: realWins, l: realLosses }),
    };
  }

  const banner = rhActive ? t("gm.sr.banner.rh")
    : dynasty.titles >= 3 ? t("gm.sr.banner.three")
    : result.champion && dynasty.titles === 2 ? t("gm.sr.banner.b2b")
    : result.champion ? t("gm.sr.banner.champ") : tEngine(t, result.resultLabel);
  const canDefend = done && (rhActive ? rhTitleWon : result.champion) && dynasty.titles < 3;

  // Playoff merdiveni yalnız Quick Sim'de (RH'de playofflar gerçek bracket'ten oynanır).
  const ladder = !rhActive && result.madePlayoffs && (stage === "playoffs" || done)
    ? result.playoffRounds.slice(0, revealRounds) : [];

  const awardsAll = leagueReady ? computeLeagueAwards([
    { abbr: rhSchedule.team, players, bench, statLines: result.statLines, wins: result.wins },
    ...Object.entries(league.teamSeasons).map(([abbr, s]) => ({
      abbr, players: league.rosterByAbbr[abbr]?.starters, bench: league.rosterByAbbr[abbr]?.bench, statLines: s.statLines, wins: s.wins,
    })),
  ]) : [];

  const playoffStatLines = bracket ? computeUserPlayoffStatLines(bracket) : [];
  const showingPlayoffs = statView === "playoffs" && playoffStatLines.length > 0;
  const lines = showingPlayoffs ? playoffStatLines : result.statLines;
  const regByName = Object.fromEntries((result.statLines || []).map((l) => [l.name, l]));
  const tot = (k) => +(lines || []).reduce((a, l) => a + (l[k] || 0), 0).toFixed(1);
  const fg3s = (lines || []).filter((l) => l.fg3 != null);
  const fg3avg = fg3s.length ? Math.round(fg3s.reduce((a, l) => a + l.fg3, 0) / fg3s.length) : null;

  const userConf = standings ? (standings.West.some((t) => t.isUser) ? "West" : "East") : null;
  const activeConf = confTab || userConf;

  const StatsPanel = (
    <section className="sb-panel sb-sr-stats">
      <div className="head">
        <h2 className="sb-card-title">{leagueReady ? t("gm.sr.roster_stats") : t("gm.sr.season_awards")}</h2>
        {playoffStatLines.length > 0 && (
          <div className="sb-modetabs" role="tablist">
            {[["regular", t("gm.sr.regular")], ["playoffs", t("gm.sr.playoffs")]].map(([k, l]) => (
              <button key={k} type="button" role="tab" aria-selected={statView === k} onClick={() => setStatView(k)}>{l}</button>
            ))}
          </div>
        )}
      </div>
      {!leagueReady && (result.awards?.length > 0
        ? <ul className="awards">{result.awards.map((a, i) => <li key={i}>{tEngine(t, a)}</li>)}</ul>
        : <p className="sb-sr-note">{t("gm.sr.no_hw")}</p>)}
      {lines?.length > 0 && (
        <div className="tbl">
          <div className="row head"><span>{t("gm.sr.th.player")}</span><span>{t("gm.sr.th.pts")}</span><span>{t("gm.sr.th.reb")}</span><span>{t("gm.sr.th.ast")}</span><span>{t("gm.sr.th.stl")}</span><span>{t("gm.sr.th.blk")}</span><span>{showingPlayoffs ? t("gm.sr.th.gp") : t("gm.sr.th.fg3")}</span></div>
          {lines.map((l, i) => {
            const reg = showingPlayoffs ? regByName[l.name] : null;
            const d = reg != null ? +(l.pts - reg.pts).toFixed(1) : null;
            return (
              <div key={i} className={`row${l.bench ? " bench" : ""}`}>
                <span>{l.bench ? "· " : ""}{l.name?.split(" ").slice(-1)[0]}</span>
                <span>{l.pts}{d != null && Math.abs(d) >= 0.5 && <em className={d > 0 ? "up" : "dn"}>{d > 0 ? "▲" : "▼"}{Math.abs(d)}</em>}</span>
                <span>{l.reb}</span><span>{l.ast}</span><span>{l.stl ?? "—"}</span><span>{l.blk ?? "—"}</span>
                <span>{showingPlayoffs ? l.games : l.fg3 != null ? `${l.fg3}%` : "—"}</span>
              </div>
            );
          })}
          <div className="row tot"><span>{t("gm.sr.team")}</span><span>{tot("pts")}</span><span>{tot("reb")}</span><span>{tot("ast")}</span><span>{tot("stl")}</span><span>{tot("blk")}</span><span>{showingPlayoffs ? "" : fg3avg != null ? `${fg3avg}%` : "—"}</span></div>
        </div>
      )}
    </section>
  );

  return (
    <GameStage sport="basketball" className="sb-skin sb-season sb-sr">
      <header className="sb-sr-hero">
        <div className="rec">
          <span className="sb-mono eyebrow">
            {!done || revealGames < nGames ? t("gm.sr.eyebrow_reg", { month: month ? t(`gm.mo.${month}`) : "" }) : `${t("gm.sr.eyebrow_final")}${displaySeed ? t("gm.sr.seed", { n: displaySeed }) : ""}`}
            {dynasty.year > 1 ? t("gm.sr.year", { n: dynasty.year }) : ""}
          </span>
          <span className="big">{shownWins}<s>–</s>{shownLosses}</span>
        </div>
        <div className="mid">
          <div className="bar"><i style={{ width: `${(revealGames / nGames) * 100}%` }} /></div>
          {revealGames >= nGames ? (
            <p>
              {rich(t("gm.sr.streak"), { w: <b className="good">{t("gm.sr.win", { n: result.bestStreak })}</b>, l: <b className="bad">{t("gm.sr.loss", { n: result.worstSkid })}</b> })}
              {verdict && <>{rich(t("gm.sr.verdict", { real: verdict.real }), { word: <b className={verdict.tone === "good" ? "good" : verdict.tone === "bad" ? "bad" : ""}>{verdict.word}</b> })}</>}
            </p>
          ) : result.gameSchedule?.length > 0 && revealGames > 0 ? (
            <p>{rich(t("gm.sr.real_now", { team: result.realTeam }), { real: <b>{shownRealWins}–{shownRealLosses}</b>, me: <b className="me">{shownWins}–{shownLosses}</b> })}</p>
          ) : <p>{t("gm.sr.simming")}</p>}
          {done && !rhActive && <p className="banner">{banner}{result.seasonScore != null ? t("gm.sr.score", { n: result.seasonScore }) : ""}</p>}
          {revealGames >= nGames && !result.madePlayoffs && (
            <p className="bad">{t("gm.sr.missed", { need: halfway, w: result.wins })}</p>
          )}
        </div>
        <div className="cta">
          {done && leagueReady && !bracket && (
            <button type="button" className="sb-btn solid cta md" disabled={leagueLoading} onClick={startBracket}>{t("gm.sr.play_po")}</button>
          )}
          {canDefend && (
            <button type="button" className="sb-btn solid cta md" disabled={leagueLoading} onClick={defend}>
              {leagueLoading ? t("gm.sr.advancing") : t("gm.sr.defend", { n: dynasty.year + 1 })}
            </button>
          )}
        </div>
      </header>

      {done && leagueWarning && <p className="sb-sr-warn">{tEngine(t, leagueWarning)}</p>}

      <div className="sb-sr-cols">
        {leagueReady ? (
          <section className="sb-panel sb-standings">
            <div className="head">
              <h2 className="sb-card-title">{activeConf === "West" ? t("gm.sr.conf_west") : t("gm.sr.conf_east")}</h2>
              <div className="sb-modetabs" role="tablist">
                {[["West", t("gm.sr.west")], ["East", t("gm.sr.east")]].map(([k, l]) => (
                  <button key={k} type="button" role="tab" aria-selected={activeConf === k} onClick={() => setConfTab(k)}>{l}</button>
                ))}
              </div>
            </div>
            {standings[activeConf].map((tm) => (
              <div key={tm.abbr} className={`r${tm.isUser ? " me" : ""}`}>
                <span className="seed">{tm.seed}</span><span className="ab">{tm.abbr}</span><span className="rc">{tm.wins}-{tm.losses}</span>
              </div>
            ))}
          </section>
        ) : (
          <section className="sb-panel sb-ladder">
            <h2 className="sb-card-title">{t("gm.sr.po_title")}</h2>
            {ladder.length === 0 && <p className="sb-sr-note">{result.madePlayoffs ? t("gm.sr.po_after") : t("gm.sr.po_none")}</p>}
            {ladder.map((rd, i) => (
              <div key={i} className="rd">
                <span className="lb">{tEngine(t, rd.label)}</span><span className="op">{t("gm.sr.vs_rated", { n: Math.round(rd.opp * 100) })}</span>
                <b className={rd.won ? "good" : "bad"}>{rd.won ? t("gm.sr.w") : t("gm.sr.l")} {rd.w}–{rd.l}</b>
              </div>
            ))}
          </section>
        )}

        {leagueReady ? (
          <section className="sb-panel sb-bracketbox">
            {bracket ? <PlayoffBracket bracket={bracket} onUpdate={updateBracket} />
              : <p className="sb-sr-note">{t("gm.sr.bracket_note")}</p>}
          </section>
        ) : StatsPanel}
      </div>

      {done && leagueReady && (
        <div className="sb-sr-cols">
          {StatsPanel}
          <section className="sb-panel sb-sr-awards">
            <h2 className="sb-card-title">{t("gm.sr.league_awards")}</h2>
            <ul className="awards">{awardsAll.map((a, i) => <li key={i}>{a.icon} {tEngine(t, a.label)} — {a.name} <em>({a.team})</em></li>)}</ul>
          </section>
        </div>
      )}

      {done && result.gameSchedule?.length > 0 && (
        <section className="sb-panel sb-sr-log">
          <h2 className="sb-card-title">{t("gm.sr.log", { team: result.realTeam, season: result.realSeason })}</h2>
          <div className="list">
            {result.gameSchedule.map((g, i) => (
              <div key={i} className="g">
                <span className="n">{g.gameNum}</span><span className="vs">{g.isHome ? t("gm.sr.vs") : "@"}</span><span className="op">{g.opponent}</span>
                <span className="sc">{g.realTeamPts}-{g.realOppPts}</span><b className={g.won ? "good" : "bad"}>{g.won ? t("gm.sr.w") : t("gm.sr.l")}</b>
              </div>
            ))}
          </div>
        </section>
      )}

      {done && result.tagNotes?.length > 0 && (
        <section className="sb-panel sb-sr-tags">
          <h2 className="sb-card-title">{t("gm.sr.tags")}</h2>
          <ul className="awards">{result.tagNotes.map((n, i) => <li key={i}>{tEngine(t, n)}</li>)}</ul>
        </section>
      )}

      {done && extra}

      {done && (
        <div className="sb-res-actions">
          <div className="save"><span className="note">{noSave ? t("gm.sr.run_note_nosave") : t("gm.sr.run_note")}</span></div>
          <button type="button" className="sb-btn" disabled={leagueLoading} onClick={run}>{t("gm.sr.run")}</button>
          {onReset && <button type="button" className="sb-btn solid" onClick={onReset}>{t("gm.sr.play_again")}</button>}
        </div>
      )}
    </GameStage>
  );
}
