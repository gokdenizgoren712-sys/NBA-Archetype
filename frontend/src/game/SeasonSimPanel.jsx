// ── Sezon simülasyonu paneli (v3.5 Faz 1 → v3.6 Faz D+E) ─────────────────────
// Rotasyon/dakika editörü, maç maç akan sezon, playoff bracket'i,
// dynasty modu: şampiyonluğu savun → back-to-back → THREEPEAT.

import { useState } from "react";
import { computeLeagueAwards, BASE_MINUTES, MINUTE_FLEX } from "./seasonSim";
import { buildConferenceStandings, computeUserPlayoffStatLines } from "./playoffBracket";
import PlayoffBracket from "./PlayoffBracketView";
import { useAuth } from "../contexts/AuthContext";
import { useLang } from "../contexts/LanguageContext";
import { rich } from "../i18n/rich";
import { tEngine } from "./engineText";
import { CoachIcon, TrophyIcon, CrownIcon, PlayIcon, LoopIcon, DnaIcon, WheelIcon } from "./GameIcons";
import { useSeasonSim } from "./useSeasonSim";
import "./game.css";

// "Üst seviye simülasyon" şablonu (2026-08) — Rewrite History modundayken
// panelin TAMAMI (idle→running→done) bu altın kimliğe bürünür, sadece
// pre-sim banner'da değil (bkz. plan: docs/plans/fancy-cooking-gizmo.md).
const RH_ACCENT_STYLE = { "--accent": "#FFB11B", "--accent-a": "rgba(255,177,27,.10)", "--accent-line": "rgba(255,177,27,.35)" };

// Kendi sezon motorunu kuran eski kullanım (Same Screen / With a Friend bonus koşusu).
export default function SeasonSimPanel(props) {
  const { isLoggedIn, token } = useAuth();
  const { players, bench = [], simEra, fit, affinity01, coach = null, gameScoreId = null, fixedSeason = null, excludeTeam = null, noSave = false } = props;
  const sim = useSeasonSim({ players, bench, simEra, fit, affinity01, coach, gameScoreId, fixedSeason, excludeTeam, noSave, isLoggedIn, token });
  return <SeasonSimView sim={sim} {...props} />;
}

