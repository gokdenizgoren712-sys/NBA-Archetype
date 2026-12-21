import { useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { history, pctDiff, tripParts } from "../../lib/history";
import { useDebounced, useHistory, useSeasons } from "../history/useHistory";
import { HistoryState } from "../history/HistoryHub";
import { Net, SeasonSelect, Segmented } from "../history/parts";
import { MinutesInput, PlayerSearch, SearchHint } from "./labParts";

function Trip({ trip }) {
  const { t } = useLang();
  const p = tripParts(trip);
  return p.kind === "seq" ? t("lab.ft.trip_seq", { n: p.n, of: p.of }) : t(`lab.ft.trip_${p.kind}`);
}

function Line({ label, line, hint }) {
  const { fmtNumber, fmtPct } = useLang();
  return (
    <div><b>{line?.ft_pct != null ? fmtPct(line.ft_pct, 1) : "—"}</b>
      <span>{label}{line ? ` · ${fmtNumber(line.ftm)}/${fmtNumber(line.fta)}` : ""}{hint ? ` · ${hint}` : ""}</span></div>
  );
}

function ByPlayer({ season }) {
  const { t, fmtNumber, fmtPct } = useLang();
  const [q, setQ] = useState("");
  const pq = useDebounced(q, 2);
  const r = useHistory(() => (pq ? history.freeThrows({ season, player: pq }) : Promise.resolve(null)), [season, pq]);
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
                <Line label={t("lab.ft.overall")} line={d.overall} />
                <Line label={t("lab.ft.clutch")} line={d.clutch} />
                <Line label={t("lab.ft.normal")} line={d.non_clutch} />
                <Line label={t("lab.ft.league")} line={d.league_overall} />
              </div>
              <div className="hi-tablewrap">
                <table className="hi-table">
                  <thead><tr><th>{t("lab.ft.trip")}</th><th className="num">{t("lab.ft.att")}</th><th className="num">{t("lab.ft.made")}</th><th className="num">{t("lab.ft.pct")}</th><th className="num">{t("lab.ft.league_pct")}</th><th className="num">{t("lab.ft.vs")}</th></tr></thead>
                  <tbody>{d.by_trip.map((x) => (
                    <tr key={x.trip}><td><b><Trip trip={x.trip} /></b></td><td className="num">{fmtNumber(x.fta)}</td><td className="num">{fmtNumber(x.ftm)}</td>
                      <td className="num">{x.ft_pct != null ? fmtPct(x.ft_pct, 1) : "—"}</td><td className="num">{x.league_ft_pct != null ? fmtPct(x.league_ft_pct, 1) : "—"}</td>
                      <td className="num"><Net value={pctDiff(x.ft_pct, x.league_ft_pct)} /></td></tr>
                  ))}</tbody>
                </table>
              </div>
              <p className="hi-note">{t("lab.ft.note")}</p>
            </section>
          )}
        </HistoryState>
      )}
    </>
  );
}

function Leaders({ season }) {
  const { t, fmtNumber, fmtPct } = useLang();
  const [clutch, setClutch] = useState(false), [sort, setSort] = useState("ft_pct"), [minFta, setMinFta] = useState(100);
  const lg = useHistory(() => history.freeThrowsLeague({ season }), [season]);
  const r = useHistory(() => history.freeThrowLeaders({ season, clutch: clutch || undefined, sort, min_fta: minFta || 1, limit: 15 }), [season, clutch, sort, minFta]);
  const rows = r.data?.players || [];
  return (
    <>
      <HistoryState loading={lg.loading} error={lg.error} noData={lg.noData}>
        {lg.data && (
          <div className="hi-stats">
            <Line label={t("lab.ft.league_all")} line={lg.data.overall} />
            <Line label={t("lab.ft.league_clutch")} line={lg.data.clutch} />
            <Line label={t("lab.ft.league_normal")} line={lg.data.non_clutch} />
          </div>
        )}
      </HistoryState>
      <div className="hi-filters">
        <Segmented value={sort} onChange={setSort} label={t("hi.f.sort")} options={[{ value: "ft_pct", label: t("lab.ft.pct") }, { value: "fta", label: t("lab.ft.att") }]} />
        <MinutesInput value={minFta} onChange={setMinFta} label={t("lab.ft.min_fta")} />
        <label className="hi-check"><input type="checkbox" checked={clutch} onChange={(e) => { setClutch(e.target.checked); setMinFta(e.target.checked ? 20 : 100); }} /><span>{t("lab.ft.clutch_only")}</span></label>
      </div>
      <HistoryState loading={r.loading} error={r.error} noData={r.noData}>
        {r.data && (
          <section className="hi-card">
            <div className="ex-h"><span>{t(clutch ? "lab.ft.title_clutch" : "lab.ft.title", { season: r.data.season })}</span></div>
            {rows.length ? (
              <div className="hi-tablewrap">
                <table className="hi-table">
                  <thead><tr><th>#</th><th>{t("hi.col.player")}</th><th className="num">{t("lab.ft.att")}</th><th className="num">{t("lab.ft.made")}</th><th className="num">{t("lab.ft.pct")}</th></tr></thead>
                  <tbody>{rows.map((p, i) => (
                    <tr key={p.person_id ?? p.player}><td>{i + 1}</td><td><b>{p.player}</b></td><td className="num">{fmtNumber(p.fta)}</td><td className="num">{fmtNumber(p.ftm)}</td><td className="num">{fmtPct(p.ft_pct, 1)}</td></tr>
                  ))}</tbody>
                </table>
              </div>
            ) : <p className="ex-muted">{t("lab.empty")}</p>}
          </section>
        )}
      </HistoryState>
    </>
  );
}

export default function FreeThrowsPage() {
  const { t } = useLang();
  const seasons = useSeasons("f4");
  const [mode, setMode] = useState("player"), [season, setSeason] = useState("");
  return (
    <>
      <div className="hi-filters">
        <Segmented value={mode} onChange={setMode} label={t("lab.sm.mode")} options={[{ value: "player", label: t("lab.sm.by_player") }, { value: "leaders", label: t("lab.ft.leaders") }]} />
        <SeasonSelect value={season} onChange={setSeason} seasons={seasons} />
      </div>
      <p className="hi-note">{t("lab.ft.def")}</p>
      {mode === "player" ? <ByPlayer season={season} /> : <Leaders season={season} />}
    </>
  );
}
