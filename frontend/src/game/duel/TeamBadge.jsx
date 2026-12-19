// Uydurma takım rozeti (SVG): shape + monogram + 2 renk + şerit. Gerçek logo yok (teams.py kimliği).
import { useLang } from "../../contexts/LanguageContext";

export default function TeamBadge({ team, size = 40 }) {
  const { t } = useLang();
  if (!team || !team.colors) return null;   // online rakipte uydurma takım kimliği yok (yalnız ad)
  const [c1, c2] = team.colors || ["#555", "#ddd"];
  const { shape, monogram, stripe } = team.badge || {};
  const path = shape === "circle" ? null
    : shape === "hex" ? "M20 2 L36 11 L36 29 L20 38 L4 29 L4 11 Z"
    : shape === "diamond" ? "M20 2 L38 20 L20 38 L2 20 Z"
    : "M4 4 H36 V22 C36 30 28 36 20 38 C12 36 4 30 4 22 Z"; // shield
  const id = `tb-${(team.short || "x")}-${c1.slice(1)}`;
  return (
    <svg className="duel-badge" width={size} height={size} viewBox="0 0 40 40" role="img" aria-label={t("duel_aria_badge", { name: team.name })}>
      <defs><clipPath id={id}>{path ? <path d={path} /> : <circle cx="20" cy="20" r="18" />}</clipPath></defs>
      {path ? <path d={path} fill={c1} /> : <circle cx="20" cy="20" r="18" fill={c1} />}
      <g clipPath={`url(#${id})`}>
        {stripe === "band" && <rect x="0" y="16" width="40" height="8" fill={c2} opacity=".9" />}
        {stripe === "diagonal" && <path d="M0 30 L30 0 L40 0 L40 6 L6 40 L0 40 Z" fill={c2} opacity=".9" />}
        {stripe === "chevron" && <path d="M0 12 L20 24 L40 12 L40 20 L20 32 L0 20 Z" fill={c2} opacity=".9" />}
      </g>
      {path ? <path d={path} fill="none" stroke={c2} strokeWidth="2" /> : <circle cx="20" cy="20" r="18" fill="none" stroke={c2} strokeWidth="2" />}
      <text x="20" y="25" textAnchor="middle" fontSize="13" fontWeight="800" fill="#fff" stroke="#000" strokeWidth=".6" paintOrder="stroke" fontFamily="inherit">{monogram}</text>
    </svg>
  );
}
