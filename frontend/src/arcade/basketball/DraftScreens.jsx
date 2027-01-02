// Lineup Builder'ın draft ekranları (RankIt Games v3 tuvali 3–9): giriş, dönem,
// çark, oyuncu seçimi (+6b bütçe aşımı, +6c Discover), pozisyon paneli, kadro,
// koç. Kurallar ortak motorda (game/lineupDraft.js); burası yalnız telefona göre
// çizer. Oyuncu satırı o sezonun PTS/REB/AST'si ve (Salary Cap'te) maliyet.
// Overall yalnız Discover jokeriyle, o rosterda tablonun en sağına açılan OVR
// sütununda görünür (sahip kararı, 2026-10-18 — handoff'un "overall yok"
// kuralına bilinçli istisna).
import { useEffect, useRef, useState } from "react";
import { ERAS, ERA_HEX, ERA_META_BLURB } from "../../game/eras";
import { POSITIONS, BENCH_SLOTS, getPrimaryPos, getSecondaryPos, posPenaltyFor, posGroupOf } from "../../game/positions";
import { priceOf } from "../../game/salary";
import { ARCHETYPE_COLOR } from "../../constants/archetypeColors";
import { apiUrl } from "../../lib/apiOrigin";
import { Head, Sheet, Pips } from "../ui";
import { StarIcon } from "../../game/GameIcons";
import { MODE_LABEL, lastName } from "../format";

const eraYears = (era) => (era.years[1] >= 2026 ? `${era.years[0]}–` : `${era.years[0]}–${String(era.years[1]).slice(-2)}`);
const num = (v) => { const n = parseFloat(v); return Number.isFinite(n) ? n : 0; };
const filledOf = (draft) => draft.filledSlots.length;

// ── 3 · Giriş ───────────────────────────────────────────────────────────────
function useTopScore(mode) {
  const [top, setTop] = useState({ mode: null, entry: null });
  useEffect(() => {
    let alive = true;
    fetch(apiUrl(`/api/leaderboard?limit=1&mode=${mode}`))
      .then((r) => r.json())
      .then((d) => { if (alive) setTop({ mode, entry: d.entries?.[0] || null }); })
      .catch(() => { if (alive) setTop({ mode, entry: null }); });
    return () => { alive = false; };
  }, [mode]);
  return top.mode === mode ? top.entry : null;
}

export function HomeScreen({ draft, isGuest, onClose, onLeaderboard }) {
  const ready = draft.seasons.length > 0;
  const top = useTopScore(draft.mode);
  const modes = [["classic", "Classic", "One pick per spin. Jokers help."], ["salarycap", "Salary Cap", "100% budget, nine contracts."]];
  return (
    <>
      <Head onBack={onClose} backLabel="Back to Discover" title="Lineup Builder" sub="Games by Primary Arch" />
      <main className="arc-main">
        <div className="arc-stack" style={{ gap: 10 }}>
          <small className="arc-label">Basketball</small>
          <h1 className="arc-h1">Draft nine.<br /><span className="arc-gold">Simulate the season.</span></h1>
        </div>

        <section className="arc-panel arc-stack" style={{ gap: 10 }}>
          <small className="arc-label">Mode</small>
          <div role="radiogroup" aria-label="Draft mode" className="arc-grid-2">
            {modes.map(([id, label, blurb]) => (
              <button key={id} type="button" role="radio" aria-checked={draft.mode === id} className="arc-mode" onClick={() => draft.setMode(id)}>
                <strong>{label}</strong><span>{blurb}</span>
              </button>
            ))}
          </div>
        </section>

        <section className="arc-panel arc-stack" style={{ gap: 12 }}>
          <small className="arc-label">How it plays</small>
          <ol className="arc-steps">
            {["Pick an era, then spin a season and a team", "Take one player, set his position", "Nine times, then choose a coach", "Get a Lineup Fit, then run the season"].map((t, i) => (
              <li key={t}><b>{i + 1}</b><span>{t}</span></li>
            ))}
          </ol>
        </section>

        <div className="arc-row" style={{ justifyContent: "space-between", minHeight: 44 }}>
          <span className="arc-body">Top score · <b className="arc-strong">{top ? `${top.pct} ${top.grade}` : "—"}</b></span>
          <button type="button" className="arc-link" onClick={onLeaderboard}>Leaderboard ›</button>
        </div>
      </main>
      <footer className="arc-foot">
        <button type="button" className="arc-cta" disabled={!ready} onClick={draft.beginEraPick}>{ready ? "Start draft" : "Loading…"}</button>
        {isGuest && <span className="arc-foot-note">Playing as guest. Sign in only to post scores.</span>}
      </footer>
    </>
  );
}

