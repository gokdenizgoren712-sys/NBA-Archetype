// Lineup Builder'ın sonuç ve sezon ekranları (RankIt Games v3 tuvali 10–15):
// sonuç, sezon kurulumu + rotasyon, Rewrite History seçimi (+12b lig kurulumu),
// sezon akışı + playoff listesi, skor tablosu, misafir girişi. Kurallar ortak
// motorda (game/seasonRun.js); burası yalnız çizer.
import { useEffect, useState } from "react";
import { Share2, Trophy } from "lucide-react";
import { BASE_MINUTES, MINUTE_FLEX } from "../../game/seasonSim";
import { ERA_PILLAR_WEIGHTS, PILLARS, PILLAR_LABELS } from "../../game/eras";
import { stepBracket } from "../../game/playoffBracket";
import { apiUrl } from "../../lib/apiOrigin";
import { Head, CloseButton, Sheet } from "../ui";
import { MODE_LABEL } from "../format";
import { StarIcon } from "../../game/GameIcons";

const pctOf = (v) => Math.round((Number(v) || 0) * 100);
export const SITE_GAME_URL = "https://primaryarch.net/basketball/game";

// ── 10 · Sonuç ──────────────────────────────────────────────────────────────
export function ResultScreen({ draft, score, era, isGuest, posted, token, onBack, onClose, onSeason, onLeaderboard, onSignIn }) {
  const { fitResult: fit, coach, primaryCount } = draft;
  const [saveName, setSaveName] = useState("");
  const [save, setSave] = useState({ status: "idle", err: "" });
  const [shared, setShared] = useState("");
  const weights = ERA_PILLAR_WEIGHTS[era.id] || {};

  const saveRoster = () => {
    if (!saveName.trim()) { setSave({ status: "error", err: "Give the roster a name." }); return; }
    setSave({ status: "saving", err: "" });
    fetch(apiUrl("/api/rosters"), {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify({
        name: saveName.trim(), source_mode: "single", mode: draft.mode, sim_era: era.id,
        roster: Object.values(draft.lineup).filter(Boolean), overall_pct: score.pct, grade: score.grade,
      }),
    })
      .then((r) => r.json().then((d) => ({ ok: r.ok, d })))
      .then(({ ok, d }) => setSave(ok ? { status: "saved", err: "" } : { status: "error", err: d.detail || "Could not save" }))
      .catch(() => setSave({ status: "error", err: "Connection error" }));
  };

  const share = async () => {
    const text = `My Lineup Builder draft graded ${score.grade} (${score.pct}/100) in the ${era.label} — ${SITE_GAME_URL}`;
    try {
      if (navigator.share) { await navigator.share({ title: "Lineup Builder", text }); setShared("Shared"); return; }
      await navigator.clipboard.writeText(text);
      setShared("Copied");
    } catch { setShared(""); }
  };

  return (
    <>
      <Head onBack={onBack} backLabel="Start over" title="Lineup Fit" sub={`${era.label} · ${MODE_LABEL[draft.mode]}`}
        right={<CloseButton onClose={onClose} />} />
      <main className="arc-main" style={{ gap: 12 }}>
        <section className="arc-fit" aria-label={`Lineup fit ${score.pct} out of 100, grade ${score.grade}`}>
          <strong className="arc-fit-num arc-num">{score.pct}</strong>
          <span className="arc-stack" style={{ gap: 8, paddingBottom: 6 }}>
            <b className="arc-fit-grade">{score.grade}</b>
            <span className="arc-body">{coach ? `Coached by ${coach.name}` : "No coach"}</span>
          </span>
        </section>
        {primaryCount > 0 && <p className="arc-note"><StarIcon size={12} /> Chemistry bonus · {primaryCount} primary slot{primaryCount === 1 ? "" : "s"} (+{Math.round(score.chemBonus * 100)})</p>}

        <section className="arc-panel arc-stack" style={{ gap: 12 }}>
          <small className="arc-label">Five pillars · what the {era.label} wants</small>
          {PILLARS.map((p) => (
            <div key={p} className="arc-bar is-weighted" title={`Era weight ×${(weights[p] ?? 1).toFixed(2)}`}>
              <span>{PILLAR_LABELS[p]}</span>
              <span className="arc-bar-track"><i style={{ width: `${pctOf(fit[p])}%` }} /></span>
              <b className="arc-num">{pctOf(fit[p])}</b>
              <small className="arc-label">×{(weights[p] ?? 1).toFixed(2)}</small>
            </div>
          ))}
        </section>

        <section className="arc-panel arc-grid-3" aria-label="Score parts">
          {[["Quality", fit.avgQuality, "45%"], ["Coverage", fit.coverage, "40%"], ["Chemistry", fit.roleFit, "15%"]].map(([l, v, w]) => (
            <div key={l} className="arc-metric"><b className="arc-num">{pctOf(v)}</b><small className="arc-label">{l} {w}</small></div>
          ))}
        </section>

        {isGuest ? (
          <button type="button" className="arc-panel arc-row arc-guest" onClick={onSignIn}>
            <span className="arc-body" style={{ flex: "1 1 auto" }}>Sign in to post this score</span>
            <span className="arc-link-text">Sign in ›</span>
          </button>
        ) : (
          <p role="status" className={`arc-note ${posted === "error" ? "arc-err" : "arc-ok"}`}>
            {posted === "posted" ? "Posted to the leaderboard." : posted === "error" ? "Could not post the score — check your connection." : "Posting to the leaderboard…"}
          </p>
        )}

        {!isGuest && (
          <section className="arc-panel arc-stack" style={{ gap: 10 }}>
            <small className="arc-label">Save this roster</small>
            {save.status === "saved" ? <p className="arc-note arc-ok">Roster saved — find it on your Primary Arch profile.</p> : (
              <div className="arc-row" style={{ gap: 8 }}>
                <input className="arc-input" value={saveName} maxLength={60} onChange={(e) => setSaveName(e.target.value)}
                  placeholder="e.g. Fear the Deer 2011" aria-label="Roster name" />
                <button type="button" className="arc-ghost is-small" disabled={save.status === "saving" || !saveName.trim()} onClick={saveRoster}>
                  {save.status === "saving" ? "Saving…" : "Save"}
                </button>
              </div>
            )}
            {save.err && <p className="arc-note arc-err">{save.err}</p>}
          </section>
        )}
      </main>
      <footer className="arc-foot">
        <button type="button" className="arc-cta" onClick={onSeason}>Run the season</button>
        <div className="arc-grid-2">
          <button type="button" className="arc-ghost" onClick={share}><Share2 size={15} aria-hidden="true" />{shared || "Share"}</button>
          <button type="button" className="arc-ghost" onClick={onLeaderboard}><Trophy size={15} aria-hidden="true" />Leaderboard</button>
        </div>
      </footer>
    </>
  );
}