export function SeasonSimView({
  sim, hideIdle = false,
  players, simEra, fit, affinity01, bench = [], coach = null, gameScoreId = null, enableRealHistory = false,
  fixedSeason = null, excludeTeam = null, noSave = false,
}) {
  const { isLoggedIn } = useAuth();
  const { t, tp } = useLang();
  const eraLabel = t(`gm.era.${simEra.id}.label`);
  const {
    result, revealGames, revealRounds, stage, minutes, dynasty, leagueLoading, league, leagueWarning,
    bracket, rhTitleWon, simMode, rhStep, rhSeasons, rhSchedule, rhLoading, rhError,
    minuteBank, rhActive, visibleRhTeams, shownWins, shownLosses, shownRealWins, shownRealLosses, month,
    run, defend, startBracket, updateBracket, pickRhSeason, pickRhTeam, setSimMode, backToSeasons, changeTeam, bumpMinute,
  } = sim;
  // Faz D: "Season Awards" tablosunda Regular Season/Playoffs toggle.
  const [statView, setStatView] = useState("regular");   // "regular" | "playoffs"
  if (hideIdle && stage === "idle") return null;       // idle ekranını sonuç sayfası çiziyor

  return (
    <div className="g-panel p-4 space-y-3" style={rhActive ? RH_ACCENT_STYLE : undefined}>
      <div className="flex items-center justify-between">
        <div className="g-section-title nodot flex items-center gap-2">
          {rhActive ? (
            <span className="inline-flex items-center gap-1.5" style={{color:"var(--yamabuki)"}}>
              <DnaIcon size={12} />
              <span className="font-bold">{rhSchedule ? t("gm.ssp.rh_head", { team: rhSchedule.team, season: rhSchedule.season }) : t("gm.res.history")}</span>
            </span>
          ) : (
            <span>{t("gm.ssp.title")}</span>
          )}
          {stage!=="idle"&&dynasty.year>1&&<span className="text-[var(--text-muted)] normal-case">{t("gm.ssp.year", { n: dynasty.year })}</span>}
          {stage!=="idle"&&dynasty.titles>0&&(
            <span className="text-yamabuki flex items-center gap-0.5">
              {Array.from({length:Math.min(dynasty.titles,3)}).map((_,i)=><TrophyIcon key={i} size={12}/>)}
            </span>
          )}
        </div>
        <div className="flex items-center gap-1.5">
          {coach && (
            <span className="text-[12px] px-2 py-0.5 rounded-full inline-flex items-center gap-1" style={{color:"var(--text-muted)",border:"1px solid rgba(255,255,255,.12)"}}
              title={`${t("gm.ssp.coach_tip", { off: coach.off, def: coach.def })}${coach.champs ? t("gm.ssp.coach_champs", { n: coach.champs }) : ""}`}>
              <CoachIcon size={11} /> {coach.name.split(" ").slice(-1)[0]}
            </span>
          )}
          <span className={`text-[12px] px-1.5 py-0.5 rounded border ${simEra.bg} ${simEra.color}`}>{eraLabel}</span>
        </div>
      </div>

      {/* === IDLE: mod seçimi (Rewrite History) + rotasyon + başlat === */}
      {stage === "idle" && (
        <div className="space-y-3">
          {enableRealHistory && !fixedSeason && (
            <div className="g-seg">
              <button onClick={()=>setSimMode("quick")} disabled={leagueLoading}
                className={`g-seg-btn flex-1 justify-center disabled:opacity-40${simMode==="quick"?" on":""}`}>
                <WheelIcon size={12} /> <span>{t("gm.res.quick")}</span>
              </button>
              <button onClick={()=>setSimMode("history")} disabled={leagueLoading}
                className={`g-seg-btn flex-1 justify-center disabled:opacity-40${simMode==="history"?" on":""}`} style={simMode==="history"?{color:"var(--yamabuki)"}:undefined}>
                <DnaIcon size={12} /> <span>{t("gm.res.history")}</span>
              </button>
            </div>
          )}

          {simMode === "history" && rhStep !== "ready" ? (
            <div className="space-y-2.5">
              <p className="text-[13px] text-[var(--text-secondary)] leading-relaxed">
                {fixedSeason
                  ? (excludeTeam
                      ? rich(t("gm.ssp.intro_fixed_ex", { season: fixedSeason }), { team: <span className="text-yamabuki font-medium">{excludeTeam}</span> })
                      : t("gm.ssp.intro_fixed", { season: fixedSeason }))
                  : t("gm.ssp.intro_era", { era: eraLabel })}
              </p>
              {rhError && <p className="text-[13px] text-red-400">{tEngine(t, rhError)}</p>}

              {rhStep === "season" && (
                <div className="grid grid-cols-3 gap-1.5">
                  {rhSeasons.map(s => (
                    <button key={s} onClick={()=>pickRhSeason(s)} disabled={rhLoading || leagueLoading}
                      className="g-tile" style={{padding:"10px 6px","--accent":"#FFB11B","--accent-a":"rgba(255,177,27,.10)","--accent-line":"rgba(255,177,27,.35)"}}>
                      <div className="g-tile-title" style={{fontSize:12,color:"var(--yamabuki)"}}>{s}</div>
                    </button>
                  ))}
                  {rhSeasons.length === 0 && (
                    <p className="col-span-3 text-[12px] text-[var(--text-faint)] italic">{t("gm.res.no_seasons")}</p>
                  )}
                </div>
              )}

              {rhStep === "team" && (
                <div className="space-y-2">
                  {!fixedSeason && (
                    <button onClick={backToSeasons} disabled={leagueLoading}
                      className="text-[12px] disabled:opacity-40" style={{color:"var(--text-muted)"}}>{t("gm.res.back")}</button>
                  )}
                  <div className="grid grid-cols-2 gap-1.5 max-h-64 overflow-y-auto pr-0.5">
                    {visibleRhTeams.map(tm => (
                      <button key={tm.abbr} onClick={()=>pickRhTeam(tm.abbr)} disabled={rhLoading || leagueLoading}
                        className="g-tile" style={{padding:"9px 8px","--accent":"#FFB11B","--accent-a":"rgba(255,177,27,.10)","--accent-line":"rgba(255,177,27,.35)"}}>
                        <div className="flex items-center justify-between">
                          <span className="g-tile-title" style={{fontSize:12}}>{tm.abbr}</span>
                          <span className="text-[12px] tabular-nums" style={{color:"var(--text-muted)"}}>{tm.wins}-{tm.losses}</span>
                        </div>
                      </button>
                    ))}
                  </div>
                </div>
              )}
              {rhLoading && <p className="text-[12px] text-[var(--text-muted)] text-center py-2">{t("gm.res.loading")}</p>}
            </div>
          ) : (
          <>
          {simMode === "history" && rhStep === "ready" && rhSchedule && (
            <div className="rounded-[var(--radius-frame)] p-3 flex items-center justify-between" style={{background:"rgba(255,177,27,.08)",border:"1px solid rgba(255,177,27,.3)"}}>
              <div>
                <div className="text-[12px]" style={{color:"var(--text-muted)"}}>{t("gm.ssp.standing")}</div>
                <div className="font-logo font-bold text-sm" style={{color:"var(--yamabuki)"}}>
                  {rhSchedule.season} {rhSchedule.team} <span className="font-normal text-[var(--text-muted)]">({rhSchedule.wins}-{rhSchedule.losses})</span>
                </div>
              </div>
              <button onClick={changeTeam} disabled={leagueLoading}
                className="text-[12px] disabled:opacity-40" style={{color:"var(--text-muted)"}}>{t("gm.res.change")}</button>
            </div>
          )}
          <p className="text-[13px] text-[var(--text-secondary)] leading-relaxed">
            {simMode==="history"
              ? rich(t("gm.ssp.desc_hist", { n: rhSchedule?.games?.length ?? 82 }), { defend: <span className="text-yamabuki font-medium">{t("gm.ssp.defend_w")}</span> })
              : rich(t("gm.ssp.desc_quick", { era: "{era}" }), { era: <span className={simEra.color}>{eraLabel}</span>, defend: <span className="text-yamabuki font-medium">{t("gm.ssp.defend_w")}</span>, three: <span className="text-yamabuki font-semibold">{t("gm.ssp.three_w")}</span> })}
            {t("gm.ssp.rot_tail")}
          </p>

          {/* Rotasyon / dakika editörü (Faz D) */}
          <div className="g-panel subtle p-2.5">
            <div className="flex items-center justify-between mb-1.5">
              <span className="text-[12px] text-[var(--text-secondary)]">{t("gm.ssp.rotation")}</span>
              <span className={`text-[12px] font-semibold ${minuteBank>0?"text-emerald-400":"text-[var(--text-muted)]"}`}>
                {minuteBank>0?t("gm.ssp.bank", { n: minuteBank }):t("gm.ssp.full")}
              </span>
            </div>
            <div className="space-y-1">
              {[...players, ...bench].map((p, i) => {
                const m = minutes[i] ?? 0;
                const base = BASE_MINUTES[i] ?? 13;
                const fat = m >= 39 ? "high" : m >= 37 ? "mild" : null;
                return (
                  <div key={i} className="flex items-center gap-2">
                    <span className={`text-[12px] w-7 shrink-0 font-bold ${i<5?"text-blue-400":"text-[var(--text-muted)]"}`}>{i<5?t("gm.ssp.st"):i===5?t("gm.ssp.sixth"):`B${i-4}`}</span>
                    <span className="text-[13px] text-white flex-1 truncate">{p.PLAYER_NAME?.split(" ").slice(-1)[0]}</span>
                    {fat&&<span className={`text-[12px] shrink-0 ${fat==="high"?"text-red-400":"text-yamabuki"}`}>{fat==="high"?t("gm.ssp.fat_high"):t("gm.ssp.fat_mild")}</span>}
                    {i<5&&m<=31&&<span className="text-[12px] text-emerald-400 shrink-0">{t("gm.ssp.fresh")}</span>}
                    <button onClick={()=>bumpMinute(i,-1)} disabled={m<=Math.max(6,base-MINUTE_FLEX)}
                      className="w-5 h-5 rounded-md text-xs leading-none disabled:opacity-25" style={{color:"var(--text-muted)",border:"1px solid rgba(255,255,255,.14)"}}>−</button>
                    <span className="text-[13px] font-bold tabular-nums w-6 text-center text-gray-200">{m}</span>
                    <button onClick={()=>bumpMinute(i,1)} disabled={m>=base+MINUTE_FLEX||minuteBank<=0}
                      className="w-5 h-5 rounded-md text-xs leading-none disabled:opacity-25" style={{color:"var(--text-muted)",border:"1px solid rgba(255,255,255,.14)"}}>+</button>
                  </div>
                );
              })}
            </div>
          </div>

          <button onClick={run}
            disabled={(simMode==="history" && !rhSchedule) || leagueLoading}
            className="aura-rating-btn w-full disabled:opacity-40" style={{minHeight:50,fontSize:17,textTransform:"uppercase"}}>
            {leagueLoading ? (
              <><span className="inline-block animate-spin"><WheelIcon size={16} /></span> {t("gm.ssp.building")}</>
            ) : simMode==="history" ? (
              <><DnaIcon size={16} /> {rhSchedule ? t("gm.ssp.sim_team", { team: rhSchedule.team }) : t("gm.ssp.sim")}</>
            ) : (
              <><PlayIcon size={16} /> {t("gm.ssp.sim")}</>
            )}
          </button>
          {leagueLoading && (
            <p className="text-[12px] text-center" style={{color:"var(--text-muted)"}}>
              {t("gm.ssp.scoring")}
            </p>
          )}
          {!isLoggedIn && (
            <p className="text-[12px] text-[var(--text-faint)] text-center">{t("gm.ssp.login")}</p>
          )}
          </>
          )}
        </div>
      )}

      {/* === SEZON AKIŞI === */}
      {stage !== "idle" && result && (() => {
        const nGames = result.gameLog.length;   // 82 sabit değil — bkz. animate() notu
        const halfway = Math.ceil(nGames / 2);
        // RH'de result.seed her zaman seasonSim.js'in İÇ senkron (82-maçlık
        // eşik tablosuna göre) tahmini — gerçek bracket'in konferans
        // sıralamasından türeyen seed'le ÇAKIŞMAYABİLİR (bkz. 2026-08 denetimi:
        // testte "#2 seed" başlığı, gerçek Western Conference tablosunda "#3"
        // çıkmıştı). RH'de lig kurulduysa gerçek standings'ten türeyen seed'i
        // göster; kurulmadıysa hiç seed gösterme (yanlış bir sayı vermektense).
        const displaySeed = rhActive
          ? (league && league.teamsBuilt >= 20 && rhSchedule
              ? (() => {
                  const st = buildConferenceStandings(league.teamSeasons, rhSchedule.team, result.wins, result.losses);
                  return [...st.East, ...st.West].find(e => e.isUser)?.seed ?? null;
                })()
              : null)
          : result.seed;
        return (
        <div className="space-y-3">
          {/* Running record */}
          <div className="text-center">
            <div className="text-[12px] text-[var(--text-secondary)] mb-1">
              {revealGames < nGames ? t("gm.ssp.eyebrow_reg", { month: month ? t(`gm.mo.${month}`) : "" }) : `${t("gm.ssp.final")}${displaySeed ? t("gm.ssp.seed", { n: displaySeed }) : ""}`}
            </div>
            <div className="g-season-record">
              {shownWins}<span>–</span>{shownLosses}
            </div>
            {revealGames >= nGames && (
              <div className="text-[12px] text-[var(--text-muted)] mt-1">
                {rich(t("gm.ssp.streak"), { w: <span className="text-emerald-400">{t("gm.sr.win", { n: result.bestStreak })}</span>, l: <span className="text-red-400">{t("gm.sr.loss", { n: result.worstSkid })}</span> })}
              </div>
            )}
            {result.gameSchedule?.length > 0 && revealGames > 0 && revealGames < nGames && (
              <div className="text-[12px] mt-1" style={{color:"var(--text-muted)"}}>
                {rich(t("gm.sr.real_now", { team: result.realTeam }), { real: <span className="text-gray-300 font-semibold tabular-nums">{shownRealWins}–{shownRealLosses}</span>, me: <span className="font-semibold tabular-nums" style={{color:"var(--yamabuki)"}}>{shownWins}–{shownLosses}</span> })}
              </div>
            )}
          </div>

          {/* Progress bar */}
          <div className="g-bar-track" style={{height:7}}>
            <div className="g-season-progress" style={{ width: `${(revealGames / nGames) * 100}%` }} />
          </div>

          {/* Playoff kalifikasyonu */}
          {revealGames >= nGames && !result.madePlayoffs && (
            <div className="text-center py-1">
              <span className="font-logo text-[22px] font-bold" style={{ color: "#f87171" }}>{t("gm.ssp.missed")}</span>
              <p className="text-[12px] text-[var(--text-muted)] mt-0.5">{t("gm.ssp.needed", { need: halfway, w: result.wins })}</p>
            </div>
          )}

          {/* Playoff bracket — tur tur. Bu SENTETİK ladder (result.playoffRounds,
              "vs 73-rated" gibi kimliksiz rakipler) — Rewrite History'de HİÇ
              gösterilmesin (ne reveal sırasında ne "done"da): playofflar
              artık SADECE "Simulate Playoffs" tıklanınca, GERÇEK bracket
              üzerinden oynanıyor. animate()'in playoffs-reveal zamanlayıcısı
              hâlâ arka planda çalışır (stage sonunda "done"a döner), sadece
              bu blok görünmez olur. Quick Sim'de hiç değişmedi — o modun TEK
              playoff gösterimi hâlâ bu. */}
          {!rhActive && result.madePlayoffs && (stage === "playoffs" || stage === "done") && (
            <div className="space-y-1.5">
              <div className="g-season-h">{t("gm.sr.po_title")}</div>
              {result.playoffRounds.slice(0, revealRounds).map((rd, i) => (
                <div key={i} className="g-season-round">
                  <span className="r">{tEngine(t, rd.label)}</span>
                  <span className="o">{t("gm.sr.vs_rated", { n: Math.round(rd.opp * 100) })}</span>
                  <b style={{ color: rd.won ? "#4ade80" : "#f87171" }}>{rd.won ? t("gm.sr.w") : t("gm.sr.l")} {rd.w}–{rd.l}</b>
                </div>
              ))}
            </div>
          )}

          {/* Final banner — dynasty farkındalıklı (Faz E). Rewrite History'de
              result.champion/resultLabel SENTETİK playoff'tan geliyor — o
              artık HİÇ oynanmıyor/gösterilmiyor (bkz. yukarıdaki not), o
              yüzden "NBA CHAMPIONS"/"Lost in the X Round" gibi SOMUT bir
              tur iddiası göstermek gerçek bracket'le (aşağıda, Simulate
              Playoffs) çelişebiliyordu — RH'de nötr bir "Regular Season
              Complete" başlığına düşer, gerçek playoff sonucu SADECE
              aşağıdaki gerçek bracket'ten gelir. Dynasty/puan/THREEPEAT
              mekaniği (leaderboard skorlaması) altyapıda AYNEN çalışmaya
              devam ediyor — sadece YANILTICI görünür metin kaldırıldı. */}
          {stage === "done" && (
            <div className="g-season-final">
              <div className={`g-season-banner${!rhActive && result.champion ? " gold" : ""}`}>
                {rhActive ? t("gm.sr.banner.rh")
                  : dynasty.titles >= 3 ? <><CrownIcon size={28} /> {t("gm.sr.banner.three")}</>
                  : result.champion && dynasty.titles === 2 ? <><TrophyIcon size={24} /><TrophyIcon size={24} /> {t("gm.sr.banner.b2b")}</>
                  : result.champion ? <><TrophyIcon size={26} /> {t("gm.sr.banner.champ")}</>
                  : tEngine(t, result.resultLabel)}
              </div>
              {!rhActive && dynasty.ended && dynasty.titles > 0 && !result.champion && (
                <div className="text-[13px] text-yamabuki/90 mt-1">
                  {tp("gm.ssp.dynasty_over", dynasty.titles)}
                </div>
              )}
              <div className="text-[12px] text-[var(--text-muted)] mt-1">
                {rhActive ? (
                  <>{t("gm.ssp.rh_sub", { w: result.wins, l: result.losses })}</>
                ) : (
                  <>{rich(t("gm.ssp.season_score", { n: dynasty.year, score: "{score}" }), { score: <span className="text-white font-bold">{result.seasonScore}</span> })}
                    <span className="text-[var(--text-faint)]">{t("gm.ssp.wins_part", { w: result.wins })}{result.playoffGameWins > 0 ? t("gm.ssp.po_part", { n: result.playoffGameWins }) : ""}{result.champion ? t("gm.ssp.champ_part") : ""}</span>
                  </>
                )}
              </div>
            </div>
          )}

          {/* Lig kurulumu eksik/başarısız kaldıysa (bkz. leagueSim.js fetchJson notu) —
              stage her zaman görünür, league null bile olsa (o zaman League bloğu hiç
              render olmaz, uyarı TEK görsel ipucu olur). */}
          {stage === "done" && leagueWarning && (
            <div className="rounded-[var(--radius-frame)] p-3 text-[13px] leading-relaxed" style={{background:"rgba(248,113,113,.08)",border:"1px solid rgba(248,113,113,.3)",color:"#fca5a5"}}>
              {tEngine(t, leagueWarning)}
            </div>
          )}

          {/* Verdict — nihai rekor, gerçek takımın gerçek sezonuyla karşılaştırılır
              (2026-08 "üst seviye simülasyon" şablonu). Yeni fetch yok:
              result.gameSchedule'daki gerçek skorlardan türetilir. */}
          {stage === "done" && result.gameSchedule?.length > 0 && (() => {
            const realWins = result.gameSchedule.filter(g => g.realTeamPts > g.realOppPts).length;
            const realLosses = result.gameSchedule.length - realWins;
            const delta = result.wins - realWins;
            const verdictColor = delta > 0 ? "#34d399" : delta < 0 ? "#f87171" : "var(--yamabuki)";
            const verdictWord = delta > 0 ? t("gm.sr.v.up") : delta < 0 ? t("gm.sr.v.down") : t("gm.sr.v.even");
            return (
              <div className="rounded-[var(--radius-frame)] p-4" style={{background:"rgba(255,177,27,.06)", boxShadow:"inset 0 1px 0 rgba(255,177,27,.3)"}}>
                <div className="text-[12px] mb-1" style={{color:"var(--yamabuki)"}}>{t("gm.ssp.verdict")}</div>
                <div className="text-[13px] text-gray-200 leading-relaxed">
                  {rich(t("gm.ssp.verdict_line", { team: result.realTeam }), {
                    word: <span className="font-black" style={{color: verdictColor}}>{verdictWord}</span>,
                    rec: <span className="font-bold text-white tabular-nums">{result.wins}–{result.losses}</span>,
                    real: <span className="font-bold text-white tabular-nums">{realWins}–{realLosses}</span>,
                    delta: delta !== 0 ? <span style={{color: verdictColor}} className="font-semibold">{tp("gm.ssp.delta", Math.abs(delta), { d: `${delta > 0 ? "+" : "−"}${Math.abs(delta)}` })}</span> : null,
                  })}
                </div>
                {rhSchedule?.league_rank && (
                  <div className="text-[12px] text-[var(--text-muted)] mt-1">
                    {t("gm.ssp.rank", { rank: rhSchedule.league_rank, size: rhSchedule.league_size })}
                  </div>
                )}
              </div>
            );
          })()}

          {/* Game Log — Rewrite History'ye özel: gerçek takvimin 82 (ya da
              kısaltılmış sezonda daha az) maçının rakip/skor/sonucu. Verdict'in
              hemen altına taşındı (2026-08) — Quick Sim'de olmayan tek içerik,
              en görünür yerde olmalı (önceden ödül/istatistik bloklarından
              sonra, en altta gömülüydü). */}
          {stage === "done" && result.gameSchedule?.length > 0 && (
            <div className="space-y-1.5">
              <div className="text-[12px] text-[var(--text-secondary)] flex items-center gap-1.5">
                <DnaIcon size={11} /> {t("gm.ssp.game_log", { team: result.realTeam, season: result.realSeason })}
              </div>
              <div className="max-h-56 overflow-y-auto space-y-0.5 pr-0.5">
                {result.gameSchedule.map((g, i) => (
                  <div key={i} className="flex items-center gap-2 px-2 py-1 rounded-md text-[12px]"
                    style={{background: i % 2 === 0 ? "rgba(255,255,255,.02)" : "transparent"}}>
                    <span className="w-5 text-[var(--text-faint)] tabular-nums shrink-0">{g.gameNum}</span>
                    <span className="w-8 text-[var(--text-muted)] shrink-0">{g.isHome ? t("gm.sr.vs") : "@"}</span>
                    <span className="flex-1 text-gray-300 truncate">{g.opponent}</span>
                    <span className="text-[var(--text-faint)] tabular-nums shrink-0">{g.realTeamPts}-{g.realOppPts}</span>
                    <span className={`w-4 text-right font-bold shrink-0 ${g.won ? "text-emerald-400" : "text-red-400"}`}>
                      {g.won ? t("gm.sr.w") : t("gm.sr.l")}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Faz B: East/West sıralaması + organik lig ödülleri — "tam lig"
              (bkz. leagueSim.js) kurulduysa görünür. 29 gerçek takımın KENDİ
              roster-bazlı simüle sezonu + kullanıcının kendi sonucu birlikte
              gerçek bir alternatif-tarih ligi oluşturuyor. */}
          {stage === "done" && league && rhSchedule && league.teamsBuilt >= 20 && (() => {
            const standings = buildConferenceStandings(league.teamSeasons, rhSchedule.team, result.wins, result.losses);
            const allTeams = [
              { abbr: rhSchedule.team, players, bench, statLines: result.statLines, wins: result.wins },
              ...Object.entries(league.teamSeasons).map(([abbr, season]) => ({
                abbr, players: league.rosterByAbbr[abbr]?.starters, bench: league.rosterByAbbr[abbr]?.bench,
                statLines: season.statLines, wins: season.wins,
              })),
            ];
            const leagueAwards = computeLeagueAwards(allTeams);
            const ConfTable = ({ label, teams }) => (
              <div className="flex-1 min-w-0">
                <div className="text-[12px] mb-1" style={{color:"var(--text-muted)"}}>{label}</div>
                <div className="space-y-0.5">
                  {teams.map(tm => (
                    <div key={tm.abbr} className={`flex items-center gap-2 px-1.5 py-0.5 rounded text-[12px] ${tm.isUser ? "font-bold" : ""}`}
                      style={tm.isUser ? {background:"rgba(255,177,27,.14)", color:"var(--yamabuki)"} : {color:"var(--text-secondary,#d1d5db)"}}>
                      <span className="w-4 text-right tabular-nums shrink-0" style={{color:"var(--text-faint)"}}>{tm.seed}</span>
                      <span className="flex-1 truncate">{tm.abbr}</span>
                      <span className="tabular-nums shrink-0">{tm.wins}-{tm.losses}</span>
                    </div>
                  ))}
                </div>
              </div>
            );
            return (
              <div className="space-y-3 pt-2.5" style={{borderTop:"1px solid rgba(255,255,255,.07)"}}>
                <div className="text-xs text-gray-300 uppercase tracking-widest font-semibold">
                  {t("gm.ssp.the_league", { season: rhSchedule.season })}
                </div>
                <p className="text-[12px] leading-relaxed" style={{color:"var(--text-muted)"}}>
                  {t("gm.ssp.league_note")}
                </p>
                <div className="flex gap-4">
                  <ConfTable label={t("gm.ssp.conf_east")} teams={standings.East} />
                  <ConfTable label={t("gm.ssp.conf_west")} teams={standings.West} />
                </div>
                <div className="space-y-1">
                  <div className="text-[12px]" style={{color:"var(--text-muted)"}}>{t("gm.ssp.league_awards")}</div>
                  {leagueAwards.map((a, i) => (
                    <div key={i} className="text-[13px] text-gray-200">
                      {a.icon} {tEngine(t, a.label)} — {a.name} <span style={{color:"var(--text-faint)"}}>({a.team})</span>
                    </div>
                  ))}
                </div>

                {/* Faz C: gerçek playoff bracket'i — sadece playoff'a kalan
                    takımlar için (kullanıcının kendi playoff kalifikasyonuna
                    bakılmaksızın ligin geneli oynanabilir). */}
                {!bracket ? (
                  <button
                    disabled={leagueLoading}
                    title={leagueLoading ? t("gm.ssp.po_wait") : undefined}
                    onClick={startBracket}
                    className="w-full py-2.5 rounded-[var(--radius-frame)] font-bold text-[13px] inline-flex items-center justify-center gap-1.5 disabled:opacity-40"
                    style={{background:"linear-gradient(90deg,#FFD470,#FFB11B)",color:"#000"}}>
                    <TrophyIcon size={14} /> {t("gm.ssp.sim_po")}
                  </button>
                ) : (
                  <PlayoffBracket bracket={bracket} onUpdate={updateBracket} />
                )}
              </div>
            );
          })()}

          {/* Faz E: şampiyonluğu savun — RH'de SADECE gerçek bracket'i
              kazandıysan (rhTitleWon) görünür, Quick Sim eskisi gibi
              result.champion'a bakar (bkz. yukarıdaki rhTitleWon notu). */}
          {stage === "done" && (rhActive ? rhTitleWon : result.champion) && dynasty.titles < 3 && (
            <button onClick={defend} disabled={leagueLoading}
              className="w-full py-3 rounded-[var(--radius-frame)] font-bold transition-colors text-gray-900 disabled:opacity-60"
              style={{background:"linear-gradient(90deg,#FFD470,#FFB11B)"}}>
              {leagueLoading ? (
                <span className="inline-flex items-center justify-center gap-1.5"><span className="inline-block animate-spin"><WheelIcon size={16} /></span> {t("gm.sr.advancing")}</span>
              ) : (
                <>
                  <span className="inline-flex items-center justify-center gap-1.5"><CrownIcon size={16} /> {t("gm.ssp.defend", { n: dynasty.year + 1 })}</span>
                  <span className="block text-[12px] font-medium mt-0.5 opacity-80">
                    {dynasty.titles === 2 ? t("gm.ssp.one_more") : t("gm.ssp.ages")}
                  </span>
                </>
              )}
            </button>
          )}

          {/* Sezon ödülleri + istatistikler — Faz D: bracket'te kullanıcının
              oynadığı en az bir seri varsa Regular Season/Playoffs toggle'ı
              çıkar, playoff görünümünde PTS'in yanında regular season'a göre
              delta (▲/▼) gösterilir ("kim playoffda iyileşmiş/kötüleşmiş").
              result.awards (tek-takımlık, "Season Awards") artık SADECE
              League Awards'ın kapsamadığı yerde (Quick Sim, ya da RH'de lig
              henüz kurulmamışsa) gösteriliyor — ikisi aynı bilgiyi (kendi
              oyuncuların MVP/All-NBA vs.) iki kez göstermesin diye. */}
          {stage === "done" && (() => {
            const leagueAwardsCover = rhActive && league && league.teamsBuilt >= 20;
            const playoffStatLines = bracket ? computeUserPlayoffStatLines(bracket) : [];
            const hasPlayoffStats = playoffStatLines.length > 0;
            const showingPlayoffs = statView === "playoffs" && hasPlayoffStats;
            const activeLines = showingPlayoffs ? playoffStatLines : result.statLines;
            const regByName = Object.fromEntries((result.statLines || []).map(l => [l.name, l]));
            return (
              <div className="space-y-2 pt-2.5" style={{borderTop:"1px solid rgba(255,255,255,.07)"}}>
                <div className="flex items-center justify-between">
                  <div className="text-[12px] text-[var(--text-secondary)]">{leagueAwardsCover ? t("gm.ssp.roster_stats") : t("gm.ssp.season_awards")}</div>
                  {hasPlayoffStats && (
                    <div className="flex gap-1 p-0.5 rounded-md" style={{background:"var(--bg-surface)",border:"1px solid var(--border)"}}>
                      <button onClick={()=>setStatView("regular")}
                        className="px-2 py-0.5 rounded text-[12px] font-bold">
                        <span style={{color:statView==="regular"?"var(--text-primary)":"var(--text-faint)"}}>{t("gm.sr.regular")}</span>
                      </button>
                      <button onClick={()=>setStatView("playoffs")}
                        className="px-2 py-0.5 rounded text-[12px] font-bold"
                        style={{background:statView==="playoffs"?"rgba(255,177,27,.16)":"transparent"}}>
                        <span style={{color:statView==="playoffs"?"var(--yamabuki)":"var(--text-faint)"}}>{t("gm.sr.playoffs")}</span>
                      </button>
                    </div>
                  )}
                </div>
                {!leagueAwardsCover && (result.awards?.length > 0 ? (
                  <div className="space-y-1">
                    {result.awards.map((a, i) => (
                      <div key={i} className="text-[13px] text-gray-200">{tEngine(t, a)}</div>
                    ))}
                  </div>
                ) : (
                  <div className="text-[12px] text-[var(--text-faint)] italic">{t("gm.sr.no_hw")}</div>
                ))}
                {activeLines?.length > 0 && (() => {
                  const COLS = "grid-cols-[1fr_2.2rem_2.2rem_2.2rem_2.2rem_2.2rem_2.4rem]";
                  const tot = k => +activeLines.reduce((a, l) => a + (l[k] || 0), 0).toFixed(1);
                  const fg3s = activeLines.filter(l => l.fg3 != null);
                  const fg3avg = fg3s.length ? Math.round(fg3s.reduce((a, l) => a + l.fg3, 0) / fg3s.length) : null;
                  return (
                    <div className="mt-1.5">
                      <div className={`grid ${COLS} gap-x-1 text-[12px] text-[var(--text-muted)] pb-1`}>
                        <span>{t("gm.sr.th.player")}</span><span className="text-right">{t("gm.sr.th.pts")}</span><span className="text-right">{t("gm.sr.th.reb")}</span><span className="text-right">{t("gm.sr.th.ast")}</span><span className="text-right">{t("gm.sr.th.stl")}</span><span className="text-right">{t("gm.sr.th.blk")}</span><span className="text-right">{showingPlayoffs ? t("gm.sr.th.gp") : t("gm.sr.th.fg3")}</span>
                      </div>
                      {activeLines.map((l, i) => {
                        const reg = showingPlayoffs ? regByName[l.name] : null;
                        const delta = reg != null ? +(l.pts - reg.pts).toFixed(1) : null;
                        return (
                          <div key={i} className={`grid ${COLS} gap-x-1 text-[12px] leading-relaxed ${l.bench ? "text-[var(--text-muted)]" : "text-gray-300"}`}>
                            <span className="truncate">{l.bench ? "· " : ""}{l.name?.split(" ").slice(-1)[0]}</span>
                            <span className="text-right tabular-nums">
                              {l.pts}
                              {delta != null && Math.abs(delta) >= 0.5 && (
                                <span className={delta > 0 ? "text-emerald-400" : "text-red-400"} style={{fontSize:12,marginLeft:2}}>
                                  {delta > 0 ? "▲" : "▼"}{Math.abs(delta)}
                                </span>
                              )}
                            </span>
                            <span className="text-right tabular-nums">{l.reb}</span>
                            <span className="text-right tabular-nums">{l.ast}</span>
                            <span className="text-right tabular-nums">{l.stl ?? "—"}</span>
                            <span className="text-right tabular-nums">{l.blk ?? "—"}</span>
                            <span className="text-right tabular-nums">{showingPlayoffs ? l.games : (l.fg3 != null ? `${l.fg3}%` : "—")}</span>
                          </div>
                        );
                      })}
                      {/* Takım toplamları */}
                      <div className={`grid ${COLS} gap-x-1 text-[12px] font-bold text-white mt-1 pt-1 border-t border-white/10`}>
                        <span>{t("gm.sr.team")}</span>
                        <span className="text-right tabular-nums">{tot("pts")}</span>
                        <span className="text-right tabular-nums">{tot("reb")}</span>
                        <span className="text-right tabular-nums">{tot("ast")}</span>
                        <span className="text-right tabular-nums">{tot("stl")}</span>
                        <span className="text-right tabular-nums">{tot("blk")}</span>
                        <span className="text-right tabular-nums">{showingPlayoffs ? "" : (fg3avg != null ? `${fg3avg}%` : "—")}</span>
                      </div>
                    </div>
                  );
                })()}
              </div>
            );
          })()}

          {/* Aktif tag etkileri */}
          {stage === "done" && result.tagNotes?.length > 0 && (
            <div className="space-y-1 pt-2.5" style={{borderTop:"1px solid rgba(255,255,255,.07)"}}>
              <div className="text-[12px] text-[var(--text-secondary)]">{t("gm.ssp.tags")}</div>
              {result.tagNotes.map((n, i) => (
                <div key={i} className="text-[12px] text-[var(--text-secondary)]">• {tEngine(t, n)}</div>
              ))}
            </div>
          )}

          {/* Run it back — leagueLoading ile kilitli: "Defend the Title"
              (defend()) hâlâ kendi lig kurulumunu beklerken stage "done"da
              kalıyor, bu buton o pencerede de tıklanabilir kalırsa run()
              ile defend() AYNI state'i (league/bracket/dynasty/rhTitleWon)
              eşzamanlı yazar — hangisi geç biterse o kazanır, tutarsız bir
              karışım kalır (2026-08 denetimi). Diğer iki aksiyon butonu
              zaten aynı kilidi kullanıyor, bu üçüncüsü unutulmuştu. */}
          {stage === "done" && (
            <button onClick={run} disabled={leagueLoading}
              className="aura-pill-btn w-full justify-center disabled:opacity-40" style={{padding:"9px"}}>
              <span className="inline-flex items-center gap-1.5"><LoopIcon size={14} /> {t("gm.ssp.run")}</span>
              <span className="text-[12px] text-[var(--text-faint)] ml-1.5">
                {noSave ? t("gm.ssp.run_nosave") : t("gm.ssp.run_note")}
              </span>
            </button>
          )}
        </div>
        );
      })()}
    </div>
  );
}
