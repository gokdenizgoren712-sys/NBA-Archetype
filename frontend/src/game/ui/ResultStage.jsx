import GameStage from "./GameStage";
import { useLang } from "../../contexts/LanguageContext";
import { rich } from "../../i18n/rich";
import { tEngine } from "../engineText";
import "./result.css";
import "./result-basketball.css";
import PillarBars from "./PillarBars";
import { computePlayerFit } from "../lineupScore";
import { POSITIONS, BENCH_SLOTS } from "../positions";
import { BASE_MINUTES, MINUTE_FLEX } from "../seasonSim";
import { ARCHETYPE_COLOR } from "../../constants/archetypeColors";

// Sonuç sayfası (mockup 3e / mobil 12g): Lineup Fit + Five Pillars | rotasyon, altta kaydet · paylaş · simüle et.
// Sezon motoru (sim) ScoreReveal'da kuruluyor; burada yalnız idle ekranı çiziliyor.
const GRADE_TONE = { S: "var(--sb-special)", A: "var(--sb-good)", B: "var(--sb-pos-pg)", C: "var(--sb-warn)", D: "var(--sb-bad-2)" };
const partTone = (v) => (v >= 75 ? "var(--sb-good)" : v >= 55 ? "var(--sb-warn)" : "var(--sb-warn-2)");
const posOf = (i) => (i < 5 ? POSITIONS[i] : i === 5 ? "6TH" : `B${i - 4}`);