// ── 11 · Sezon kurulumu + rotasyon ──────────────────────────────────────────
function RotationEditor({ season, roster }) {
  const used = 240 - season.minuteBank;
  return (
    <section aria-label="Rotation" className="arc-panel arc-stack" style={{ gap: 0 }}>
      <div className="arc-row" style={{ justifyContent: "space-between", paddingBottom: 8 }}>
        <small className="arc-label">Minutes bank</small>
        <small className={`arc-label ${season.minuteBank > 0 ? "arc-ok" : "arc-strong"}`}>
          {season.minuteBank > 0 ? `${season.minuteBank} min to give · ${used} / 240` : "240 / 240"}
        </small>
      </div>
      {roster.map((p, i) => {
        const m = season.minutes[i] ?? 0;
        const base = BASE_MINUTES[i] ?? 13;
        const note = m >= 39 ? ["fatigue", "arc-err"] : m >= 37 ? ["tiring", "arc-warn-text"] : i < 5 && m <= 31 ? ["fresh", "arc-ok"] : null;
        return (
          <div key={`${i}-${p.PLAYER_NAME}`} className="arc-rot-row">
            <small className="arc-label role">{i < 5 ? "ST" : i === 5 ? "6th" : `B${i - 4}`}</small>
            <span className="name">{p.PLAYER_NAME}</span>
            {note && <small className={`arc-label ${note[1]}`}>{note[0]}</small>}
            <button type="button" className="arc-step-btn" aria-label={`Fewer minutes for ${p.PLAYER_NAME}`}
              disabled={m <= Math.max(6, base - MINUTE_FLEX)} onClick={() => season.bumpMinute(i, -1)}>−</button>
            <b className="min arc-num" aria-live="polite">{m}</b>
            <button type="button" className="arc-step-btn" aria-label={`More minutes for ${p.PLAYER_NAME}`}
              disabled={m >= base + MINUTE_FLEX || season.minuteBank <= 0} onClick={() => season.bumpMinute(i, 1)}>+</button>
          </div>
        );
      })}
    </section>
  );
}