// ── 4 · Dönem ───────────────────────────────────────────────────────────────
export function EraScreen({ draft, onBack }) {
  const [picked, setPicked] = useState(null);
  return (
    <>
      <Head onBack={onBack} title="Pick an era" sub={`Step 1 · ${MODE_LABEL[draft.mode]}`} />
      <main className="arc-main" style={{ gap: 10 }}>
        <p className="arc-body">The era sets which archetypes are meta. It changes your Lineup Fit.</p>
        <div role="radiogroup" aria-label="Era" className="arc-stack" style={{ gap: 8 }}>
          {ERAS.map((era) => (
            <button key={era.id} type="button" role="radio" aria-checked={picked?.id === era.id} className="arc-era"
              onClick={() => setPicked(era)}>
              <i style={{ background: ERA_HEX[era.id] }} />
              <span className="arc-era-text"><strong>{era.label}</strong><span>{ERA_META_BLURB[era.id]}</span></span>
              <small className="arc-label">{eraYears(era)}</small>
            </button>
          ))}
        </div>
      </main>
      <footer className="arc-foot">
        <button type="button" className="arc-cta" disabled={!picked} onClick={() => draft.chooseEra(picked)}>
          {picked ? `Spin with ${picked.label}` : "Pick an era"}
        </button>
        <button type="button" className="arc-ghost" onClick={draft.randomEra}>Random era</button>
      </footer>
    </>
  );
}

// ── Jokerler (5, 6, 6c) ─────────────────────────────────────────────────────
const JOKERS = [
  ["reTeam", "Team", "jokerReTeam", "Re-spin the team, keep the season"],
  ["reYear", "Year", "jokerReYear", "Re-spin the season, keep the team"],
  ["reBoth", "Both", "jokerReBoth", "Re-spin season and team"],
  ["double", "Pick 2", "jokerDouble", "Take two players from this roster"],
  ["discover", "Discover", "jokerDiscover", "Reveal overall ratings for this roster"],
];

function Jokers({ draft, live, reveal = false }) {
  return (
    <div role="toolbar" aria-label="Jokers" className="arc-jokers">
      {JOKERS.map(([key, label, action, hint]) => {
        const on = (key === "double" && draft.doubleActive) || (key === "discover" && (draft.discoverActive || reveal));
        const spent = !on && !draft.jokerAvailable[key];
        return (
          <button key={key} type="button" title={hint} aria-label={`${label} joker — ${spent ? "used" : hint}`}
            className={`arc-joker${on ? " is-on" : ""}${spent ? " is-spent" : ""}`}
            disabled={spent || !live} aria-pressed={on || undefined}
            onClick={() => !on && draft[action]()}>
            {label}
          </button>
        );
      })}
    </div>
  );
}

