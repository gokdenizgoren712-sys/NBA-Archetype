import { useState, useEffect } from "react";
import { useAuth } from "../contexts/AuthContext";
import { apiUrl } from "../lib/apiOrigin";
import LeaderboardCard from "./ui/LeaderboardCard";
import { useLang } from "../contexts/LanguageContext";

// ── Canlı leaderboard (mockup 3a) ──────────────────────────────────────────
// Kovalanacak en iyi skor büyük, altında tablonun referansı, sonra satırlar.
// Görünüm game/ui/LeaderboardCard.jsx'te; burası yalnız veriyi çekip eşliyor.
//
// Referans dürüst: bu sayı bir persantil DEĞİL, 100 üzerinden Lineup Fit
// puanı (draftScore.finalScore). Havuz büyüklüğü API'nin `total` alanından geliyor.


export default function LeaderboardPanel({ mode = "classic", limit = 25 }) {
  const { user } = useAuth();
  const { t, fmtNumber } = useLang();
  const mk = mode === "salarycap" ? "salarycap" : "classic";
  const [data, setData] = useState(null);   // null = yükleniyor
  const [err, setErr] = useState(null);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let alive = true;
    setData(null); setErr(null);
    fetch(apiUrl(`/api/leaderboard?limit=${limit}&mode=${mode}`))
      .then((r) => { if (!r.ok) throw new Error("bad"); return r.json(); })
      .then((d) => { if (alive) setData({ entries: d.entries || [], total: d.total }); })
      .catch(() => { if (alive) { setData({ entries: [], total: null }); setErr("__err"); } });
    return () => { alive = false; };
  }, [mode, limit, tick]);

  const entries = data?.entries;
  const top = entries?.[0];
  const reference = data
    ? `${t("gm.lp.ref")}${data.total ? t("gm.lp.ref_best", { total: fmtNumber(data.total), mode: t(`gm.sg.mode.${mk}`).toUpperCase() }) : ""}`
    : null;

  return (
    <LeaderboardCard
      tag={t(`gm.lp.mode.${mk}`)}
      topScore={top?.pct}
      topName={top?.username}
      topSub={top ? `${t("gm.lp.top_sub", { grade: top.grade })}${top.wins != null ? t("gm.lp.top_wins", { n: top.wins }) : ""}` : null}
      reference={reference}
      loading={data === null}
      error={err === "__err" ? t("gm.lp.err") : err} onRetry={() => setTick((t) => t + 1)}
      empty={t("gm.lp.empty")}
      rows={entries?.map((e, i) => ({
        key: `${e.username}-${i}`, rank: i + 1, name: e.username,
        sub: e.wins != null ? t("gm.lp.w", { n: e.wins }) : "", score: e.pct, top: i < 3,
        me: Boolean(user?.username && e.username === user.username),
      }))}
      foot={t("gm.lp.foot")}
    />
  );
}