// ── 12b · Lig kurulumu ──────────────────────────────────────────────────────
// Motor yalnız { built, total } veriyor; takım takım durum yok, o yüzden
// şerit + sayaç. Dönen çark yok (tasarım: "no spinner").
export function LeagueBuild({ progress, label }) {
  const total = progress?.total || 29;
  const built = progress?.built || 0;
  return (
    <section role="status" aria-label={`Building the league, ${built} of ${total} teams`} className="arc-panel arc-stack" style={{ gap: 10 }}>
      {label && <small className="arc-label">{label}</small>}
      <strong className="arc-h2">Building the league</strong>
      <div className="arc-row" style={{ justifyContent: "space-between", alignItems: "baseline" }}>
        <small className="arc-label">Teams loaded</small>
        <span><b className="arc-build-num arc-num">{built}</b><span className="arc-body"> / {total}</span></span>
      </div>
      <span className="arc-bar-track"><i style={{ width: `${total ? Math.min(100, (built / total) * 100) : 0}%` }} /></span>
      <p className="arc-note">A few teams at a time. If the server asks us to slow down, we wait and carry on.</p>
    </section>
  );
}

export function SeasonSetupScreen({ season, roster, era, onBack, onPickHistory, onRun }) {
  const rh = season.rhActive;
  const sched = season.rhSchedule;
  return (
    <>
      <Head onBack={onBack} title="Season setup" sub={`Step 4 of 4 · ${era.label}`} />
      <main className="arc-main" style={{ gap: 12 }}>
        <div role="radiogroup" aria-label="Simulation" className="arc-seg">
          <button type="button" role="radio" aria-checked={!rh} onClick={() => season.setSimMode("quick")}>Quick Sim</button>
          <button type="button" role="radio" aria-checked={rh} onClick={() => season.setSimMode("history")}>Rewrite History</button>
        </div>
        {rh && (sched && season.rhStep === "ready" ? (
          <button type="button" className="arc-panel arc-row arc-pick" onClick={onPickHistory}>
            <span className="arc-stack" style={{ gap: 6, flex: "1 1 auto" }}>
              <small className="arc-label">Standing in for</small>
              <strong className="arc-pick-title">{sched.season} {sched.team} <span className="arc-muted">({sched.wins}-{sched.losses})</span></strong>
            </span>
            <span className="arc-link-text">Change ›</span>
          </button>
        ) : (
          <button type="button" className="arc-panel arc-row arc-pick" onClick={onPickHistory}>
            <span className="arc-body" style={{ flex: "1 1 auto" }}>Step into a real {era.label} season: pick the year, then the team your draft replaces.</span>
            <span className="arc-link-text">Pick ›</span>
          </button>
        ))}
        <p className="arc-note">
          {rh ? "Their exact schedule, real opponents and all." : `An 82-game season in the ${era.label}. Win 50%+ for the playoffs, survive four rounds — then defend the title.`}
          {" "}Minutes drive production: 37+ is tiring, 39+ fatigue, 31 or fewer in the starting five is fresh for the playoffs.
        </p>
        {season.leagueLoading ? <LeagueBuild progress={season.leagueProgress} label={sched ? `${sched.season} season` : undefined} />
          : <RotationEditor season={season} roster={roster} />}
      </main>
      <footer className="arc-foot">
        <button type="button" className="arc-cta" disabled={season.leagueLoading || (rh && !sched)} onClick={onRun}>
          {season.leagueLoading ? "Building the league…" : rh ? (sched ? `Simulate the ${sched.team}'s season` : "Pick a real season first") : "Simulate season"}
        </button>
      </footer>
    </>
  );
}

