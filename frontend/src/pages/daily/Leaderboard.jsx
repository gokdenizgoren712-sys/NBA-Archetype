import { useEffect, useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { arcadeReq } from "../../lib/arcade";
import "./arcade.css";

export default function Leaderboard({ game, day, mode, unit = "" }) {
  const { t } = useLang();
  const [rows, setRows] = useState(null);
  useEffect(() => {
    let off = false;
    arcadeReq("GET", "/leaderboard", { params: { game, mode, day: mode === "daily" ? day : undefined, limit: 10 } })
      .then((r) => !off && setRows(r.entries)).catch(() => !off && setRows([]));
    return () => { off = true; };
  }, [game, day, mode]);
  if (!rows?.length) return <p className="ax-note">{rows ? t("gm.lb.none") : t("gm.lb.loading")}</p>;
  return (
    <table className="ax-board">
      <caption className="ax-eyebrow" style={{ textAlign: "left", marginTop: 18 }}>{mode === "daily" ? t("gm.lb.today") : mode === "practice" ? t("gm.lb.alltime") : t("gm.lb.streaks")}</caption>
      <thead><tr><th>#</th><th>{t("gm.lb.player")}</th><th>{t("gm.lb.score")}</th></tr></thead>
      <tbody>{rows.map((r) => <tr key={r.rank}><td>{r.rank}</td><td>{r.username}</td><td>{r.score}{unit}</td></tr>)}</tbody>
    </table>
  );
}