// ── 5 · Çark ────────────────────────────────────────────────────────────────
// Zaman çizelgesi (RankIt Spin Demo): sezon makarası 0–1.3 sn, takım makarası
// 0.5 sn'de başlar 1.9 sn'de iner; her iniş 120 ms damga; 2.1 sn'de düğme
// "See the players" olur. Motor (spinMs 500) her zaman bu çizelgenin önünde
// biter; makara hedefi motordan gelir. Hareket azaltmada doğrudan iniş hâli.
const ROW = 52;
const LAPS = 24;
const SEASON_END = 1.3;
const TEAM_START = 0.5;
const TEAM_RUN = 1.4;
const ease = (x) => 1 - (1 - x) ** 4;
const clamp01 = (x) => Math.max(0, Math.min(1, x));
const strip = (items, target) => {
  const n = items.length;
  if (!n) return null;
  // LAPS+2 öğe: indeks LAPS hedef, sonuncusu inişte alttaki komşu satır.
  return Array.from({ length: LAPS + 2 }, (_, k) => items[(((target - LAPS + k) % n) + n) % n]);
};
// Takım hedefi gelmeden (sezon inip o sezonun listesi yüklenene kadar) makara
// bu kısaltmalarla döner; hedef gelince şerit gerçek listeyle değişir.
const FILLER_TEAMS = ["ATL", "BOS", "CHI", "DAL", "DEN", "DET", "GSW", "HOU", "LAL", "MIA", "MIL", "NYK", "PHX", "SAS", "TOR", "UTA"];
const reducedMotion = () => globalThis.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

function useReels(draft) {
  // Saat ve makara şeritleri yalnız rAF geri çağrısında güncellenir; render
  // yalnız durumu okur. Motorun son hâli `live` üzerinden okunur.
  const live = useRef(draft);
  useEffect(() => { live.current = draft; });
  const [run, setRun] = useState(null);
  const { spinSeq, phase } = draft;
  const active = spinSeq > 0 && phase !== "await_spin";

  useEffect(() => {
    if (!active) return undefined;
    const reduced = reducedMotion();
    const t0 = performance.now();
    let cur = null;
    let raf = 0;
    let to = 0;
    // rAF görünür sayfada her kare; arka planda (rAF durur) zamanlayıcı yedeği
    // turu yine de bitirir. İkisinden önce gelen diğerini iptal eder.
    const stop = () => { cancelAnimationFrame(raf); clearTimeout(to); };
    const schedule = () => { stop(); raf = requestAnimationFrame(tick); to = setTimeout(tick, 150); };
    const tick = () => {
      stop();
      const d = live.current;
      const now = (performance.now() - t0) / 1000;
      if (!cur) {
        const spinsSeason = d.spinKind === "both" || d.spinKind === "season";
        const fill = d.spinKind === "both" ? strip(d.teamPool.length ? d.teamPool : FILLER_TEAMS, 0) : null;
        cur = { seq: spinSeq, kind: d.spinKind, reduced, season: spinsSeason ? strip(d.seasons, d.targetSIdx) : null, team: fill, teamAt: TEAM_START, teamKnown: false };
      }
      const spinsTeam = cur.kind === "both" || cur.kind === "team";
      // Takım hedefi sezon indikten sonra belli olur (o sezonun takım listesi);
      // takım jokeri boş rosterda bir kez daha çevirirse şerit yeni hedefe kayar.
      if (spinsTeam && d.spinSeq === cur.seq && d.phase !== "spin_season" && d.teamPool.length) {
        // 1.4 sn'ye kadar gelen hedef çizelgeyi bozmaz (iniş 1.9 sn); geç gelirse
        // iniş hedeften 0.5 sn sonraya kayar.
        if (!cur.teamKnown) {
          const teamAt = reduced || cur.kind === "team" ? 0 : Math.max(TEAM_START, now - (TEAM_RUN - 0.5));
          cur = { ...cur, team: strip(d.teamPool, d.targetTIdx), teamAt, teamKnown: true };
        } else if (d.phase === "spin_team" && cur.team[LAPS] !== d.teamPool[d.targetTIdx]) {
          cur = { ...cur, team: strip(d.teamPool, d.targetTIdx) };
        }
      }
      setRun({ ...cur, now: reduced ? Infinity : now });
      const teamEnd = spinsTeam ? (cur.teamKnown ? cur.teamAt + TEAM_RUN : Infinity) : 0;
      if (now < 8 && now < Math.max(SEASON_END, teamEnd) + 0.6) schedule();
    };
    schedule();
    return stop;
  }, [spinSeq, active]);

  const r = active && run?.seq === spinSeq ? run : null;
  if (!r) {
    return {
      landed: !active, time: Infinity,
      season: { rows: ["—"], pos: 0, stampAt: Infinity }, team: { rows: ["—"], pos: 0, stampAt: Infinity },
    };
  }
  const spinsTeam = r.kind === "both" || r.kind === "team";
  const time = r.now;
  // Dönmeyen makara (Team/Year jokeri) yerinde durur: motorun seçtiği değer.
  const still = (v) => [v || "—"];
  const seasonP = r.season ? ease(clamp01(time / SEASON_END)) : 0;
  const teamRaw = r.team ? ease(clamp01((time - r.teamAt) / TEAM_RUN)) : 0;
  const teamP = r.teamKnown ? teamRaw : Math.min(teamRaw, 0.85);
  const seasonLand = r.season ? SEASON_END : 0;
  const teamLand = spinsTeam ? (r.teamKnown ? r.teamAt + TEAM_RUN : Infinity) : 0;
  return {
    landed: time >= Math.max(seasonLand, teamLand) + 0.2,
    time,
    season: { rows: r.season || still(draft.chosenSeason), pos: seasonP * LAPS, stampAt: r.season ? seasonLand : Infinity },
    // Hareket azaltmada dolgu şeridi hiç kaymaz: hedef gelene kadar boş satır.
    team: r.reduced && spinsTeam && !r.teamKnown ? { rows: ["—"], pos: 0, stampAt: Infinity, waiting: true } : {
      rows: r.team || (spinsTeam ? [""] : still(draft.chosenTeam)),
      pos: teamP * LAPS, stampAt: r.teamKnown ? teamLand : Infinity, waiting: spinsTeam && !r.teamKnown,
    },
  };
}