// ── 12 · Rewrite History seçimi ─────────────────────────────────────────────
export function HistoryPickScreen({ season, era, onBack, onDone }) {
  const teams = season.visibleRhTeams;
  const sched = season.rhStep === "ready" ? season.rhSchedule : null;
  return (
    <>
      <Head onBack={onBack} title="Rewrite History" sub={season.rhSeason ? "Step 2 · pick a team" : `Step 1 · pick a season · ${era.label}`} />
      <main className="arc-main" style={{ gap: 14 }}>
        <section className="arc-stack" style={{ gap: 8 }}>
          <small className="arc-label">Season</small>
          {season.rhSeasons.length ? (
            <div role="radiogroup" aria-label="Season" className="arc-chips">
              {season.rhSeasons.map((s) => (
                <button key={s} type="button" role="radio" aria-checked={season.rhSeason === s} className="arc-chip"
                  disabled={season.rhLoading} onClick={() => season.pickRhSeason(s)}>{s}</button>
              ))}
            </div>
          ) : <p className="arc-note">No completed real seasons in this era yet.</p>}
        </section>
        {season.rhSeason && (
          <section className="arc-stack" style={{ gap: 8 }}>
            <small className="arc-label">Team your draft replaces · {season.rhSeason}</small>
            {season.rhLoading && !teams.length && <p role="status" className="arc-note">Loading…</p>}
            <div role="radiogroup" aria-label="Team" className="arc-stack" style={{ gap: 6 }}>
              {teams.map((t) => (
                <button key={t.abbr} type="button" role="radio" aria-checked={season.rhTeam === t.abbr} className="arc-team-row"
                  disabled={season.rhLoading} onClick={() => season.pickRhTeam(t.abbr)}>
                  <strong>{t.abbr}</strong><span className="arc-num">{t.wins}-{t.losses}</span>
                </button>
              ))}
            </div>
          </section>
        )}
        {sched && <p className="arc-note">Your nine stand in for the <b className="arc-strong">{sched.season} {sched.team}</b>. Their real schedule plays out.</p>}
        {season.rhError && <p role="alert" className="arc-warn">{season.rhError}</p>}
      </main>
      <footer className="arc-foot">
        <button type="button" className="arc-cta" disabled={!sched || season.rhLoading} onClick={onDone}>
          {sched ? `Replace the ${sched.team}` : "Pick a team"}
        </button>
      </footer>
    </>
  );
}

// ── 13 · Sezon akışı + playoff'lar (liste, ağaç değil) ──────────────────────
const ROUND_LABEL = { R1: "Round 1", SEMI: "Semis", CF: "Conference Finals", F: "Finals" };

