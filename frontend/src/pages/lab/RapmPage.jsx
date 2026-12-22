import { useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { ARCHETYPE_COLOR } from "../../constants/archetypeColors";
import { gamesNoteArgs, history } from "../../lib/history";
import { useDebounced, useHistory, useSeasons } from "../history/useHistory";
import { HistoryState } from "../history/HistoryHub";
import { Net, SeasonSelect, Segmented } from "../history/parts";
import { MinutesInput, PlayerSearch, SearchHint, TeamInput } from "./labParts";

const ARCHS = Object.keys(ARCHETYPE_COLOR);
const SORTS = ["rapm", "o", "d"];

// Eksik kapsamlı sezonlarda (kullanılan maç < %90) not; alanlar yoksa gösterilmez.
function GamesNote({ fit }) {
  const { t, fmtNumber } = useLang();
  const a = gamesNoteArgs(fit);
  return a ? <p className="hi-note">{t("lab.rapm.games", { used: fmtNumber(a.used), total: fmtNumber(a.total) })}</p> : null;
}

// Model uyumu (CV R²): düşükse sezon gürültülü; yüzde olarak, kesinlik iddiası olmadan gösterilir.
function Fit({ fit }) {
  const { t, fmtPct } = useLang();
  if (!fit || typeof fit.r2 !== "number") return <p className="hi-note">{t("lab.rapm.fit_none")}</p>;
  return <><p className="hi-note">{t("lab.rapm.fit", { r2: fmtPct(fit.r2, 2) })}</p><GamesNote fit={fit} /></>;
}

function Leaders({ season }) {
  const { t, fmtNumber } = useLang();
  const [team, setTeam] = useState(""), [arch, setArch] = useState(""), [minPoss, setMinPoss] = useState(1500), [sort, setSort] = useState("rapm");
  const tm = useDebounced(team, 2);
  const r = useHistory(() => history.rapm({ season, team: tm, archetype: arch, min_poss: minPoss, sort, limit: 25 }), [season, tm, arch, minPoss, sort]);
  const rows = r.data?.players || [];
  const cols = [{ key: "rapm", field: "RAPM", label: t("lab.rapm.rapm") }, { key: "o", field: "O", label: t("lab.rapm.o") }, { key: "d", field: "D", label: t("lab.rapm.d") }];
  const ordered = [cols.find((c) => c.key === sort), ...cols.filter((c) => c.key !== sort)];   // seçili ölçüt oyuncu adının yanında
  return (
    <>
      <div className="hi-filters">
        <TeamInput value={team} onChange={setTeam} />
        <label><span>{t("hi.col.archetype")}</span>
          <select value={arch} onChange={(e) => setArch(e.target.value)}>
            <option value="">{t("lab.f.any")}</option>
            {ARCHS.map((a) => <option key={a} value={a}>{a}</option>)}
          </select>
        </label>
        <MinutesInput value={minPoss} onChange={setMinPoss} label={t("lab.rapm.min_poss")} />
        <Segmented value={sort} onChange={setSort} label={t("hi.f.sort")} options={SORTS.map((s) => ({ value: s, label: t(`lab.rapm.sort_${s}`) }))} />
      </div>
      <HistoryState loading={r.loading} error={r.error} noData={r.noData}>
        {r.data && (
          <section className="hi-card">
            <div className="ex-h"><span>{t("lab.rapm.title", { season: r.data.season })}</span></div>
            <Fit fit={r.data.fit} />
            {rows.length ? (
              <div className="hi-tablewrap">
                <table className="hi-table">
                  <thead><tr><th>#</th><th>{t("hi.col.player")}</th>{ordered.map((c, i) => <th key={c.key} className={`num${i ? " hi-m-hide" : ""}`}>{c.label}</th>)}<th className="hi-m-hide">{t("hi.col.team")}</th><th className="hi-m-hide">{t("hi.col.archetype")}</th><th className="num hi-m-hide">{t("lab.rapm.poss")}</th></tr></thead>
                  <tbody>{rows.map((x, i) => (
                    <tr key={x.person_id}><td>{i + 1}</td><td><b>{x.name}</b></td>
                      {ordered.map((c, j) => <td key={c.key} className={`num${j ? " hi-m-hide" : ""}`}><Net value={x[c.field]} /></td>)}
                      <td className="hi-m-hide">{x.team}</td><td className="hi-m-hide">{x.archetype || "—"}</td>
                      <td className="num hi-m-hide">{fmtNumber(x.poss_off, { maximumFractionDigits: 0 })}</td></tr>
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

function ByPlayer({ season }) {
  const { t, fmtNumber } = useLang();
  const [q, setQ] = useState("");
  const pq = useDebounced(q, 2);
  const r = useHistory(() => (pq ? history.rapm({ season: season || undefined, player: pq, limit: 40 }) : Promise.resolve(null)), [season, pq]);
  const rows = r.data?.rows || [];
  return (
    <>
      <div className="hi-filters"><PlayerSearch value={q} onChange={setQ} /></div>
      {!pq && <SearchHint idle />}
      {pq && (
        <HistoryState loading={r.loading} error={r.error?.notFound ? null : r.error} noData={r.noData}>
          {r.error?.notFound && <SearchHint error={r.error} />}
          {r.data && (
            <section className="hi-card">
              <div className="hi-tablewrap">
                <table className="hi-table">
                  <thead><tr><th>{t("hi.f.season")}</th><th>{t("hi.col.player")}</th><th className="hi-m-hide">{t("hi.col.team")}</th><th className="num hi-m-hide">{t("lab.rapm.poss")}</th><th className="num hi-m-hide">{t("lab.rapm.o")}</th><th className="num hi-m-hide">{t("lab.rapm.d")}</th><th className="num">{t("lab.rapm.rapm")}</th><th className="num hi-m-hide">#</th></tr></thead>
                  <tbody>{rows.map((x) => (
                    <tr key={`${x.person_id}-${x.season}`}><td>{x.season}</td><td><b>{x.name}</b></td><td className="hi-m-hide">{x.team}</td>
                      <td className="num hi-m-hide">{fmtNumber(x.poss_off, { maximumFractionDigits: 0 })}</td>
                      <td className="num hi-m-hide"><Net value={x.O} /></td><td className="num hi-m-hide"><Net value={x.D} /></td><td className="num"><Net value={x.RAPM} /></td>
                      <td className="num hi-m-hide">{x.rank ?? "—"}</td></tr>
                  ))}</tbody>
                </table>
              </div>
            </section>
          )}
        </HistoryState>
      )}
    </>
  );
}

export default function RapmPage() {
  const { t } = useLang();
  const seasons = useSeasons("rapm");
  const [mode, setMode] = useState("leaders"), [season, setSeason] = useState("");
  return (
    <>
      <div className="hi-filters">
        <Segmented value={mode} onChange={setMode} label={t("lab.sm.mode")} options={[{ value: "leaders", label: t("lab.ft.leaders") }, { value: "player", label: t("lab.sm.by_player") }]} />
        <SeasonSelect value={season} onChange={setSeason} seasons={seasons} />
      </div>
      <p className="hi-note">{t("lab.rapm.def")}</p>
      {mode === "player" ? <ByPlayer season={season} /> : <Leaders season={season} />}
    </>
  );
}