function Reel({ label, rows, pos, stampAt, time, kind, waiting }) {
  const center = Math.round(pos);
  const k = clamp01((time - stampAt) / 0.12);
  const scale = Number.isFinite(stampAt) && time >= stampAt && k < 1 ? 1 + 0.03 * Math.sin(k * Math.PI) : 1;
  return (
    <section aria-label={`${label} reel`} className={`arc-reel is-${kind}`} style={{ transform: `scale(${scale})` }}>
      <small className="arc-label">{label}</small>
      <div className="arc-reel-window" aria-hidden="true">
        <i className="top" /><i className="bot" />
        <div className="arc-reel-strip" style={{ transform: `translateY(${-pos * ROW}px)` }}>
          {["", ...rows].map((s, j) => (
            <div key={j} className={j - 1 === center && !waiting ? "hit" : ""}>{s}</div>
          ))}
        </div>
      </div>
    </section>
  );
}

export function SpinScreen({ draft, onLeave, onSeePlayers }) {
  const { phase, filledSlots, simEra, mode, statusMsg, chosenSeason, chosenTeam } = draft;
  const reels = useReels(draft);
  const ready = phase === "pick_player" && reels.landed;
  const waiting = phase === "await_spin";
  const label = waiting ? "Spin" : ready ? "See the players" : reels.landed ? "Loading the roster…" : "Spinning";
  const pickNo = Math.min(9, filledSlots.length + 1);
  return (
    <>
      <Head onBack={onLeave} backLabel="Leave the draft" title="Spin" sub={`Pick ${pickNo} of 9 · ${simEra?.label || MODE_LABEL[mode]}`}
        right={<span className="arc-count">{filledSlots.length}/9</span>} />
      <main className="arc-main arc-spin">
        <Pips filled={filledSlots.length} next={ready} />
        <Reel label="Season" kind="season" time={reels.time} {...reels.season} />
        <Reel label="Team" kind="team" time={reels.time} {...reels.team} />
        <Jokers draft={draft} live={ready} />
        <p role="status" className="arc-sr">
          {ready ? `Landed on ${chosenSeason} ${chosenTeam}.` : statusMsg || (waiting ? "" : "Spinning…")}
        </p>
        {statusMsg && !ready && <p className="arc-status">{statusMsg}</p>}
      </main>
      <footer className="arc-foot">
        <button type="button" className="arc-cta is-spin" disabled={!waiting && !ready}
          onClick={() => (waiting ? draft.startFullSpin() : onSeePlayers())}>{label}</button>
      </footer>
    </>
  );
}