function BracketList({ season }) {
  const b = season.bracket;
  const [auto, setAuto] = useState(false);
  const user = season.rhSchedule?.team;
  const step = () => season.updateBracket({ ...stepBracket(b) });
  useEffect(() => {
    if (!auto || b.champion) return undefined;
    const id = setTimeout(() => season.updateBracket({ ...stepBracket(b) }), 500);
    return () => clearTimeout(id);
  }, [auto, b, season]);
  const rounds = [...b.rounds].reverse();
  return (
    <div className="arc-stack" style={{ gap: 12 }}>
      {b.champion ? (
        <div className={`arc-banner${b.champion.abbr === user ? " is-champ" : ""}`}>
          <small className="arc-label">Champion</small>
          <strong className="arc-h2">{b.champion.abbr === user ? "NBA Champions" : `${b.champion.abbr} win the title`}</strong>
        </div>
      ) : (
        <div className="arc-grid-2">
          <button type="button" className="arc-ghost" onClick={step} disabled={auto}>Next game</button>
          <button type="button" className="arc-ghost" onClick={() => setAuto((a) => !a)} aria-pressed={auto}>{auto ? "Pause" : "Auto"}</button>
        </div>
      )}
      {rounds.map((round, ri) => (
        <section key={round[0]?.round || ri} className="arc-panel arc-stack" style={{ gap: 0 }}>
          <small className="arc-label" style={{ paddingBottom: 6 }}>{ROUND_LABEL[round[0]?.round] || "Round"}</small>
          {round.map((s, i) => {
            const mine = s.teamA.abbr === user || s.teamB.abbr === user;
            return (
              <div key={`${s.teamA.abbr}-${s.teamB.abbr}-${i}`} className={`arc-series${mine ? " is-user" : ""}`}>
                <span className={s.winner?.abbr === s.teamA.abbr ? "w" : ""}>{s.teamA.seed ? `${s.teamA.seed} ` : ""}{s.teamA.abbr}</span>
                <b className="arc-num">{s.wA}–{s.wB}</b>
                <span className={s.winner?.abbr === s.teamB.abbr ? "w" : ""} style={{ textAlign: "right" }}>{s.teamB.abbr}{s.teamB.seed ? ` ${s.teamB.seed}` : ""}</span>
              </div>
            );
          })}
        </section>
      ))}
    </div>
  );
}

