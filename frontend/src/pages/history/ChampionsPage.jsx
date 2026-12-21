import { useLang } from "../../contexts/LanguageContext";
import { history } from "../../lib/history";
import { useHistory } from "./useHistory";
import { HistoryState } from "./HistoryHub";

export default function ChampionsPage() {
  const { t, fmtNumber, fmtPct } = useLang();
  const r = useHistory(() => history.eloChampions(), []);
  const rows = (r.data?.rows || []).slice().reverse();
  const top = rows.filter((x) => x.rank === 1).length;
  return (
    <HistoryState loading={r.loading} error={r.error} noData={r.noData}>
      {r.data && (
        <>
          {rows.length > 0 && (
            <div className="hi-stats">
              <div><b>{fmtNumber(rows.length)}</b><span>{t("hi.ch.seasons")}</span></div>
              <div><b>{fmtNumber(top)}</b><span>{t("hi.ch.top")}</span></div>
              <div><b>{fmtPct(top / rows.length)}</b><span>{t("hi.ch.share")}</span></div>
            </div>
          )}
          <section className="hi-card">
            <div className="ex-h"><span>{t("hi.ch.title")}</span><em>{t("hi.ch.hint")}</em></div>
            {rows.length ? (
              <div className="hi-tablewrap">
                <table className="hi-table">
                  <thead><tr><th>{t("hi.col.season")}</th><th>{t("hi.ch.champ")}</th><th className="num">{t("hi.ch.elo")}</th><th className="num">{t("hi.ch.rank")}</th></tr></thead>
                  <tbody>
                    {rows.map((x) => (
                      <tr key={x.season} className={x.rank === 1 ? "top" : ""}>
                        <td>{x.season}</td><td><b>{x.franchise}</b></td>
                        <td className="num">{fmtNumber(x.end_elo, { maximumFractionDigits: 0 })}</td>
                        <td className="num">{t("hi.ch.of", { rank: x.rank, n: x.of })}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <p className="ex-muted">{t("hi.empty_list")}</p>}
          </section>
        </>
      )}
    </HistoryState>
  );
}
