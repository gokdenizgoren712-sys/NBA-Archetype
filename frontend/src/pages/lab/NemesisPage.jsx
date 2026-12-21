import { useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { history } from "../../lib/history";
import { useDebounced, useHistory } from "../history/useHistory";
import { HistoryState } from "../history/HistoryHub";
import { Net, Segmented } from "../history/parts";
import { MinutesInput, PlayerSearch, SearchHint, TeamInput } from "./labParts";

function Opp({ title, hint, rows }) {
  const { t, fmtNumber } = useLang();
  return (
    <section className="hi-card">
      <div className="ex-h"><span>{title}</span><em>{hint}</em></div>
      {rows?.length ? (
        <div className="hi-tablewrap">
          <table className="hi-table">
            <thead><tr><th>{t("lab.nm.opp")}</th><th className="num">{t("lab.col.games")}</th><th className="num">{t("lab.nm.avg")}</th><th className="num">{t("lab.nm.diff")}</th></tr></thead>
            <tbody>{rows.map((o) => (
              <tr key={o.opponent}><td><b>{o.opponent}</b></td><td className="num">{fmtNumber(o.games)}</td><td className="num">{fmtNumber(o.avg_pts, { maximumFractionDigits: 1 })}</td><td className="num"><Net value={o.diff} /></td></tr>
            ))}</tbody>
          </table>
        </div>
      ) : <p className="ex-muted">{t("lab.empty")}</p>}
    </section>
  );
}

function ByPlayer() {
  const { t, fmtNumber } = useLang();
  const [q, setQ] = useState(""), [minG, setMinG] = useState(5);
  const pq = useDebounced(q, 2);
  const r = useHistory(() => (pq ? history.nemesis({ player: pq, min_games: minG || 1, limit: 5 }) : Promise.resolve(null)), [pq, minG]);
  const d = r.data;
  return (
    <>
      <div className="hi-filters"><PlayerSearch value={q} onChange={setQ} /><MinutesInput value={minG} onChange={setMinG} label={t("lab.nm.min_games")} /></div>
      {!pq && <SearchHint idle />}
      {pq && (
        <HistoryState loading={r.loading} error={r.error?.notFound ? null : r.error} noData={r.noData}>
          {r.error?.notFound && <SearchHint error={r.error} />}
          {d && (
            <>
              <div className="hi-stats"><div><b>{d.player}</b><span>{t("lab.nm.career", { n: fmtNumber(d.career_avg_pts, { maximumFractionDigits: 1 }) })}</span></div></div>
              <div className="hi-grid2 even">
                <Opp title={t("lab.nm.nemesis")} hint={t("lab.nm.nemesis_hint")} rows={d.nemesis} />
                <Opp title={t("lab.nm.victims")} hint={t("lab.nm.victims_hint")} rows={d.favorite_victims} />
              </div>
            </>
          )}
        </HistoryState>
      )}
    </>
  );
}

function ByTeam() {
  const { t, fmtNumber } = useLang();
  const [team, setTeam] = useState(""), [minG, setMinG] = useState(5);
  const tm = useDebounced(team, 2);
  const r = useHistory(() => (tm ? history.nemesisTeam(tm, { min_games: minG || 1, limit: 10 }) : Promise.resolve(null)), [tm, minG]);
  const rows = r.data?.players || [];
  return (
    <>
      <div className="hi-filters"><TeamInput value={team} onChange={setTeam} /><MinutesInput value={minG} onChange={setMinG} label={t("lab.nm.min_games")} /></div>
      {!tm && <p className="ex-muted">{t("lab.nm.team_idle")}</p>}
      {tm && (
        <HistoryState loading={r.loading} error={r.error} noData={r.noData}>
          {r.data && (
            <section className="hi-card">
              <div className="ex-h"><span>{t("lab.nm.team_title", { team: r.data.team })}</span><em>{t("lab.nm.team_hint")}</em></div>
              {rows.length ? (
                <div className="hi-tablewrap">
                  <table className="hi-table">
                    <thead><tr><th>#</th><th>{t("hi.col.player")}</th><th className="num">{t("lab.col.games")}</th><th className="num">{t("lab.nm.avg")}</th><th className="num">{t("lab.nm.diff")}</th></tr></thead>
                    <tbody>{rows.map((p, i) => (
                      <tr key={p.PLAYER_ID}><td>{i + 1}</td><td><b>{p.player}</b></td><td className="num">{fmtNumber(p.games)}</td><td className="num">{fmtNumber(p.avg_pts, { maximumFractionDigits: 1 })}</td><td className="num"><Net value={p.diff} /></td></tr>
                    ))}</tbody>
                  </table>
                </div>
              ) : <p className="ex-muted">{t("lab.empty")}</p>}
            </section>
          )}
        </HistoryState>
      )}
    </>
  );
}

export default function NemesisPage() {
  const { t } = useLang();
  const [mode, setMode] = useState("player");
  return (
    <>
      <div className="hi-filters">
        <Segmented value={mode} onChange={setMode} label={t("lab.nm.mode")} options={[{ value: "player", label: t("lab.nm.by_player") }, { value: "team", label: t("lab.nm.by_team") }]} />
      </div>
      <p className="hi-note">{t("lab.nm.def")}</p>
      {mode === "player" ? <ByPlayer /> : <ByTeam />}
    </>
  );
}
