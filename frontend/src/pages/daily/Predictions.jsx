import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { SEO } from "../../hooks/useSEO";
import PlayerCard from "../../components/PlayerCard";
import { KINDS, getPrediction, moveLabel } from "../../lib/predictions";
import "./arcade.css";

const PATH = "/basketball/game/predictions";

export default function Predictions() {
  const [kind, setKind] = useState("mvp");
  return (
    <div className="ax pr">
      <SEO title="Predictions — MVP Ladder, All-Star, All-NBA" description="Primary Arch's data-backed predictions: MVP ladder, All-Star teams, All-NBA and award races for the current season." path={PATH} />
      <div className="ax-head">
        <div>
          <p className="ax-eyebrow">Games · predictions</p>
          <h1>Predictions</h1>
          <p className="ax-sub">Our model's picks for the current season — overall score, BPM, team success and availability, updated daily.</p>
        </div>
        <p className="pl-actions"><Link className="ax-btn ghost" to={`${PATH}/guess`}>Season picks — win totals, standings, champion</Link></p>
        <div className="ax-tabs" role="group" aria-label="Prediction">
          {KINDS.map(([k, l]) => <button key={k} type="button" aria-pressed={kind === k} onClick={() => setKind(k)}>{l}</button>)}
        </div>
      </div>
      {kind !== "mvp" && <p className="pl-actions"><Link className="ax-btn" to={`${PATH}/mine/${kind === "awards" ? "mvp" : kind}`}>Make your own picks</Link><Link className="ax-btn ghost" to={`${PATH}/community/${kind === "awards" ? "mvp" : kind}`}>Community picks</Link></p>}
      <Panel key={kind} kind={kind} />
    </div>
  );
}

// kind değişince Panel `key` ile sıfırdan kurulur (efekt içinde state sıfırlamaya gerek kalmaz).
function Panel({ kind }) {
  const [data, setData] = useState(null);
  const [err, setErr] = useState(null);
  useEffect(() => {
    let off = false;
    getPrediction(kind).then((d) => { if (!off) setData(d); }).catch((e) => { if (!off) setErr(e.message); });
    return () => { off = true; };
  }, [kind]);
  if (err) return <div className="ax-result" role="alert">{err}</div>;
  if (!data) return <p className="ax-note" aria-live="polite">Loading…</p>;
  return (
    <>
      <p className="ax-bar"><span>{data.season} season</span><span>Updated {data.day}</span></p>
      {data.message && <p className="ax-note" role="note">{data.message}</p>}
      {kind === "mvp" && (
        <div className="pr-split">
          <Ladder items={data.items} />
          <Side data={data} />
        </div>
      )}
      {kind === "all-star" && <AllStar data={data} />}
      {kind === "all-nba" && <AllNba data={data} />}
      {kind === "awards" && <Awards awards={data.awards} />}
      {kind !== "awards" && <p className="ax-note pr-foot">★ = projected to miss the 65-game minimum at the current pace; still reachable with the games left.</p>}
    </>
  );
}

function Empty() { return <p className="ax-note">No eligible players yet.</p>; }

function Side({ data }) {
  const items = data.items || [];
  if (!items.length) return null;
  const riser = items.filter((i) => i.move > 0).sort((a, b) => b.move - a.move)[0];
  const faller = items.filter((i) => i.move < 0).sort((a, b) => a.move - b.move)[0];
  const gap = items.length > 1 ? Math.round(items[0].score - items[1].score) : null;
  return (
    <aside className="pr-side" aria-label="Ladder summary">
      <p className="ax-eyebrow">Race at a glance</p>
      <p className="pr-lead"><strong>{items[0].name}</strong> leads{gap != null ? ` by ${gap} ${gap === 1 ? "point" : "points"}` : ""}.</p>
      {riser && <p className="ax-note">▲ Biggest riser: <strong>{riser.name}</strong> (+{riser.move})</p>}
      {faller && <p className="ax-note">▼ Biggest faller: <strong>{faller.name}</strong> ({faller.move})</p>}
      {!riser && !faller && <p className="ax-note">Movement shows up from tomorrow — we compare each day's ladder to the last.</p>}
      <p className="ax-eyebrow">How it's scored</p>
      <p className="ax-note">Overall archetype score, BPM, team success and availability (can the player still reach 65 games?). The "why" line under each name shows the biggest drivers.</p>
      <div className="pr-sidelinks">
        <Link className="ax-btn" to={`${PATH}/mine/mvp`}>Make your MVP list</Link>
        <Link className="ax-btn ghost" to={`${PATH}/community/mvp`}>Community picks</Link>
      </div>
    </aside>
  );
}

function Ladder({ items, compact }) {
  if (!items?.length) return <Empty />;
  const hasMove = items.some((p) => p.is_new || p.move != null);
  return (
    <ol className={`pr-ladder${hasMove ? "" : " nomove"}`}>
      {items.map((p) => {
        const m = moveLabel(p);
        return (
          <li key={p.name} className={compact ? "compact" : ""}>
            <span className="pr-rank">{p.rank}</span>
            {!compact && <PlayerCard size="xs" interactive={false} player={p.card} />}
            <div className="pr-info">
              <strong>{p.name}{!p.on_pace ? <span title="Below 65-game pace" aria-label="below 65-game pace"> ★</span> : null}</strong>
              <span className="ax-note">{p.team} · {p.pos} · {p.arch}</span>
              <span className="pr-why">{p.why}</span>
            </div>
            <span className="pr-score">{Math.round(p.score)}</span>
            {!compact && hasMove && <span className={`pr-move ${m.tone}`}>{m.text}</span>}
          </li>
        );
      })}
    </ol>
  );
}

function Cards({ items }) {
  return (
    <div className="ch-row">
      {items.map((p) => (
        <div key={p.name} className="pr-cardwrap">
          <PlayerCard size="xs" interactive={false} player={p.card} />
          <span className="ax-note">{p.on_pace ? "" : "★ "}{Math.round(p.score)}</span>
        </div>
      ))}
    </div>
  );
}

function AllStar({ data }) {
  return (
    <div className="pr-conf">
      {["East", "West"].map((c) => (
        <section key={c} aria-label={`${c} All-Stars`}>
          <p className="ax-eyebrow">{c} · starters (2 guards, 3 frontcourt)</p>
          <Cards items={data[c].starters} />
          <p className="ax-eyebrow">Reserves</p>
          <ul className="pr-bench">{data[c].reserves.map((p) => <li key={p.name}><strong>{p.name}</strong><span className="ax-note">{p.team} · {p.pos}</span><span>{Math.round(p.score)}</span></li>)}</ul>
        </section>
      ))}
    </div>
  );
}

function AllNba({ data }) {
  return (
    <div className="pr-teams">
      {[["first", "1st Team"], ["second", "2nd Team"], ["third", "3rd Team"]].map(([k, l]) => (
        <section key={k} aria-label={`All-NBA ${l}`}>
          <p className="ax-eyebrow">{l}</p>
          {data[k]?.length ? <Cards items={data[k]} /> : <Empty />}
        </section>
      ))}
    </div>
  );
}

function Awards({ awards }) {
  return (
    <div className="pr-awards">
      {Object.entries(awards).map(([k, a]) => (
        <section key={k} aria-label={a.title}>
          <p className="ax-eyebrow">{a.title}</p>
          {a.items.length ? <Ladder items={a.items} compact /> : <p className="ax-note">{a.note || "No data yet."}</p>}
        </section>
      ))}
    </div>
  );
}