export function SeasonScreen({ season, era, onBack, onLeaderboard }) {
  const [tab, setTab] = useState("regular");
  const r = season.result;
  const rh = season.rhActive;
  const done = season.stage === "done";
  const n = season.nGames;
  const sched = season.rhSchedule;
  const canPlayoffs = done && rh && season.league && season.league.teamsBuilt >= 20;
  const lastFive = r ? r.gameLog.slice(0, season.revealGames).map((won, i) => ({ won, i, g: r.gameSchedule?.[i] })).slice(-5).reverse() : [];
  const defendable = done && (rh ? season.rhTitleWon : r?.champion) && season.dynasty.titles < 3;
  const title = rh && sched ? `${sched.season} Season` : `${era.label} · Year ${season.dynasty.year}`;
  const sub = rh && sched ? `Rewrite · ${sched.team} · Year ${season.dynasty.year}` : "Quick Sim";
  const openPlayoffs = () => { if (!season.bracket) season.startBracket(); setTab("playoffs"); };
  const titles = season.dynasty.titles;

  return (
    <>
      <Head onBack={onBack} backLabel="Back to your lineup" title={title} sub={sub}
        right={titles > 0 && <span className="arc-count arc-gold" aria-label={`${titles} titles`}>{Array.from({ length: Math.min(3, titles) }, (_, i) => <Trophy key={i} size={13} aria-hidden="true" />)}</span>} />
      <main className="arc-main" style={{ gap: 12 }}>
        {rh && (
          <div role="tablist" aria-label="Season stage" className="arc-seg">
            <button type="button" role="tab" aria-selected={tab === "regular"} onClick={() => setTab("regular")}>Regular season</button>
            <button type="button" role="tab" aria-selected={tab === "playoffs"} disabled={!canPlayoffs} onClick={openPlayoffs}>Playoffs</button>
          </div>
        )}
        {season.leagueLoading && <LeagueBuild progress={season.leagueProgress} />}
        {season.leagueWarning && <p role="alert" className="arc-warn">{season.leagueWarning}</p>}

        {tab === "playoffs" && season.bracket ? <BracketList season={season} /> : r && (
          <>
            <section className="arc-stack" style={{ gap: 10 }}>
              <div className="arc-row" style={{ justifyContent: "space-between", alignItems: "flex-end" }}>
                <strong className="arc-record arc-num">{season.shownWins}<span className="arc-muted">–{season.shownLosses}</span></strong>
                <small className="arc-label" style={{ paddingBottom: 8 }}>{season.revealGames < n ? `${season.month} · game ${season.revealGames} / ${n}` : "Final record"}</small>
              </div>
              <span className="arc-bar-track"><i style={{ width: `${Math.min(100, (season.revealGames / Math.max(1, n)) * 100)}%` }} /></span>
              {rh && season.shownReal.length > 0 && <span className="arc-note">Real {sched?.team} at this point: <b className="arc-num arc-strong">{season.shownRealWins}–{season.shownRealLosses}</b></span>}
              {season.revealGames >= n && !r.madePlayoffs && <span className="arc-note arc-err">Missed the playoffs — needed {Math.ceil(n / 2)} wins.</span>}
            </section>

            {lastFive.length > 0 && (
              <section className="arc-panel arc-stack" style={{ gap: 0 }}>
                <small className="arc-label" style={{ paddingBottom: 6 }}>Last five</small>
                {lastFive.map(({ won, i, g }) => (
                  <div key={i} className="arc-game">
                    <b className={`arc-wl ${won ? "w" : "l"}`}>{won ? "W" : "L"}</b>
                    <span style={{ flex: "1 1 auto" }}>Game {i + 1}{g ? ` · ${g.isHome ? "vs" : "@"} ${g.opponent}` : ""}</span>
                    {g && <small className="arc-label arc-num">real {g.realTeamPts}–{g.realOppPts}</small>}
                  </div>
                ))}
              </section>
            )}

            {!rh && r.madePlayoffs && season.revealRounds > 0 && (
              <section className="arc-panel arc-stack" style={{ gap: 0 }}>
                <small className="arc-label" style={{ paddingBottom: 6 }}>Playoffs</small>
                {r.playoffRounds.slice(0, season.revealRounds).map((rd) => (
                  <div key={rd.label} className="arc-game">
                    <span style={{ flex: "1 1 auto" }}>{rd.label}</span>
                    <small className="arc-label">vs {Math.round(rd.opp * 100)}-rated</small>
                    <b className={`arc-num ${rd.won ? "arc-ok" : "arc-err"}`}>{rd.w}–{rd.l}</b>
                  </div>
                ))}
              </section>
            )}

            {done && (rh ? (
              <div className="arc-banner">
                <strong className="arc-h2">Regular season complete</strong>
                <span className="arc-note">{r.madePlayoffs || canPlayoffs ? "The real bracket decides your playoffs." : "Your season ends here."}</span>
              </div>
            ) : (
              <div className={`arc-banner${r.champion ? " is-champ" : r.madePlayoffs ? "" : " is-out"}`}>
                <strong className="arc-h2">{r.champion ? "NBA Champions" : r.resultLabel || (r.madePlayoffs ? "Playoff run over" : "Missed the playoffs")}</strong>
              </div>
            ))}
            {done && (
              <section className="arc-panel arc-stack" style={{ gap: 6 }}>
                <small className="arc-label">Dynasty</small>
                <strong className="arc-pick-title">{titles >= 3 ? "Threepeat" : titles === 2 ? "Repeat" : titles === 1 ? "Champion" : "No titles yet"}</strong>
                <span className="arc-note">Win the title, then defend it. Three straight rings is a Threepeat.</span>
              </section>
            )}
          </>
        )}
      </main>
      <footer className="arc-foot">
        {!done && r ? <button type="button" className="arc-cta" onClick={season.skipReveal}>Sim to end</button> : done && (
          <>
            {canPlayoffs && tab === "regular" && <button type="button" className="arc-cta" onClick={openPlayoffs}>{season.bracket ? "Back to the playoffs" : "Simulate playoffs"}</button>}
            {defendable && !(canPlayoffs && tab === "regular") && <button type="button" className="arc-cta" disabled={season.leagueLoading} onClick={() => { setTab("regular"); season.defend(); }}>Defend the title · year {season.dynasty.year + 1}</button>}
            <div className="arc-grid-2">
              <button type="button" className="arc-ghost" disabled={season.leagueLoading} onClick={() => { setTab("regular"); season.run(); }}>Run it back</button>
              <button type="button" className="arc-ghost" onClick={onLeaderboard}>Leaderboard</button>
            </div>
          </>
        )}
      </footer>
    </>
  );
}