// ── 6 · Oyuncu seçimi (+6b, +6c, +7 pozisyon paneli) ────────────────────────
const SORTS = [["PTS", "PTS"], ["REB", "REB"], ["AST", "AST"]];
const COST_SORT = ["COST", "Cost"];

const ovrOf = (p) => Math.round(num(p.overall_score) * 100);

function PlayerRow({ p, salary, spendCap, reveal, selected, onTap }) {
  const price = salary ? priceOf(p) : null;
  const over = salary && price > spendCap;
  const sec = getSecondaryPos(p);
  const stat = (k) => num(p[k]).toFixed(1);
  const statsLabel = `${stat("PTS")} points, ${stat("REB")} rebounds, ${stat("AST")} assists`;
  return (
    <button type="button" role="radio" aria-checked={selected} className={`arc-prow${salary ? "" : " no-cost"}${reveal ? " has-ovr" : ""}${over ? " is-over" : ""}`}
      aria-label={`${p.PLAYER_NAME}, ${getPrimaryPos(p)}${p.primary_arch ? ` ${p.primary_arch}` : ""}, ${statsLabel}${salary ? `, costs ${price}%${over ? ", over your cap" : ""}` : ""}${reveal ? `, overall ${ovrOf(p)}` : ""}`}
      onClick={() => onTap(p, over)}>
      <span className="arc-prow-who">
        <strong>{p.PLAYER_NAME}</strong>
        <span><i style={{ background: ARCHETYPE_COLOR[p.primary_arch] || "#8a8a94" }} />{getPrimaryPos(p)}{sec ? `/${sec}` : ""}{p.primary_arch ? ` · ${p.primary_arch}` : ""}</span>
      </span>
      <b>{stat("PTS")}</b>
      <b>{stat("REB")}</b>
      <b>{stat("AST")}</b>
      {salary && <b className="cost">{price}%</b>}
      {reveal && <b className="ovr">{ovrOf(p)}</b>}
    </button>
  );
}

export function PositionSheet({ draft, reveal }) {
  const p = draft.pickedPlayer;
  const primary = getPrimaryPos(p);
  const sec = getSecondaryPos(p);
  const firstOpen = !draft.lineup[primary] ? primary : POSITIONS.find((s) => !draft.lineup[s]) || BENCH_SLOTS.find((s) => !draft.lineup[s]);
  const [slot, setSlot] = useState(firstOpen);
  const tag = (pos) => {
    if (pos === primary) return ["Primary", "is-primary"];
    if (BENCH_SLOTS.includes(pos)) return ["Bench", ""];
    const pen = posPenaltyFor(p, pos);
    if (pen >= 1) return ["Versatile", ""];
    return [pen >= 0.9 ? "−10%" : "−25%", "is-penalty"];
  };
  const [slotTag] = slot ? tag(slot) : [""];
  return (
    <Sheet label={`Place ${p.PLAYER_NAME}`} onClose={draft.cancelPick}>
      <div className="arc-stack" style={{ gap: 6 }}>
        <small className="arc-label">{p.PLAYER_NAME} · {primary}{p.primary_arch ? ` · ${p.primary_arch}` : ""}</small>
        <div className="arc-row" style={{ justifyContent: "space-between", alignItems: "baseline" }}>
          <h2 className="arc-h2">Place {lastName(p.PLAYER_NAME)}</h2>
          <small className="arc-label">{primary}{sec ? ` · ${sec}` : ""}</small>
        </div>
      </div>
      <p className="arc-line">{num(p.PTS).toFixed(1)} PTS · {num(p.REB).toFixed(1)} REB · {num(p.AST).toFixed(1)} AST{p._cost != null ? ` · ${p._cost}%` : ""}{reveal ? ` · OVR ${ovrOf(p)}` : ""}</p>
      <div role="radiogroup" aria-label="Starting position" className="arc-stack" style={{ gap: 6 }}>
        {POSITIONS.map((pos) => {
          const taken = draft.lineup[pos];
          const [label, cls] = tag(pos);
          return (
            <button key={pos} type="button" role="radio" aria-checked={slot === pos} disabled={!!taken}
              className={`arc-slot-row ${cls}`} onClick={() => setSlot(pos)}
              aria-label={`${pos}: ${taken ? taken.PLAYER_NAME : `empty, ${label}`}`}>
              <b>{pos}</b>
              <span className={taken ? "" : "is-empty"}>{taken ? taken.PLAYER_NAME : "Empty"}</span>
              {!taken && <small className="arc-label">{label}</small>}
            </button>
          );
        })}
      </div>
      <div role="radiogroup" aria-label="Bench" className="arc-grid-4">
        {BENCH_SLOTS.map((b) => {
          const taken = draft.lineup[b];
          return (
            <button key={b} type="button" role="radio" aria-checked={slot === b} disabled={!!taken}
              className="arc-bench-btn" onClick={() => setSlot(b)} aria-label={`${b}: ${taken ? taken.PLAYER_NAME : "empty"}`}>
              {taken ? lastName(taken.PLAYER_NAME) : b}
            </button>
          );
        })}
      </div>
      <p className="arc-note">Primary slot: no penalty. Second slot −10%. Elsewhere −25%. Bench never takes a penalty.</p>
      <button type="button" className="arc-cta" disabled={!slot} onClick={() => draft.pickPos(slot)}>
        {slot ? `Place at ${slot}${slotTag.startsWith("−") ? ` · ${slotTag}` : ""}` : "Pick a slot"}
      </button>
    </Sheet>
  );
}

