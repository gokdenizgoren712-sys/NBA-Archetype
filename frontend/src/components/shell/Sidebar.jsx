import { NavLink, useLocation, useNavigate } from "react-router-dom";
import { Logo } from "../BrandIcons";
import { RankItMark } from "../../rankit/redesign/BrandMark";
import { useAuth } from "../../contexts/AuthContext";
import PaIcon from "./PaIcon";
import { NAV, SECTION_ACCENT, SECTION_HOME, isActive } from "./nav";
import { useNavSection, useSidebarCollapsed } from "./useShell";
import { useLang } from "../../contexts/LanguageContext";

// ── Masaüstü kenar çubuğu (handoff v2 PaSidebar) ──────────────────────────
// 220px etiketli / 72px ikon. Eski 64px rayın yerine: logo, spor anahtarı ve
// gruplu nav tek yerde. Anahtar artık spor değil bölüm: Analysis / Games. Aktif öğe spor aksanının hafif zemini + aksan ikonu;
// lig öğeleri kendi renginde küçük bir nokta taşır.

export function SectionSwitch({ section, compact = false }) {
  const navigate = useNavigate();
  const { t } = useLang();
  const opts = [["analysis", "nba", t("shell.section_analysis")], ["games", "game", t("shell.section_games")]];
  return (
    <div className={`pa-sport${compact ? " compact" : ""}`} role="tablist" aria-label={t("shell.section")}>
      {opts.map(([key, icon, label]) => {
        const on = section === key;
        return (
          <button key={key} role="tab" aria-selected={on} title={label}
            className={`pa-sport-btn${on ? " on" : ""}`}
            onClick={() => !on && navigate(SECTION_HOME[key])}>
            <PaIcon name={icon} size={compact ? 18 : 15} color={on ? SECTION_ACCENT[key] : "var(--text-muted)"} />
            {!compact && label}
          </button>
        );
      })}
    </div>
  );
}

export default function Sidebar() {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const { isAdmin } = useAuth();
  const { t, tl } = useLang();
  const section = useNavSection();
  const [collapsed, toggle] = useSidebarCollapsed();
  const accent = SECTION_ACCENT[section];
  const groups = NAV[section];

  // Bileşen değil düz fonksiyon: her render'da yeni bir bileşen tipi yaratıp
  // NavLink'leri yeniden bağlamasın.
  const item = ({ to, icon, label: rawLabel, dot, also, exclude, custom, onClick, kids }) => {
    const label = tl(rawLabel);
    const on = !onClick && isActive({ to, also, exclude }, pathname);
    // Alt sayfalar (Fantasy): öğe etkinken ve çubuk açıkken altında listelenir.
    if (kids && on && !collapsed) {
      return (
        <div key={to} className="pa-nav-kids-wrap">
          {item({ to, icon, label: rawLabel, dot, also, exclude, custom })}
          <div className="pa-nav-kids">
            {kids.map((k) => {
              const kOn = isActive(k, pathname);
              return (
                <NavLink key={k.to} to={k.to} end={!!k.exact} className={`pa-nav-kid${kOn ? " on" : ""}`}
                  aria-current={kOn ? "page" : undefined}>
                  <span>{tl(k.label)}</span>{kOn && <i />}
                </NavLink>
              );
            })}
          </div>
        </div>
      );
    }
    const body = (
      <>
        <span className="pa-nav-ic">
          {custom || <PaIcon name={icon} size={collapsed ? 20 : 18} color={on ? accent : "var(--text-muted)"} />}
        </span>
        {!collapsed && <span className="pa-nav-lbl">{label}</span>}
        {dot && <span className="pa-nav-dot" style={{ background: dot }} />}
      </>
    );
    return onClick
      ? <button key={label} type="button" onClick={onClick} className="pa-nav-item" title={collapsed ? label : undefined}>{body}</button>
      : <NavLink key={to} to={to} className={`pa-nav-item${on ? " on" : ""}`} title={collapsed ? label : undefined}
          aria-current={on ? "page" : undefined}>{body}</NavLink>;
  };

  return (
    <div className={`pa-side-slot${collapsed ? " collapsed" : ""}`}>
    <aside className={`pa-side${collapsed ? " collapsed" : ""}`} style={{ "--acc": accent }}>
      <button className="pa-side-logo" onClick={() => navigate("/")} aria-label={t("shell.home_aria")}>
        <Logo size={collapsed ? 30 : 28} />
        {!collapsed && (
          <span className="pa-wordmark"><b className="w">PRIMARY</b> <b className="g">ARCH</b></span>
        )}
      </button>

      <SectionSwitch section={section} compact={collapsed} />

      <nav className="pa-nav" aria-label={t("shell.main_nav")}>
        {groups.map((g, gi) => (
          <div key={g.title} className="pa-nav-group">
            {collapsed
              ? gi > 0 && <span className="pa-nav-rule" />
              : <span className="pa-nav-title">{tl(g.title)}</span>}
            {g.items.map(it => item(it))}
          </div>
        ))}
      </nav>

      <div className="pa-side-foot">
        {item({ to: "/rankit", label: "RankIt", custom: <RankItMark size={collapsed ? 20 : 18} /> })}
        {isAdmin && item({ to: "/admin/data", icon: "admin", label: "Admin",
                           also: pathname.startsWith("/admin") ? [pathname.replace(/\/+$/, "")] : [] })}
        {/* Veri yenileme Admin › Data'da (handoff) — kabukta artık yok. */}
        {item({ icon: collapsed ? "expand" : "collapse", label: collapsed ? t("shell.expand") : t("shell.collapse"), onClick: toggle })}
      </div>
    </aside>
    </div>
  );
}
