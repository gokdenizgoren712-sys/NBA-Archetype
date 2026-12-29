import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { StarIcon } from "../../game/GameIcons";
import { SEO } from "../../hooks/useSEO";
import { useLang } from "../../contexts/LanguageContext";
import { rich } from "../../i18n/rich";
import PlayerCard from "../../components/PlayerCard";
import { KINDS, getPrediction, moveLabel } from "../../lib/predictions";
import "./arcade.css";

const PATH = "/basketball/game/predictions";

export default function Predictions() {
  const { t } = useLang();
  const [kind, setKind] = useState("mvp");
  return (
    <div className="ax pr">
      <SEO title={t("gm.pr.seo_title")} description={t("gm.pr.seo_desc")} path={PATH} />
      <div className="ax-head">
        <div>
          <p className="ax-eyebrow">{t("gm.pr.eyebrow")}</p>
          <h1>{t("gm.pr.h1")}</h1>
          <p className="ax-sub">{t("gm.pr.sub")}</p>
        </div>
        <p className="pl-actions"><Link className="ax-btn ghost" to={`${PATH}/guess`}>{t("gm.pr.season_picks")}</Link></p>
        <div className="ax-tabs" role="group" aria-label={t("gm.pr.tabs_aria")}>
          {KINDS.map(([k]) => <button key={k} type="button" aria-pressed={kind === k} onClick={() => setKind(k)}>{t(`gm.pr.kind.${k}`)}</button>)}
        </div>
      </div>
      {kind !== "mvp" && <p className="pl-actions"><Link className="ax-btn" to={`${PATH}/mine/${kind === "awards" ? "mvp" : kind}`}>{t("gm.pr.make_picks")}</Link><Link className="ax-btn ghost" to={`${PATH}/community/${kind === "awards" ? "mvp" : kind}`}>{t("gm.pr.community")}</Link></p>}
      <Panel key={kind} kind={kind} />
    </div>
  );
}

// kind değişince Panel `key` ile sıfırdan kurulur (efekt içinde state sıfırlamaya gerek kalmaz).
function Panel({ kind }) {
  const { t } = useLang();
  const [data, setData] = useState(null);
  const [err, setErr] = useState(null);
  useEffect(() => {
    let off = false;
    getPrediction(kind).then((d) => { if (!off) setData(d); }).catch((e) => { if (!off) setErr(e.message); });
    return () => { off = true; };
  }, [kind]);
  if (err) return <div className="ax-result" role="alert">{err}</div>;
  if (!data) return <p className="ax-note" aria-live="polite">{t("gm.pr.loading")}</p>;
  return (
    <>
      <p className="ax-bar"><span>{t("gm.pr.season_bar", { season: data.season })}</span><span>{t("gm.pr.updated", { day: data.day })}</span></p>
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
      {kind !== "awards" && <p className="ax-note pr-foot">{t("gm.pr.foot")}</p>}
    </>
  );
}

function Empty() { const { t } = useLang(); return <p className="ax-note">{t("gm.pr.empty")}</p>; }

function Side({ data }) {
  const { t, tp } = useLang();
  const items = data.items || [];
  if (!items.length) return null;
  const riser = items.filter((i) => i.move > 0).sort((a, b) => b.move - a.move)[0];
  const faller = items.filter((i) => i.move < 0).sort((a, b) => a.move - b.move)[0];
  const gap = items.length > 1 ? Math.round(items[0].score - items[1].score) : null;
  return (
    <aside className="pr-side" aria-label={t("gm.pr.side_aria")}>
      <p className="ax-eyebrow">{t("gm.pr.glance")}</p>
      <p className="pr-lead">{rich(gap != null ? tp("gm.pr.leads_by", gap) : t("gm.pr.leads"), { name: <strong>{items[0].name}</strong> })}</p>
      {riser && <p className="ax-note">{rich(t("gm.pr.riser", { m: riser.move }), { name: <strong>{riser.name}</strong> })}</p>}
      {faller && <p className="ax-note">{rich(t("gm.pr.faller", { m: faller.move }), { name: <strong>{faller.name}</strong> })}</p>}
      {!riser && !faller && <p className="ax-note">{t("gm.pr.no_move")}</p>}
      <p className="ax-eyebrow">{t("gm.pr.how")}</p>
      <p className="ax-note">{t("gm.pr.how_text")}</p>
      <div className="pr-sidelinks">
        <Link className="ax-btn" to={`${PATH}/mine/mvp`}>{t("gm.pr.make_mvp")}</Link>
        <Link className="ax-btn ghost" to={`${PATH}/community/mvp`}>{t("gm.pr.community")}</Link>
      </div>
    </aside>
  );
}

function Ladder({ items, compact }) {
  const { t } = useLang();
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
              <strong>{p.name}{!p.on_pace ? <span title={t("gm.pr.pace_title")} aria-label={t("gm.pr.pace_aria")}> <StarIcon size={14} /></span> : null}</strong>
              <span className="ax-note">{p.team} · {p.pos} · {p.arch}</span>
              <span className="pr-why">{p.why}</span>
            </div>
            <span className="pr-score">{Math.round(p.score)}</span>
            {!compact && hasMove && <span className={`pr-move ${m.tone}`}>{m.tone === "new" ? t("gm.pr.new") : m.text}</span>}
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
          <span className="ax-note">{p.on_pace ? null : <StarIcon size={14} />} {Math.round(p.score)}</span>
        </div>
      ))}
    </div>
  );
}

function AllStar({ data }) {
  const { t } = useLang();
  return (
    <div className="pr-conf">
      {["East", "West"].map((c) => (
        <section key={c} aria-label={t("gm.pr.allstars_aria", { c: t(`gm.pr.conf.${c}`) })}>
          <p className="ax-eyebrow">{t("gm.pr.starters", { c: t(`gm.pr.conf.${c}`) })}</p>
          <Cards items={data[c].starters} />
          <p className="ax-eyebrow">{t("gm.pr.reserves")}</p>
          <ul className="pr-bench">{data[c].reserves.map((p) => <li key={p.name}><strong>{p.name}</strong><span className="ax-note">{p.team} · {p.pos}</span><span>{Math.round(p.score)}</span></li>)}</ul>
        </section>
      ))}
    </div>
  );
}

function AllNba({ data }) {
  const { t } = useLang();
  return (
    <div className="pr-teams">
      {["first", "second", "third"].map((k) => (
        <section key={k} aria-label={t("gm.pr.allnba_aria", { l: t(`gm.pr.team.${k}`) })}>
          <p className="ax-eyebrow">{t(`gm.pr.team.${k}`)}</p>
          {data[k]?.length ? <Cards items={data[k]} /> : <Empty />}
        </section>
      ))}
    </div>
  );
}

function Awards({ awards }) {
  const { t } = useLang();
  return (
    <div className="pr-awards">
      {Object.entries(awards).map(([k, a]) => (
        <section key={k} aria-label={a.title}>
          <p className="ax-eyebrow">{a.title}</p>
          {a.items.length ? <Ladder items={a.items} compact /> : <p className="ax-note">{a.note || t("gm.pr.no_data")}</p>}
        </section>
      ))}
    </div>
  );
}
