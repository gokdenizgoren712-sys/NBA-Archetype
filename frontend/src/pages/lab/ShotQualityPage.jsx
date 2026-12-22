import { useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { history, withinNoise } from "../../lib/history";
import { useDebounced, useHistory, useSeasons } from "../history/useHistory";
import { HistoryState } from "../history/HistoryHub";
import { Net, SeasonSelect, Segmented } from "../history/parts";
import { MinutesInput, PlayerSearch, SearchHint } from "./labParts";

const SORTS = ["poe_per100", "poe", "xpts_per_shot", "hardest"];

// PoE/100 ± SE: belirsizlik her zaman yanında; 2·SE içindeki fark "gürültü içinde" diye soluk gösterilir.
function Poe({ value, se, digits = 1 }) {
  const { t, fmtNumber } = useLang();
  const noise = withinNoise(value, se);
  return (
    <span className={noise ? "hi-noise" : undefined} title={noise ? t("lab.sq.noise") : undefined}>
      <Net value={value} digits={digits} />
      {typeof se === "number" && <small className="hi-se"> ±{fmtNumber(se, { maximumFractionDigits: 1, minimumFractionDigits: 1 })}</small>}
    </span>
  );
}

// Toplam PoE aynı belirsizliğe bağlı: SE_toplam = SE/100 · FGA; hata payı içindeyse /100 ile birlikte soluk.
function PoeTotal({ p }) {
  const se = typeof p.poe_se_per100 === "number" && typeof p.fga === "number" ? (p.poe_se_per100 * p.fga) / 100 : null;
  return <span className={withinNoise(p.poe, se) ? "hi-noise" : undefined}><Net value={p.poe} /></span>;
}

function ByPlayer({ season }) {
  const { t, fmtNumber, fmtPct } = useLang();
  const [q, setQ] = useState("");
  const pq = useDebounced(q, 2);
  const r = useHistory(() => (pq ? history.shotQuality({ season, player: pq }) : Promise.resolve(null)), [season, pq]);
  const d = r.data;
  return (
    <>
      <div className="hi-filters"><PlayerSearch value={q} onChange={setQ} /></div>
      {!pq && <SearchHint idle />}
      {pq && (
        <HistoryState loading={r.loading} error={r.error?.notFound ? null : r.error} noData={r.noData}>
          {r.error?.notFound && <SearchHint error={r.error} />}
          {d && (
            <section className="hi-card">
              <div className="ex-h"><span>{d.player}</span><em>{d.season}</em></div>
              <div className="hi-stats">
                <div><b><Poe value={d.poe_per100} se={d.poe_se_per100} /></b><span>{t("lab.sq.poe100")}</span></div>
                <div><b><PoeTotal p={d} /></b><span>{t("lab.sq.poe")}</span></div>
                <div><b>{fmtNumber(d.xpts_per_shot, { maximumFractionDigits: 3, minimumFractionDigits: 3 })}</b><span>{t("lab.sq.xpts_shot")}</span></div>
                <div><b><Net value={d.shot_quality} digits={3} /></b><span>{t("lab.sq.diet")}</span></div>
                <div><b>{fmtNumber(d.fga)}</b><span>{t("lab.sm.fga")}</span></div>
                {typeof d.poe_percentile === "number" && <div><b>{fmtPct(d.poe_percentile)}</b><span>{t("lab.sq.pct")}</span></div>}
              </div>
              <p className="hi-note">{t("lab.sq.diet_hint", { league: fmtNumber(d.league_xpts_per_shot, { maximumFractionDigits: 3, minimumFractionDigits: 3 }) })}</p>
              {d.groups?.length > 0 && (
                <div className="hi-tablewrap">
                  <table className="hi-table">
                    <thead><tr><th>{t("lab.sq.group")}</th><th className="num">{t("lab.sm.fga")}</th><th className="num">{t("lab.sq.pts_shot")}</th><th className="num">{t("lab.sq.xpts_shot")}</th><th className="num">{t("lab.sq.poe100")}</th></tr></thead>
                    <tbody>{d.groups.map((g) => (
                      <tr key={g.group}><td><b>{t(`lab.sq.g_${g.group}`)}</b></td><td className="num">{fmtNumber(g.fga)}</td>
                        <td className="num">{fmtNumber(g.pts_per_shot, { maximumFractionDigits: 3, minimumFractionDigits: 3 })}</td>
                        <td className="num">{fmtNumber(g.xpts_per_shot, { maximumFractionDigits: 3, minimumFractionDigits: 3 })}</td>
                        <td className="num"><Net value={g.poe_per100} /></td></tr>
                    ))}</tbody>
                  </table>
                </div>
              )}
              <p className="hi-note">{t("lab.sq.caveat")}</p>
            </section>
          )}
        </HistoryState>
      )}
    </>
  );
}

function Leaders({ season }) {
  const { t, fmtNumber } = useLang();
  const [sort, setSort] = useState("poe_per100"), [minFga, setMinFga] = useState(300);
  const r = useHistory(() => history.shotQualityLeaders({ season, sort, min_fga: minFga || 1, limit: 20 }), [season, sort, minFga]);
  const rows = r.data?.players || [];
  const f3 = (v) => fmtNumber(v, { maximumFractionDigits: 3, minimumFractionDigits: 3 });
  // Seçili sıralama ölçütü oyuncu adının hemen yanında; mobilde yalnız o kolon kalır (diğerleri m-hide).
  const cols = [
    { key: "poe_per100", label: t("lab.sq.poe100"), cell: (p) => <Poe value={p.poe_per100} se={p.poe_se_per100} /> },
    { key: "poe", label: t("lab.sq.poe"), cell: (p) => <PoeTotal p={p} /> },
    { key: "xpts_per_shot", label: t("lab.sq.xpts_shot"), cell: (p) => f3(p.xpts_per_shot) },
    { key: "fga", label: t("lab.sm.fga"), cell: (p) => fmtNumber(p.fga) },
  ];
  const selKey = sort === "hardest" ? "xpts_per_shot" : sort;
  const ordered = [cols.find((c) => c.key === selKey), ...cols.filter((c) => c.key !== selKey)];
  return (
    <>
      <div className="hi-filters">
        <Segmented value={sort} onChange={setSort} label={t("hi.f.sort")} options={SORTS.map((s) => ({ value: s, label: t(`lab.sq.sort_${s}`) }))} />
        <MinutesInput value={minFga} onChange={setMinFga} label={t("lab.sq.min_fga")} />
      </div>
      <HistoryState loading={r.loading} error={r.error} noData={r.noData}>
        {r.data && (
          <section className="hi-card">
            <div className="ex-h"><span>{t("lab.sq.title", { season: r.data.season })}</span></div>
            {rows.length ? (
              <div className="hi-tablewrap">
                <table className="hi-table">
                  <thead><tr><th>#</th><th>{t("hi.col.player")}</th>{ordered.map((c, i) => <th key={c.key} className={`num${i ? " hi-m-hide" : ""}`}>{c.label}</th>)}</tr></thead>
                  <tbody>{rows.map((p, i) => (
                    <tr key={p.person_id ?? p.player}><td>{i + 1}</td><td><b>{p.player}</b></td>
                      {ordered.map((c, j) => <td key={c.key} className={`num${j ? " hi-m-hide" : ""}`}>{c.cell(p)}</td>)}</tr>
                  ))}</tbody>
                </table>
              </div>
            ) : <p className="ex-muted">{t("lab.empty")}</p>}
            <p className="hi-note">{t("lab.sq.caveat")}</p>
          </section>
        )}
      </HistoryState>
    </>
  );
}

export default function ShotQualityPage() {
  const { t } = useLang();
  const seasons = useSeasons("f4");
  const [mode, setMode] = useState("leaders"), [season, setSeason] = useState("");
  return (
    <>
      <div className="hi-filters">
        <Segmented value={mode} onChange={setMode} label={t("lab.sm.mode")} options={[{ value: "leaders", label: t("lab.ft.leaders") }, { value: "player", label: t("lab.sm.by_player") }]} />
        <SeasonSelect value={season} onChange={setSeason} seasons={seasons} />
      </div>
      <p className="hi-note">{t("lab.sq.def")}</p>
      {mode === "player" ? <ByPlayer season={season} /> : <Leaders season={season} />}
    </>
  );
}
