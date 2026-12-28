import { useEffect, useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { history, splitLine } from "../../lib/history";
import { useHistory } from "./useHistory";
import { HistoryState } from "./HistoryHub";

export default function OneOfOnePage() {
  const { t, fmtNumber, fmtDate } = useLang();
  const [player, setPlayer] = useState(""), [q, setQ] = useState("");
  const [minPts, setMinPts] = useState(""), [limit, setLimit] = useState(50);
  useEffect(() => { const id = setTimeout(() => setQ(player.trim().length >= 2 ? player.trim() : ""), 300); return () => clearTimeout(id); }, [player]);
  const r = useHistory(() => history.oneOfOne({ limit, min_pts: minPts === "" ? undefined : minPts, player: q }), [limit, minPts, q]);
  const d = r.data;
  return (
    <>
      <div className="hi-filters">
        <label><span>{t("hi.oo.player")}</span><input value={player} onChange={(e) => setPlayer(e.target.value)} placeholder={t("hi.oo.player_ph")} maxLength={60} /></label>
        <label><span>{t("hi.oo.min_pts")}</span><input inputMode="numeric" value={minPts} onChange={(e) => setMinPts(e.target.value.replace(/\D/g, "").slice(0, 3))} placeholder="40" /></label>
      </div>
      <HistoryState loading={r.loading} error={r.error} noData={r.noData}>
        {d && (
          <section className="hi-card">
            <div className="ex-h"><span>{t("hi.oo.title")}</span><em>{t("hi.oo.total", { n: fmtNumber(d.total) })}</em></div>
            {d.lines?.length ? (
              <ul className="hi-lines">
                {d.lines.map((l) => (
                  <li key={`${l.game_id}-${l.player_id}`}>
                    <span className="ln" aria-label={t("hi.oo.line_aria", { pts: l.pts, reb: l.reb, ast: l.ast })}>
                      {splitLine(l.line).map((v, i) => <span key={i}><b>{v}</b><i>{["PTS", "REB", "AST"][i]}</i></span>)}
                    </span>
                    <span className="who"><b>{l.player}</b><em>{l.team} · {fmtDate(l.date)}</em></span>
                  </li>
                ))}
              </ul>
            ) : <p className="ex-muted">{t("hi.oo.none")}</p>}
            {d.total > d.lines.length && limit < 500 && (
              <button type="button" className="pa-btn outline hi-more" onClick={() => setLimit((n) => Math.min(500, n + 50))}>{t("hi.oo.more")}</button>
            )}
          </section>
        )}
      </HistoryState>
    </>
  );
}
