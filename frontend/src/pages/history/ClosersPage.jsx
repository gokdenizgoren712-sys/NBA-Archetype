import { useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { history, wpPts } from "../../lib/history";
import { useHistory, useSeasons } from "./useHistory";
import { HistoryState } from "./HistoryHub";
import { Net, SeasonSelect, Segmented } from "./parts";

export default function ClosersPage() {
  const { t, fmtNumber } = useLang();
  const seasons = useSeasons("f2");
  const [season, setSeason] = useState(""), [arch, setArch] = useState(""), [sort, setSort] = useState("wpa");
  const [minPts, setMinPts] = useState(10);
  const pl = useHistory(() => history.closers({ season, archetype: arch, sort, min_clutch_pts: minPts, limit: 25 }), [season, arch, sort, minPts]);
  const ar = useHistory(() => history.closersArchetypes({ season, min_clutch_pts: minPts }), [season, minPts]);
  const players = pl.data?.players || [];
  const groups = ar.data?.archetypes || [];
  return (
    <>
      <div className="hi-filters">
        <SeasonSelect value={season} onChange={(v) => { setSeason(v); setArch(""); }} seasons={seasons} />
        <label><span>{t("hi.cl.min_pts")}</span><input inputMode="numeric" value={minPts} onChange={(e) => setMinPts(Number(e.target.value.replace(/\D/g, "").slice(0, 3)) || 0)} /></label>
        <label><span>{t("hi.f.sort")}</span>
          <Segmented value={sort} onChange={setSort} label={t("hi.f.sort")} options={[{ value: "wpa", label: t("hi.cl.sort_wpa") }, { value: "pts", label: t("hi.cl.sort_pts") }]} />
        </label>
      </div>
      <p className="hi-note">{t("hi.cl.def")}</p>
      <div className="hi-grid2 sc">
        <HistoryState loading={pl.loading} error={pl.error} noData={pl.noData}>
          {pl.data && (
            <section className="hi-card">
              <div className="ex-h"><span>{t("hi.cl.title", { season: pl.data.season })}</span>{arch && <button type="button" className="hi-chip" onClick={() => setArch("")}>{arch} ✕</button>}</div>
              {players.length ? (
                <div className="hi-tablewrap">
                  <table className="hi-table">
                    <thead><tr><th>#</th><th>{t("hi.col.player")}</th><th>{t("hi.col.archetype")}</th><th className="num">{t("hi.cl.pts")}</th><th className="num">{t("hi.cl.wpa")}</th><th className="num">{t("hi.cl.games")}</th></tr></thead>
                    <tbody>
                      {players.map((p, i) => (
                        <tr key={p.person_id}>
                          <td>{i + 1}</td><td><b>{p.player}</b></td>
                          <td>{p.archetype ? <button type="button" className="hi-link" onClick={() => setArch(p.archetype)}>{p.archetype}</button> : "—"}</td>
                          <td className="num">{fmtNumber(p.clutch_pts)}</td>
                          <td className="num"><Net value={wpPts(p.clutch_wpa)} /></td>
                          <td className="num">{fmtNumber(p.clutch_games)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : <p className="ex-muted">{t("hi.empty_list")}</p>}
              {pl.data.archetypes_available === false && <p className="hi-note">{t("hi.cl.no_arch")}</p>}
            </section>
          )}
        </HistoryState>
        <HistoryState loading={ar.loading} error={ar.error} noData={ar.noData}>
          {ar.data && (
            <section className="hi-card">
              <div className="ex-h"><span>{t("hi.cl.by_arch")}</span></div>
              {groups.length ? (
                <div className="hi-tablewrap">
                  <table className="hi-table">
                    <thead><tr><th>{t("hi.col.archetype")}</th><th className="num">{t("hi.cl.players")}</th><th className="num">{t("hi.cl.per_player")}</th></tr></thead>
                    <tbody>
                      {groups.map((g) => (
                        <tr key={g.archetype}>
                          <td><button type="button" className={`hi-link${arch === g.archetype ? " on" : ""}`} onClick={() => setArch(g.archetype)}>{g.archetype}</button></td>
                          <td className="num">{fmtNumber(g.players)}</td>
                          <td className="num"><Net value={wpPts(g.wpa_per_player)} /></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : <p className="ex-muted">{t("hi.cl.no_arch")}</p>}
            </section>
          )}
        </HistoryState>
      </div>
    </>
  );
}