export function DraftScreen({ draft, reveal, onLeave, onRoster }) {
  const salary = draft.mode === "salarycap";
  const sorts = salary ? [COST_SORT, ...SORTS] : SORTS;
  const [sortKey, setSortKey] = useState(sorts[0][0]);
  const [sel, setSel] = useState(null);
  const [overMsg, setOverMsg] = useState("");
  const [shake, setShake] = useState("");
  // Discover açıldıysa OVR de sıralama seçeneği olur; yeni rosterda eski sıraya döner.
  const sortOptions = reveal ? [...sorts, ["OVR", "OVR"]] : sorts;
  const activeSort = sortKey === "OVR" && !reveal ? sorts[0][0] : sortKey;
  // Bir rosterda ~15 oyuncu: her render'da sıralamak ucuz (React Compiler zaten önbelleğe alır).
  const base = draft.posFilter ? draft.players.filter((p) => posGroupOf(p) === draft.posFilter) : draft.players;
  const sortValue = (p) => (activeSort === "COST" ? priceOf(p) : activeSort === "OVR" ? ovrOf(p) : num(p[activeSort]));
  const list = [...base].sort((a, b) => sortValue(b) - sortValue(a));
  // Seçili oyuncu listeden düştüyse (filtre, yeni tur) seçim de düşer.
  const picked = sel && list.find((p) => p.PLAYER_NAME === sel) ? draft.players.find((p) => p.PLAYER_NAME === sel) : null;
  const filled = filledOf(draft);
  const pct = Math.max(0, Math.min(100, draft.budgetLeft));
  const capHex = pct <= 15 ? "#f87171" : "#FFB11B";
  const sortLabel = sortOptions.find(([k]) => k === activeSort)?.[1] || "PTS";
  const nextSort = () => setSortKey(sortOptions[(sortOptions.findIndex(([key]) => key === activeSort) + 1) % sortOptions.length][0]);

  const tap = (p, over) => {
    if (over) {
      setSel(null);
      setOverMsg(`${p.PLAYER_NAME} costs ${priceOf(p)}%. You can spend ${Math.max(0, draft.spendCap)}% on this pick.`);
      setShake(p.PLAYER_NAME);
      globalThis.navigator?.vibrate?.(30);
      return;
    }
    setOverMsg("");
    setSel(p.PLAYER_NAME);
  };
  useEffect(() => {
    if (!shake) return undefined;
    const id = setTimeout(() => setShake(""), 160);
    return () => clearTimeout(id);
  }, [shake]);

  const cta = picked
    ? `Take ${picked.PLAYER_NAME}${salary ? ` · ${priceOf(picked)}%` : ""}`
    : draft.doubleActive ? "Pick 2 — take a player" : "Pick a player";

  return (
    <>
      <Head onBack={onLeave} backLabel="Leave the draft" title={`${draft.chosenSeason} ${draft.chosenTeam}`}
        sub={`Pick ${Math.min(9, filled + 1)} of 9 · ${MODE_LABEL[draft.mode]}`}
        right={<span className="arc-count">{filled}/9</span>} />

      <main className="arc-main arc-draft">
        <Pips filled={filled} onOpen={onRoster} />
        {salary && (
          <div className="arc-stack" style={{ gap: 6 }} aria-label={`Salary cap ${draft.budgetLeft}% left, this pick up to ${draft.spendCap}%`}>
            <div className="arc-row" style={{ justifyContent: "space-between" }}>
              <small className="arc-label">Salary cap</small>
              <small className="arc-label arc-strong">{draft.budgetLeft}% left</small>
            </div>
            <span className="arc-bar-track"><i style={{ width: `${100 - pct}%`, background: capHex }} /></span>
          </div>
        )}
        {draft.statusMsg && <p role="status" className="arc-status">{draft.statusMsg}</p>}

        <div className="arc-filters">
          <div role="group" aria-label="Position filter" className="arc-row" style={{ gap: 8 }}>
            {[["", "All"], ["G", "G"], ["F", "F"], ["C", "C"]].map(([k, l]) => (
              <button key={l} type="button" className="arc-chip" aria-pressed={draft.posFilter === k} onClick={() => draft.setPosFilter(k)}>{l}</button>
            ))}
          </div>
          <button type="button" className="arc-chip" onClick={nextSort} aria-label={`Sorted by ${sortLabel}. Change sort`}>{sortLabel} ▾</button>
        </div>

        {reveal && (
          <div className="arc-discover" role="status">
            <small className="arc-label arc-gold">Discover active</small>
            <span>Overall ratings show in the last column for this roster</span>
          </div>
        )}

        <div role="radiogroup" aria-label="Players" className="arc-ptable">
          <div className={`arc-prow is-head${salary ? "" : " no-cost"}${reveal ? " has-ovr" : ""}`} aria-hidden="true">
            <span>Player</span><span>PTS</span><span>REB</span><span>AST</span>{salary && <span>Cost</span>}{reveal && <span className="ovr">OVR</span>}
          </div>
          {list.map((p) => (
            <div key={p.PLAYER_NAME} className={shake === p.PLAYER_NAME ? "arc-shake" : undefined}>
              <PlayerRow p={p} salary={salary} spendCap={draft.spendCap} reveal={reveal}
                selected={picked?.PLAYER_NAME === p.PLAYER_NAME} onTap={tap} />
            </div>
          ))}
          {!list.length && <p className="arc-body" style={{ textAlign: "center", padding: 20 }}>No {draft.posFilter} players on this roster.</p>}
        </div>
      </main>

      <footer className="arc-foot">
        {overMsg ? <p role="alert" className="arc-over">{overMsg}</p> : <Jokers draft={draft} reveal={reveal} live={draft.phase === "pick_player"} />}
        <button type="button" className="arc-cta" disabled={!picked} onClick={() => { setSel(null); draft.pickPlayer(picked); }}>{cta}</button>
      </footer>

      {draft.phase === "pick_pos" && draft.pickedPlayer && <PositionSheet draft={draft} reveal={reveal} />}
    </>
  );
}

