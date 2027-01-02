import { useEffect, useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { ERAS, ERA_PILLAR_WEIGHTS } from "../eras";
import { useDrawFlow } from "./useDrawFlow";
import { ReelOverlay } from "./DraftScreen";
import { tEngine } from "../engineText";
import {
  POSITIONS, BENCH_SLOTS, ALL_SLOTS, getPrimaryPos, getEligiblePos, posPenaltyFor, posGroupOf,
} from "../positions";
import { START_BUDGET, totalSpent, maxSpendNow, priceOf } from "../salary";
import { computeLineupFit, computePlayerFit } from "../lineupScore";
import { ARCHETYPE_COLOR as ARCH_HEX } from "../../constants/archetypeColors";
import {
  VersusFrame, VersusHead, SeatColumn, VersusBody, SpinningCenter, PoolTable, CounterStrip, PlacePanel,
  TitleBlock, StatusPill, VersusCourt, TeamList, LockedLayout, VersusHire, VersusMatchup, VersusSeries, VersusFinal,
} from "./VersusUi";

// Basketbol bağdaştırıcısı: Same Screen / With a Friend'in oyun durumunu VersusUi'nin sunum bileşenlerine çevirir.
// Oyun mantığı sayfada kalır; burada yalnız biçim (sütunlar, sıralama, renkler) var.

const POS_VAR = { PG: "var(--sb-pos-pg)", SG: "var(--sb-pos-sg)", SF: "var(--sb-pos-sf)", PF: "var(--sb-pos-pf)", C: "var(--sb-pos-c)" };
const last = (n) => (n || "").split(" ").slice(-1)[0];
const pct100 = (v) => Math.round((v || 0) * 100);
const archHex = (a) => ARCH_HEX[a] || "#8a8a94";
const valColor = (v) => (v >= 0.75 ? "var(--sb-good)" : v >= 0.55 ? "var(--sb-warn)" : v >= 0.4 ? "var(--sb-warn-2)" : "var(--sb-bad)");
const GRADE_COLOR = { S: "var(--sb-special)", A: "var(--sb-good)", B: "var(--sb-grade-b)", C: "var(--sb-warn)", D: "var(--sb-bad)" };
const gradeFor = (p) => (p >= 85 ? "S" : p >= 78 ? "A" : p >= 70 ? "B" : p >= 62 ? "C" : "D");

export function capFor(lineup) {
  const filled = Object.values(lineup).filter(Boolean);
  const budgetLeft = START_BUDGET - totalSpent(filled);
  return { budgetLeft, cap: maxSpendNow(budgetLeft, ALL_SLOTS.length - filled.length) };
}

const JOKER_ICON = { reTeam: "↻", reYear: "▦", reBoth: "ϟ", double: "×2", discover: "⌕" };
const JOKER_KEYS = ["reTeam", "reYear", "reBoth", "double", "discover"];

const COLUMNS = [
  { key: "CAP", label: "CAP" }, { key: "PTS", label: "PTS" }, { key: "REB", label: "REB" }, { key: "AST", label: "AST" },
  { key: "FG3_PCT", label: "3P%" }, { key: "STL", label: "STL" }, { key: "BLK", label: "BLK" },
];
const SORTS = COLUMNS.filter((c) => c.key !== "CAP");
const stat = (p, k) => {
  const v = p[k];
  if (v == null || isNaN(+v)) return "—";
  return k === "FG3_PCT" ? `${Math.round(+v * 100)}%` : (+v).toFixed(1);
};

function seatRows(lineup, { canRearrange, moveSrc, onSlotTap }) {
  return ALL_SLOTS.map((pos) => {
    const p = lineup[pos];
    return {
      key: pos, slot: pos, slotColor: POS_VAR[pos] || "var(--sb-muted)", name: p?.PLAYER_NAME, arch: p?.primary_arch, archColor: archHex(p?.primary_arch),
      tap: !!(canRearrange && (p || moveSrc)), sel: moveSrc === pos, onClick: () => onSlotTap?.(pos),
    };
  });
}

// ── Draft ekranı (7b / 7c) ─────────────────────────────────────────────────
export function BasketballVersusDraft({
  title, names, eraLabel, wheelMode = "round", round, totalRounds = 9, phase, activeSeat, waitingSeat,
  season, team, statusMsg, lineups, moveSrc, canRearrange, onSlotTap, jokers, canAct = true, onUseJoker,
  players, posFilter, setPosFilter, sortKey, setSortKey, discoverActive, doubleActive, bannedName, banVoided, banPicking,
  pickedPlayer, onPick, onPlace, onCancel, counter, onConfirmBan, sport = "basketball",
  poolVisible = true, waitText, children,
  seasons = [], teamPool = [], targetSIdx = 0, targetTIdx = 0,
}) {
  const { t } = useLang();
  title = title ?? t("gm.about.title.same-screen");
  const spinning = phase === "spinning";
  // Single player ile aynı çark: iki şerit kayar, sonuç gelince LOCKED damgası, sonra örtü kapanır.
  const [spinSeq, setSpinSeq] = useState(0);
  useEffect(() => { if (spinning) setSpinSeq((n) => n + 1); }, [spinning]);
  const flow = useDrawFlow({
    spinSeq, spinKind: "both", seasons, teamPool, targetSIdx, targetTIdx,
    chosenSeason: season, chosenTeam: team, ready: !spinning && !!team && players.length > 0,
  });
  const reels = seasons.length > 0;
  const drafting = phase === "drafting";
  const j = jokers[activeSeat] || {};
  const seatProps = (seat) => ({
    seat, name: names[seat], total: 9, active: activeSeat === seat,
    count: ALL_SLOTS.filter((p) => lineups[seat][p]).length, sub: t("gm.vs.cap_left", { n: capFor(lineups[seat]).budgetLeft }),
    rows: seatRows(lineups[seat], { canRearrange: typeof canRearrange === "object" ? !!canRearrange[seat] : canRearrange, moveSrc: moveSrc[seat], onSlotTap: (pos) => onSlotTap(seat, pos) }),
  });
  const jokerViews = JOKER_KEYS.map((k) => {
    const active = (k === "double" && doubleActive) || (k === "discover" && discoverActive);
    const used = !active && !j[k];
    return {
      key: k, icon: JOKER_ICON[k], label: t(`gm.vs.j.${k}`), state: active ? "pressed" : used ? "used" : "ready",
      enabled: canAct && drafting && !!j[k] && !active, onClick: () => onUseJoker(k),
    };
  });

  const { cap } = capFor(lineups[activeSeat]);
  const filtered = posFilter ? players.filter((p) => posGroupOf(p) === posFilter) : players;
  const list = filtered.slice().sort((a, b) => (parseFloat(b[sortKey] || 0) || 0) - (parseFloat(a[sortKey] || 0) || 0));
  const rows = list.map((p, i) => {
    const cost = priceOf(p);
    const banned = bannedName === p.PLAYER_NAME && !banVoided;
    const noData = p.overall_score == null || +p.overall_score <= 0;
    const ovr = p.overall_score != null ? Math.round(p.overall_score * 100) : "—";
    return {
      id: `${p.PLAYER_NAME}-${i}`, pos: getPrimaryPos(p), name: p.PLAYER_NAME, arch: p.primary_arch || "—", archColor: archHex(p.primary_arch),
      disabled: banPicking ? false : banned || noData || cost > cap,
      onClick: () => (banPicking ? onConfirmBan(p) : onPick(p)),
      cells: [{ v: discoverActive && !banPicking ? `${cost}% · ${ovr}` : `${cost}%`, cls: "cap" },
        ...COLUMNS.slice(1).map((c) => ({ v: stat(p, c.key) }))],
    };
  });

  let mid;
  if (spinning) {
    mid = reels ? <div className="sb-vs-spinwait" role="status" aria-label={t("gm.vs.spinning")}><span>{tEngine(t, statusMsg) || t("gm.vs.spinning_dots")}</span></div> : <SpinningCenter text={t("gm.vs.spinning")} sub={tEngine(t, statusMsg) || (wheelMode === "pick" ? t("gm.vs.spin_pick", { name: names[activeSeat] }) : t("gm.vs.spin_round", { n: round }))} />;
  } else if (!poolVisible) {
    mid = (
      <>
        <SpinningCenter text={t("gm.vs.waiting")} sub={waitText || t("gm.vs.is_picking", { name: names[activeSeat] })} />
        {counter?.show && <CounterStrip who={names[activeSeat]} onSkip={counter.onDismiss}
          items={[
            { key: "ban", label: t("gm.vs.c_ban"), enabled: counter.jokers.ban, onClick: () => counter.onUse("ban") },
            { key: "team", label: t("gm.vs.c_team"), enabled: counter.jokers.forceTeam, onClick: () => counter.onUse("forceTeam") },
            { key: "year", label: t("gm.vs.c_year"), enabled: counter.jokers.forceYear, onClick: () => counter.onUse("forceYear") },
          ]} />}
      </>
    );
  } else if (phase === "placing" && pickedPlayer) {
    const eligible = getEligiblePos(pickedPlayer);
    mid = (
      <PlacePanel name={pickedPlayer.PLAYER_NAME} arch={pickedPlayer.primary_arch || "—"} archColor={archHex(pickedPlayer.primary_arch)}
        sub={t("gm.vs.natural", { pos: eligible[0], name: names[activeSeat] })} hint={t("gm.vs.place_hint")} onCancel={onCancel}
        slots={POSITIONS.filter((p) => !lineups[activeSeat][p]).map((pos) => {
          const pen = posPenaltyFor(pickedPlayer, pos);
          const nat = eligible[0] === pos;
          return { key: pos, label: pos, nat, off: !eligible.includes(pos), note: pen >= 1 ? (nat ? t("gm.vs.nat") : "") : pen >= 0.9 ? "−10%" : "−25%", tone: pen >= 1 ? "good" : pen >= 0.9 ? "warn" : "bad", onClick: () => onPlace(pos) };
        })}
        bench={BENCH_SLOTS.filter((b) => !lineups[activeSeat][b]).map((b) => ({ key: b, label: b, onClick: () => onPlace(b) }))} />
    );
  } else {
    const showBan = bannedName && !banVoided;
    const counterStrip = counter?.show && (
      <CounterStrip who={names[activeSeat]} onSkip={counter.onDismiss}
        items={[
          { key: "ban", label: t("gm.vs.c_ban"), enabled: counter.jokers.ban, onClick: () => counter.onUse("ban") },
          { key: "team", label: t("gm.vs.c_team"), enabled: counter.jokers.forceTeam, onClick: () => counter.onUse("forceTeam") },
          { key: "year", label: t("gm.vs.c_year"), enabled: counter.jokers.forceYear, onClick: () => counter.onUse("forceYear") },
        ]} />
    );
    mid = (
      <PoolTable title={t("gm.vs.roster_of", { team })} note={banPicking ? t("gm.vs.ban_pick", { season, name: names[waitingSeat] }) : t("gm.vs.hidden", { season })}
        sortChips={banPicking ? null : SORTS} sortKey={sortKey} onSort={setSortKey}
        filters={banPicking ? null : [{ key: "G", label: "G" }, { key: "F", label: "F" }, { key: "C", label: "C" }]} filterKey={posFilter} onFilter={setPosFilter}
        columns={COLUMNS} rows={rows} empty={t("gm.vs.no_group")}
        banNote={showBan ? t("gm.vs.ban_note", { name: bannedName }) : null} counter={counterStrip} />
    );
  }

  return (
    <VersusFrame sport={sport}>
      <VersusHead title={title} meta={t(wheelMode === "pick" ? "gm.vs.meta_pick" : "gm.vs.meta_snake", { r: round, n: totalRounds })}
        chip={eraLabel}
        turn={{ seat: activeSeat, who: t("gm.vs.whose_pick", { name: names[activeSeat] }), season: season, team, seasonLabel: t("gm.vs.season_lbl"), teamLabel: t("gm.vs.team_lbl"), spinning }}
        jokers={jokerViews} />
      {children}
      <VersusBody left={<SeatColumn {...seatProps(1)} />} right={<SeatColumn {...seatProps(2)} />}
        overlay={reels ? <ReelOverlay flow={flow} entity={t("gm.vs.team_lbl")} /> : null}>{mid}</VersusBody>
    </VersusFrame>
  );
}

// ── Kilitli kadrolar (7d) ──────────────────────────────────────────────────
const LINES = (
  <>
    <rect x="10" y="10" width="920" height="480" /><line x1="470" y1="10" x2="470" y2="490" /><circle cx="470" cy="250" r="60" />
    <rect x="10" y="170" width="180" height="160" /><path d="M 190 190 A 60 60 0 0 1 190 310" />
    <line x1="10" y1="30" x2="140" y2="30" /><line x1="10" y1="470" x2="140" y2="470" /><path d="M 140 30 A 234 234 0 0 1 140 470" />
    <rect x="750" y="170" width="180" height="160" /><path d="M 750 190 A 60 60 0 0 0 750 310" />
    <line x1="800" y1="30" x2="930" y2="30" /><line x1="800" y1="470" x2="930" y2="470" /><path d="M 800 30 A 234 234 0 0 0 800 470" />
  </>
);
const SPOT_L = { C: { x: 10, y: 36 }, PF: { x: 20, y: 66 }, SF: { x: 31, y: 16 }, SG: { x: 31, y: 84 }, PG: { x: 41, y: 50 } };
const teamScore = (lineup, era) => {
  const fit = computeLineupFit(POSITIONS.map((p) => lineup[p]).filter(Boolean), era);
  return { fit, pct: fit ? pct100(fit.lineupScore) : 0 };
};

export function BasketballVersusLocked({
  title, names, lineups, simEra, moveSrc, canRearrange, onSlotTap, canContinue = true, onContinue, continueLabel,
  waitNote, sport = "basketball",
}) {
  const { t } = useLang();
  title = title ?? t("gm.about.title.same-screen");
  const scores = { 1: teamScore(lineups[1], simEra), 2: teamScore(lineups[2], simEra) };
  const tapOf = (seat, slot) => !!(canRearrange?.[seat] && (lineups[seat][slot] || moveSrc[seat]));
  const spots = [1, 2].flatMap((seat) => POSITIONS.map((pos) => {
    const base = SPOT_L[pos];
    return { key: `${seat}-${pos}`, seat, x: seat === 1 ? base.x : 100 - base.x, y: base.y, label: pos, name: lineups[seat][pos]?.PLAYER_NAME,
      tap: tapOf(seat, pos), sel: moveSrc[seat] === pos, onClick: () => onSlotTap(seat, pos) };
  }));
  const bench = [1, 2].map((seat) => ({
    seat, name: names[seat],
    cells: BENCH_SLOTS.map((b) => ({ key: b, slot: b, name: lineups[seat][b]?.PLAYER_NAME, tap: tapOf(seat, b), sel: moveSrc[seat] === b, onClick: () => onSlotTap(seat, b) })),
  }));
  const teamRows = (seat) => {
    const fit = scores[seat].fit;
    const lu = lineups[seat];
    return ALL_SLOTS.map((pos, idx) => {
      const p = lu[pos]; if (!p) return { key: pos, ps: pos.startsWith("B") ? "BN" : pos, name: t("gm.vs.open"), q: "", qColor: "" };
      const pp = !pos.startsWith("B") ? fit?.perPlayer?.[POSITIONS.indexOf(pos)] : null;
      const q = pp ? pct100(pp.quality) : Math.round((parseFloat(p.overall_score) || 0) * 100);
      return { key: pos, ps: pos.startsWith("B") ? "BN" : pos, name: p.PLAYER_NAME, sub: p.primary_arch, q, qColor: valColor(q / 100),
        tap: tapOf(seat, pos), sel: moveSrc[seat] === pos, onClick: () => onSlotTap(seat, pos) };
    });
  };
  return (
    <VersusFrame sport={sport}>
      <TitleBlock eyebrow={t("gm.vs.draft_complete", { title })} title={t("gm.vs.rosters")} accent={t("gm.vs.locked")}
        lede={t("gm.vs.locked_lede")}
        right={<StatusPill>{t("gm.vs.status_review")}</StatusPill>} />
      <LockedLayout
        court={<VersusCourt lines={LINES} spots={spots} names={names} scores={{ 1: scores[1].pct, 2: scores[2].pct }} bench={bench} />}
        teams={[1, 2].map((s) => <TeamList key={s} seat={s} name={names[s]} score={scores[s].pct} rows={teamRows(s)} />)}>
        {waitNote ? <p className="sb-lede">{waitNote}</p>
          : <button type="button" className="sb-btn solid cta" disabled={!canContinue} onClick={onContinue}>{continueLabel ?? t("gm.vs.continue")} →</button>}
      </LockedLayout>
    </VersusFrame>
  );
}

// ── Koç sırası (7i) ────────────────────────────────────────────────────────
const gradeColor = (g) => (g?.[0] === "A" ? "var(--sb-good)" : g?.[0] === "B" ? "var(--sb-warn)" : g?.[0] === "C" ? "var(--sb-warn-2)" : "var(--sb-bad)");
const titleCase = (s) => (s || "").toLowerCase().replace(/(^|[\s-])\w/g, (c) => c.toUpperCase());

export function BasketballVersusHire({ title, names, active, options, hired, statuses, onHire, sport = "basketball", note, canAct = true, waitTexts }) {
  const { t } = useLang();
  title = title ?? t("gm.about.title.same-screen");
  const coachCard = (o) => ({ key: o.name, name: o.name, sub: `${titleCase(o.tag || "Balanced")} · ${o.years}`, grades: [[t("gm.vs.attack"), o.off, gradeColor(o.off)], [t("gm.vs.defence"), o.def, gradeColor(o.def)]], raw: o });
  const seats = [1, 2].map((seat) => {
    const opts = options[seat]?.length ? options[seat].map(coachCard) : hired[seat] ? [coachCard(hired[seat])] : [];
    return {
      seat, name: names[seat], status: statuses?.[seat] || (hired[seat] ? t("gm.vs.hired") : active === seat ? t("gm.vs.picking") : ""),
      waiting: !hired[seat] && active !== seat && !opts.length, waitText: waitTexts?.[seat],
      options: opts, hired: hired[seat]?.name,
    };
  });
  return (
    <VersusFrame sport={sport}>
      <TitleBlock eyebrow={t("gm.vs.coach_hiring", { title })} title={t("gm.vs.hire_your")} accent={t("gm.vs.coach")}
        lede={note || t("gm.vs.hire_note")} />
      <VersusHire seats={seats} active={active} onHire={onHire} ctaLabel={t("gm.vs.hire_cta")} canAct={canAct} />
    </VersusFrame>
  );
}

// ── Eşleşme (7e) ───────────────────────────────────────────────────────────
const PILLARS = [["creation", "gm.vs.pil.creation"], ["spacing", "gm.vs.pil.spacing"], ["rim_protection", "gm.vs.pil.rim_protection"], ["perimeter_d", "gm.vs.pil.perimeter_d"], ["finishing", "gm.vs.pil.finishing"]];
const weightTag = (w) => (w >= 1.2 ? "KEY" : w >= 0.95 ? "CORE" : "MINOR");

export function BasketballVersusMatchup({ names, lineups, coaches, simEra, onPlay, nextGame = 1, wins = { 1: 0, 2: 0 }, playLabel, disabled, sport = "basketball" }) {
  const { t } = useLang();
  const era = simEra || ERAS[5];
  const W = ERA_PILLAR_WEIGHTS[era.id];
  const fits = { 1: computeLineupFit(POSITIONS.map((p) => lineups[1][p]).filter(Boolean), era), 2: computeLineupFit(POSITIONS.map((p) => lineups[2][p]).filter(Boolean), era) };
  if (!fits[1] || !fits[2]) return null;
  const heroes = [1, 2].map((seat) => {
    const score = pct100(fits[seat].lineupScore);
    return { seat, name: names[seat], grade: gradeFor(score), gradeColor: GRADE_COLOR[gradeFor(score)], score, coach: coaches[seat] ? t("gm.vs.coach_name", { name: coaches[seat].name }) : "" };
  });
  const parts = [["gm.vs.p.quality", "avgQuality", "45%"], ["gm.vs.p.coverage", "coverage", "40%"], ["gm.vs.p.chemistry", "roleFit", "15%"]].map(([lk, k, weight]) => ({
    label: t(lk), weight: t("gm.vs.weight", { w: weight }), a: pct100(fits[1][k]), b: pct100(fits[2][k]), ac: valColor(fits[1][k]), bc: valColor(fits[2][k]),
  }));
  const pillars = PILLARS.map(([k, lk]) => ({ label: t(lk), tag: t(`gm.vs.tag.${weightTag(W[k])}`), a: pct100(fits[1][k]), b: pct100(fits[2][k]), ac: valColor(fits[1][k]), bc: valColor(fits[2][k]) }));
  const wg = [1, 2].map((seat) => {
    const scored = PILLARS.map(([k, lk]) => ({ l: t(lk), val: fits[seat][k], w: W[k] }));
    const weapon = [...scored].sort((x, y) => y.w * y.val - x.w * x.val)[0];
    const gap = [...scored].sort((x, y) => y.w * (1 - y.val) - x.w * (1 - x.val))[0];
    return { seat, name: names[seat], weapon: `${weapon.l} (${pct100(weapon.val)})`, gap: `${gap.l} (${pct100(gap.val)})${gap.w >= 1.2 ? t("gm.vs.key_cost") : ""}` };
  });
  return (
    <VersusFrame sport={sport}>
      <VersusMatchup eyebrow={t("gm.vs.matchup_eyebrow", { n: nextGame })} title={t("gm.vs.draft")} accent={t("gm.vs.analysis")} chip={t(`gm.era.${era.id}.label`)}
        heroes={heroes} parts={parts} pillarsTitle={t("gm.vs.pillars_title", { era: t(`gm.era.${era.id}.label`) })} pillars={pillars} wg={wg}
        seriesLabel={t("gm.vs.series_lbl")} score={`${wins[1]} - ${wins[2]}`}
        btn={{ label: playLabel || t("gm.vs.sim_game", { n: nextGame }), onClick: onPlay, disabled }} />
    </VersusFrame>
  );
}

// ── Seri (7f / 7g) ─────────────────────────────────────────────────────────
export function BasketballVersusSeries({ names, games, seriesW, seriesOver, selected, onSelect, onNext, onSeeResult, canPlay = true, waitNote, sport = "basketball" }) {
  const { t } = useLang();
  const newest = games[0];
  const shown = games.find((g) => g.gameIndex === selected) || newest;
  const leader = seriesW[1] === seriesW[2] ? 0 : seriesW[1] > seriesW[2] ? 1 : 2;
  const lead = seriesOver ? t("gm.vs.series_wins", { name: names[leader], a: Math.max(seriesW[1], seriesW[2]), b: Math.min(seriesW[1], seriesW[2]) })
    : leader === 0 ? t("gm.vs.series_tied") : t("gm.vs.leads", { name: names[leader] });
  const chips = Array.from({ length: 7 }, (_, i) => {
    const g = games.find((x) => x.gameIndex === i);
    return { key: i, label: `G${i + 1}`, played: !!g, cur: !seriesOver && i === games.length, score: g ? `${g.teamPts[1]}-${g.teamPts[2]}` : "" };
  });
  const box = (seat) => {
    const lines = [...shown.box[seat]].sort((a, b) => (a.bench === b.bench ? 0 : a.bench ? 1 : -1));
    return {
      seat, name: names[seat], pts: shown.teamPts[seat], win: shown.winner === seat, head: ["MIN", "PTS", "REB", "AST", "STL", "BLK"].map((h) => t(`gm.vs.h.${h}`)),
      rows: lines.map((l, i) => ({ key: i, name: last(l.name), bench: l.bench, hl: 1, cells: [l.min, l.pts, l.reb, l.ast, l.stl, l.blk] })),
    };
  };
  return (
    <VersusFrame sport={sport}>
      <VersusSeries eyebrow={seriesOver ? t("gm.vs.series_over") : t("gm.vs.series_game", { n: games.length + 1 })} scoreA={seriesW[1]} scoreB={seriesW[2]}
        lead={lead} leadSeat={leader} chips={chips} selected={shown.gameIndex} onSelect={onSelect}
        btn={seriesOver ? { label: t("gm.vs.see_result"), onClick: onSeeResult }
          : canPlay ? { label: t("gm.vs.sim_game", { n: games.length + 1 }), onClick: onNext } : { label: waitNote || t("gm.vs.waiting_dots"), onClick: () => {} }}
        boxTitle={t("gm.vs.box_title", { n: shown.gameIndex + 1 })} home={t("gm.vs.home", { name: names[shown.home] })}
        boxes={[box(1), box(2)]} cols={6} />
    </VersusFrame>
  );
}

// ── Sonuç (7h) ─────────────────────────────────────────────────────────────
export function BasketballVersusFinal({ title, names, lineups, coaches, seriesW, seriesGames, onAgain, againLabel, sport = "basketball", extra }) {
  const { t, tp } = useLang();
  title = title ?? t("gm.about.title.same-screen");
  const winner = seriesW[1] === seriesW[2] ? 0 : seriesW[1] > seriesW[2] ? 1 : 2;
  const hi = Math.max(seriesW[1], seriesW[2]); const lo = Math.min(seriesW[1], seriesW[2]);
  const cards = [1, 2].map((seat) => ({
    seat, name: names[seat], score: seriesW[seat], win: winner === seat, coach: coaches[seat] ? t("gm.vs.coach_name", { name: coaches[seat].name }) : "",
    names: [...POSITIONS.map((p) => [p, true]), ...BENCH_SLOTS.map((p) => [p, false])].filter(([p]) => lineups[seat][p]).map(([p, st]) => ({ n: last(lineups[seat][p].PLAYER_NAME), st })),
  }));
  const share = async () => {
    const text = t("gm.vs.share_text", { who: winner ? names[winner] : t("gm.vs.tie"), hi, lo, title });
    try { if (navigator.share) await navigator.share({ text, url: location.href }); else await navigator.clipboard.writeText(`${text} ${location.href}`); } catch { /* iptal */ }
  };
  return (
    <VersusFrame sport={sport}>
      <VersusFinal eyebrow={t("gm.vs.final_eyebrow", { title })} big={winner ? t("gm.vs.champions") : t("gm.vs.tie")} winner={winner ? names[winner] : t("gm.vs.series_level")} winnerSeat={winner}
        summary={<><b>{winner ? t("gm.vs.wins_series", { a: hi, b: lo }) : `${hi}–${lo}`}</b> · {tp("gm.vs.played", seriesGames.length)}</>}
        cards={cards} onAgain={onAgain} againLabel={againLabel} onShare={share} extra={extra} />
    </VersusFrame>
  );
}

