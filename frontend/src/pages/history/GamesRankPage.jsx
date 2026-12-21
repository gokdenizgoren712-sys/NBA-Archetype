import { useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { history } from "../../lib/history";
import { useHistory, useSeasons } from "./useHistory";
import { HistoryState } from "./HistoryHub";
import { SeasonSelect, Tags } from "./parts";

// Craziest ve Heartbreak aynı şekli paylaşır; yalnız metrik sütunu değişir. Sonuç AÇIKLANIR → spoiler uyarısı.
function GamesRank({ kind }) {
  const { t, fmtNumber, fmtDate } = useLang();
  const seasons = useSeasons("f2");
  const [season, setSeason] = useState("");
  const call = kind === "excitement" ? history.craziest : history.heartbreak;
  const r = useHistory(() => call({ season, limit: 20 }), [season, kind]);
  const games = r.data?.games || [];
  return (
    <>
      <div className="hi-filters"><SeasonSelect value={season} onChange={setSeason} seasons={seasons} /></div>
      <p className="hi-note hi-spoil">{t("hi.spoiler")}</p>
      <HistoryState loading={r.loading} error={r.error} noData={r.noData}>
        {r.data && (
          <section className="hi-card">
            <div className="ex-h"><span>{t(`hi.${kind}.title`, { season: r.data.season })}</span><em>{t(`hi.${kind}.unit`)}</em></div>
            {games.length ? (
              <ol className="hi-rank">
                {games.map((g, i) => (
                  <li key={g.game_id}>
                    <span className="rk">{i + 1}</span>
                    <span className="sc"><b>{fmtNumber(g[kind], { maximumFractionDigits: kind === "excitement" ? 2 : 1 })}</b></span>
                    <span className="mt"><b>{g.home}</b> {g.home_pts} – {g.away_pts} <b>{g.away}</b>{g.date && <em>{fmtDate(g.date)}</em>}</span>
                    <Tags tags={g.tags} />
                  </li>
                ))}
              </ol>
            ) : <p className="ex-muted">{t("hi.empty_list")}</p>}
          </section>
        )}
      </HistoryState>
    </>
  );
}

export const CraziestPage = () => <GamesRank kind="excitement" />;
export const HeartbreakPage = () => <GamesRank kind="heartbreak" />;