// ── 8 · Kadro ───────────────────────────────────────────────────────────────
export function RosterSheet({ draft, onClose }) {
  const { lineup, moveSrc, canRearrange, primaryCount, slotTap } = draft;
  const tap = (slot) => { if (canRearrange) slotTap(slot); };
  const filled = filledOf(draft);
  const slotBtn = (slot, bench) => {
    const pl = lineup[slot];
    return (
      <button key={slot} type="button" onClick={() => tap(slot)} disabled={!canRearrange && !pl}
        className={`arc-court-slot${bench ? " is-bench" : ""}${pl ? " is-filled" : ""}${pl?._isPrimary ? " is-primary" : ""}${moveSrc === slot ? " is-moving" : ""}`}
        aria-label={`${slot}: ${pl ? pl.PLAYER_NAME : "open"}${pl?._isPrimary ? ", primary" : ""}`}>
        <small className="arc-label">{slot}{pl?._isPrimary ? <> <StarIcon size={12} /></> : null}</small>
        <strong>{pl ? lastName(pl.PLAYER_NAME) : "—"}</strong>
      </button>
    );
  };
  return (
    <Sheet label="Your roster" onClose={onClose}>
      <div className="arc-row" style={{ justifyContent: "space-between" }}>
        <div className="arc-stack" style={{ gap: 6 }}>
          <h2 className="arc-h2">Your roster</h2>
          <small className="arc-label">{filled} of 9 placed · <StarIcon size={12} /> ×{primaryCount}</small>
        </div>
        <button type="button" className="arc-ghost is-small" onClick={onClose}>Done</button>
      </div>
      <div className="arc-court">
        <div className="arc-court-row">{slotBtn("PG")}</div>
        <div className="arc-court-row">{slotBtn("SG")}{slotBtn("SF")}</div>
        <div className="arc-court-row">{slotBtn("PF")}{slotBtn("C")}</div>
      </div>
      <div className="arc-stack" style={{ gap: 8 }}>
        <small className="arc-label">Bench</small>
        <div className="arc-grid-4">{BENCH_SLOTS.map((b) => slotBtn(b, true))}</div>
      </div>
      <p className="arc-note">
        {moveSrc ? `Moving ${lastName(lineup[moveSrc]?.PLAYER_NAME)} — tap where he goes.`
          : canRearrange ? "Swap or move a player: tap one, then a slot. Primary spots earn chemistry." : "Primary spots earn chemistry."}
      </p>
    </Sheet>
  );
}