// ── 15 · Skor tablosu ───────────────────────────────────────────────────────
const RESULT_MARK = { THREEPEAT: "Threepeat", REPEAT: "Repeat", CHAMPION: "Champion", FINALS: "Finals", CF: "Conf finals", SEMI: "Semis", R1: "Round 1", MISSED: "Missed" };
const PODIUM = ["#FFB11B", "#c9ccd1", "#d08a4c"];

export function LeaderboardScreen({ initialMode, onBack }) {
  const [mode, setMode] = useState(initialMode);
  const [data, setData] = useState({ mode: null, entries: null });
  useEffect(() => {
    let alive = true;
    fetch(apiUrl(`/api/leaderboard?limit=25&mode=${mode}`))
      .then((r) => r.json())
      .then((d) => { if (alive) setData({ mode, entries: d.entries || [] }); })
      .catch(() => { if (alive) setData({ mode, entries: [] }); });
    return () => { alive = false; };
  }, [mode]);
  const entries = data.mode === mode ? data.entries : null;
  return (
    <>
      <Head onBack={onBack} title="Leaderboard" sub="Basketball · shared with primaryarch.net" />
      <main className="arc-main" style={{ gap: 10 }}>
        <div role="radiogroup" aria-label="Mode" className="arc-seg">
          {["classic", "salarycap"].map((m) => <button key={m} type="button" role="radio" aria-checked={mode === m} onClick={() => setMode(m)}>{MODE_LABEL[m]}</button>)}
        </div>
        {entries === null && <p role="status" className="arc-note">Loading…</p>}
        {entries?.length === 0 && <p className="arc-note">No scores in this mode yet. Be the first.</p>}
        {entries?.length > 0 && (
          <ol className="arc-panel arc-lb" aria-label={`${MODE_LABEL[mode]} top scores`}>
            {entries.map((e, i) => (
              <li key={`${e.username}-${e.created_at}-${i}`} className="arc-lb-row">
                <b className="rank arc-num" style={i < 3 ? { color: PODIUM[i] } : undefined}>{i + 1}</b>
                <span className="who"><strong>{e.username}</strong><small className="arc-label">{e.season_result ? RESULT_MARK[e.season_result] || e.season_result : "No season"}{e.wins != null ? ` · ${e.wins}W` : ""}</small></span>
                <b className="pct arc-num">{e.pct}</b>
                <small className="arc-label grade">{e.grade}</small>
              </li>
            ))}
          </ol>
        )}
      </main>
    </>
  );
}

// ── 14 · Misafir skor gönderir ──────────────────────────────────────────────
export function SignInSheet({ pct, onSignIn, onClose }) {
  return (
    <Sheet label="Sign in to post your score" onClose={onClose}>
      <div className="arc-stack" style={{ gap: 10, paddingTop: 4 }}>
        <small className="arc-label">Leaderboard</small>
        <h2 className="arc-h2">{pct != null ? `Post your ${pct}` : "Post your score"}</h2>
        <p className="arc-body">Your score is saved on this phone. Sign in with your Primary Arch account and it goes on the board once.</p>
      </div>
      <button type="button" className="arc-cta" onClick={onSignIn}>Sign in with Primary Arch</button>
      <button type="button" className="arc-ghost" onClick={onClose}>Not now</button>
    </Sheet>
  );
}
