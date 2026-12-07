import { useEffect, useState } from "react";
import { arcadeReq } from "../../lib/arcade";
import "./arcade.css";

export default function Leaderboard({ game, day, mode, unit = "" }) {
  const [rows, setRows] = useState(null);
  useEffect(() => {
    let off = false;
    arcadeReq("GET", "/leaderboard", { params: { game, mode, day: mode === "daily" ? day : undefined, limit: 10 } })
      .then((r) => !off && setRows(r.entries)).catch(() => !off && setRows([]));
    return () => { off = true; };
  }, [game, day, mode]);
  if (!rows?.length) return <p className="ax-note">{rows ? "No scores yet — sign in to get on the board." : "Loading board…"}</p>;
  return (
    <table className="ax-board">
      <caption className="ax-eyebrow" style={{ textAlign: "left", marginTop: 18 }}>{mode === "daily" ? "Today" : mode === "practice" ? "All-time best" : "All-time best streaks"}</caption>
      <thead><tr><th>#</th><th>Player</th><th>Score</th></tr></thead>
      <tbody>{rows.map((r) => <tr key={r.rank}><td>{r.rank}</td><td>{r.username}</td><td>{r.score}{unit}</td></tr>)}</tbody>
    </table>
  );
}