// ── 9 · Koç ─────────────────────────────────────────────────────────────────
export function CoachScreen({ draft, onLeave, onRoster }) {
  const [picked, setPicked] = useState(null);
  return (
    <>
      <Head onBack={onLeave} backLabel="Leave the draft" title="Pick a coach" sub="Last step"
        right={<span className="arc-count">9/9</span>} />
      <main className="arc-main" style={{ gap: 10 }}>
        <p className="arc-body">Coaches move your rating and your playoff odds.</p>
        <div role="radiogroup" aria-label="Coach" className="arc-stack" style={{ gap: 8 }}>
          {draft.coachOptions.map((c) => (
            <button key={c.name} type="button" role="radio" aria-checked={picked?.name === c.name} className="arc-coach"
              onClick={() => setPicked(c)}>
              <span className="arc-stack" style={{ gap: 6, minWidth: 0, flex: "1 1 auto" }}>
                <strong>{c.name}</strong>
                <small className="arc-label">{c.years} · {c.champs === 1 ? "1 title" : `${c.champs} titles`}{c.tag ? ` · ${c.tag}` : ""}</small>
              </span>
              <span className="arc-grade"><small className="arc-label">Off</small><b>{c.off}</b></span>
              <span className="arc-grade"><small className="arc-label">Def</small><b>{c.def}</b></span>
            </button>
          ))}
        </div>
        <button type="button" className="arc-link" style={{ alignSelf: "center" }} onClick={onRoster}>View roster ›</button>
      </main>
      <footer className="arc-foot">
        <button type="button" className="arc-cta" disabled={!picked} onClick={() => draft.pickCoach(picked)}>
          {picked ? `Hire ${picked.name}` : "Pick a coach"}
        </button>
      </footer>
    </>
  );
}

