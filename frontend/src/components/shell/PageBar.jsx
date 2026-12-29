import { Link, useLocation, useNavigate } from "react-router-dom";
import { Logo } from "../BrandIcons";
import PaIcon from "./PaIcon";
import Avatar from "./Avatar";
import { crumbsFor, SECTION_ACCENT } from "./nav";
import { useNavSection } from "./useShell";
import LangSwitch from "./LangSwitch";
import { useLang } from "../../contexts/LanguageContext";

// ── Sayfa başlığı ──────────────────────────────────────────────────────────
// Eski 48px üst barın yerine. Masaüstünde breadcrumb + hesap (handoff 3a/3b:
// sayfanın ilk satırı), mobilde menü düğmesi + sayfa adı + hesap (19b).
// Kök ana ekranda (Analysis / Games / RankIt) kenar çubuğu yok; orada logo + hesap (4a).
export default function PageBar({ onMenu }) {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const { t, tl } = useLang();
  const section = useNavSection();
  const accent = SECTION_ACCENT[section];
  const crumbs = crumbsFor(pathname);
  const title = crumbs.length ? tl(crumbs[crumbs.length - 1].label) : "Primary Arch";

  if (pathname === "/") {
    return (
      <header className="pa-bar home">
        <button className="pa-side-logo" onClick={() => navigate("/")} aria-label={t("shell.home_aria")}>
          <Logo size={28} />
          <span className="pa-wordmark"><b className="w">PRIMARY</b> <b className="g">ARCH</b></span>
        </button>
        <span className="pa-bar-end"><LangSwitch bar /><Avatar accent={accent} /></span>
      </header>
    );
  }

  return (
    <header className="pa-bar">
      <button className="pa-bar-menu" onClick={onMenu} aria-label={t("shell.open_menu")}>
        <PaIcon name="menu" size={22} color="var(--text-secondary)" />
      </button>
      <span className="pa-bar-title">{title}</span>

      <nav className="pa-crumbs" aria-label={t("shell.breadcrumb")}>
        {crumbs.map((c, i) => (
          <span key={i} className="pa-crumb">
            {i > 0 && <span className="sep">/</span>}
            {c.to && i < crumbs.length - 1
              ? <Link to={c.to}>{tl(c.label)}</Link>
              : <span className={i === crumbs.length - 1 ? "cur" : undefined}>{tl(c.label)}</span>}
          </span>
        ))}
      </nav>

      <span className="pa-bar-end"><LangSwitch bar /><Avatar accent={accent} /></span>
    </header>
  );
}