export default function ResultStage({
  fit, simEra, grade, pct, refLine, chemBonus, primaryCount, lineup, sim, enableRealHistory,
  saveUI, onShare, onReset, loggedIn,
}) {
  const { t, tp } = useLang();
  const g = GRADE_TONE[grade] || "var(--sb-muted)";
  const parts = [
    [t("gm.res.quality"), Math.round((fit.avgQuality || 0) * 100), "45%"],
    [t("gm.res.coverage"), Math.round((fit.coverage || 0) * 100), "40%"],
    [t("gm.res.chemistry"), Math.round((fit.roleFit || 0) * 100), "15%"],
  ];
  const roster = [...POSITIONS, ...BENCH_SLOTS].map((k) => lineup[k]).filter(Boolean);
  const { minutes, minuteBank, simMode, rhStep, rhSeasons, rhSchedule, rhLoading, rhError, visibleRhTeams, leagueLoading } = sim;
  const history = simMode === "history";
  const picking = history && rhStep !== "ready";

  return (
    <GameStage sport="basketball" className="sb-result sb-skin">
      <div className="sb-res-cols">
        <div className="sb-res-left">
          <section className="sb-panel sb-fit" style={{ "--g": g }}>
            <span className="sb-mono eyebrow" style={{ color: g }}>
              {t("gm.res.eyebrow")}{simEra ? t("gm.res.built_for", { era: t(`gm.era.${simEra.id}.label`).toUpperCase() }) : ""}
            </span>
            <span className="grade" style={{ color: g }}>{grade}</span>
            <div className="score"><b>{pct}</b><i>/ 100</i></div>
            {refLine && <span className="ref">{refLine}</span>}
            {chemBonus > 0 && <span className="chem">{tp("gm.res.chem", primaryCount, { b: Math.round(chemBonus * 100) })}</span>}
            <div className="parts">
              {parts.map(([l, v, w]) => (
                <div key={l}><b style={{ color: partTone(v) }}>{v}</b><span>{l}</span><i>{t("gm.res.weight", { w })}</i></div>
              ))}
            </div>
          </section>
          <PillarBars fit={fit} simEra={simEra} />
        </div>

        <section className="sb-panel sb-roster-edit">
          <div className="head">
            <h2 className="sb-card-title">{t("gm.res.roster")}</h2>
            <span className="sb-mono bank" style={{ color: minuteBank > 0 ? "var(--sb-good)" : "var(--sb-muted)" }}>
              {minuteBank > 0 ? t("gm.res.bank", { n: minuteBank }) : t("gm.res.full")}
            </span>
          </div>

          {enableRealHistory && (
            <div className="sb-modetabs" role="tablist" aria-label={t("gm.res.mode_aria")}>
              {[["quick", t("gm.res.quick")], ["history", t("gm.res.history")]].map(([k, l]) => (
                <button key={k} type="button" role="tab" aria-selected={simMode === k} disabled={leagueLoading}
                  onClick={() => sim.setSimMode(k)}>{l}</button>
              ))}
            </div>
          )}

          {picking ? (
            <div className="sb-rhpick">
              <p>{t("gm.res.rh_intro", { era: simEra ? t(`gm.era.${simEra.id}.label`) : "" })}</p>
              {rhError && <p className="err">{tEngine(t, rhError)}</p>}
              {rhStep === "season" && (
                <div className="grid">
                  {rhSeasons.map((s) => <button key={s} type="button" disabled={rhLoading || leagueLoading} onClick={() => sim.pickRhSeason(s)}>{s}</button>)}
                  {rhSeasons.length === 0 && <p>{t("gm.res.no_seasons")}</p>}
                </div>
              )}
              {rhStep === "team" && (
                <>
                  <button type="button" className="back" disabled={leagueLoading} onClick={sim.backToSeasons}>{t("gm.res.back")}</button>
                  <div className="grid teams">
                    {visibleRhTeams.map((tm) => (
                      <button key={tm.abbr} type="button" disabled={rhLoading || leagueLoading} onClick={() => sim.pickRhTeam(tm.abbr)}>
                        <b>{tm.abbr}</b><span>{tm.wins}-{tm.losses}</span>
                      </button>
                    ))}
                  </div>
                </>
              )}
              {rhLoading && <p>{t("gm.res.loading")}</p>}
            </div>
          ) : (
            <>
              {history && rhSchedule && (
                <div className="sb-standin">
                  <span>{rich(t("gm.res.standin", { w: rhSchedule.wins, l: rhSchedule.losses }), { team: <b>{rhSchedule.season} {rhSchedule.team}</b> })}</span>
                  <button type="button" onClick={sim.changeTeam} disabled={leagueLoading}>{t("gm.res.change")}</button>
                </div>
              )}
              <div className="sb-rot">
                {roster.map((p, i) => {
                  const f = computePlayerFit(p, simEra);
                  const q = Math.round((f.quality || 0) * 100);
                  const m = minutes[i] ?? 0, base = BASE_MINUTES[i] ?? 13;
                  const hex = q >= 65 ? "var(--sb-warn)" : "var(--sb-bad)";
                  return (
                    <div key={p.PLAYER_NAME} className="r">
                      <span className={`pos${i < 5 ? " st" : ""}`}>{posOf(i)}</span>
                      <span className="who">
                        <b>{p.PLAYER_NAME}</b>
                        <em style={{ color: ARCHETYPE_COLOR[p.primary_arch] || "var(--sb-text-3)" }}>{p.primary_arch}</em>
                      </span>
                      <span className="bar"><i style={{ width: `${q}%`, background: hex }} /></span>
                      <span className="q" style={{ color: hex }}>{q}</span>
                      <span className="step">
                        <button type="button" aria-label={t("gm.res.fewer", { name: p.PLAYER_NAME })} onClick={() => sim.bumpMinute(i, -1)}
                          disabled={m <= Math.max(6, base - MINUTE_FLEX)}>−</button>
                        <b>{m}</b>
                        <button type="button" aria-label={t("gm.res.more", { name: p.PLAYER_NAME })} onClick={() => sim.bumpMinute(i, 1)}
                          disabled={m >= base + MINUTE_FLEX || minuteBank <= 0}>+</button>
                      </span>
                    </div>
                  );
                })}
              </div>
              <p className="sb-rot-note">{t("gm.res.rot_note")}</p>
            </>
          )}
        </section>
      </div>

      <div className="sb-res-actions">
        <div className="save">{loggedIn ? saveUI : <span className="note">{t("gm.sg.signin_save")}</span>}</div>
        <button type="button" className="sb-btn" onClick={onShare}>{t("gm.sg.share_card")}</button>
        <button type="button" className="sb-btn" onClick={onReset}>{t("gm.res.again")}</button>
        <button type="button" className="sb-btn solid cta md" onClick={sim.run}
          disabled={picking || (history && !rhSchedule) || leagueLoading}>
          {leagueLoading ? t("gm.res.building") : history && rhSchedule ? t("gm.res.sim_team", { team: rhSchedule.team }) : t("gm.res.sim")}
        </button>
      </div>
    </GameStage>
  );
}
