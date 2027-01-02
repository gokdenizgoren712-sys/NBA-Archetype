import { useEffect, useState } from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";
import { Logo } from "../BrandIcons";
import { RankItMark } from "../../rankit/redesign/BrandMark";
import { useAuth } from "../../contexts/AuthContext";
import PaIcon from "./PaIcon";
import { SectionSwitch } from "./Sidebar";
import { NAV, SECTION_ACCENT, isActive } from "./nav";
import { useNavSection } from "./useShell";
import { useLang } from "../../contexts/LanguageContext";
import LangSwitch from "./LangSwitch";

// ── Mobil menü (handoff 19a) ──────────────────────────────────────────────
// 320px panel: logo + kapat, bölüm anahtarı (Analysis / Games), masaüstüyle aynı gruplu nav
// (46px satırlar), altta hesap kartı.
export default function MobileDrawer({ open, onClose }) {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const { t, tp, tl } = useLang();
  const { user, isLoggedIn, isAdmin, token: authToken } = useAuth();
  const [savedCount, setSavedCount] = useState(null);
  useEffect(() => {
    if (!isLoggedIn || !open) return;
    fetch("/api/auth/me", { headers: { Authorization: `Bearer ${authToken}` } })
      .then((r) => (r.ok ? r.json() : null)).then((d) => setSavedCount(d?.saved_roster_count ?? null)).catch(() => {});
  }, [isLoggedIn, open, authToken]);
  const section = useNavSection();
  const accent = SECTION_ACCENT[section];

  useEffect(() => {
    if (!open) return;
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    // Panel açıkken arka plan kaymasın (scroll chaining)
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = prev;
    };
  }, [open, onClose]);

  // Rota değişince kendiliğinden kapansın
  useEffect(() => { onClose(); }, [pathname]);   // eslint-disable-line react-hooks/exhaustive-deps

  const row = ({ to, icon, label: rawLabel, dot, also, exclude, custom, kids }) => {
    const label = tl(rawLabel);
    const on = isActive({ to, also, exclude }, pathname);
    const link = (
      <NavLink key={to} to={to} onClick={onClose} className={`pa-drawer-item${on ? " on" : ""}`}
        aria-current={on && !kids ? "page" : undefined}>
        {custom || <PaIcon name={icon} size={20} color={on ? accent : "var(--text-muted)"} />}
        <span className="lbl">{label}</span>
        {dot && <span className="pa-nav-dot" style={{ background: dot }} />}
      </NavLink>
    );
    // Tasarım L1-4: telefonda fantezi alt sayfaları çekmecede yaşar.
    if (!kids || !on) return link;
    return (
      <div key={to} className="pa-nav-kids-wrap">
        {link}
        <div className="pa-nav-kids">
          {kids.map((k) => {
            const kOn = isActive(k, pathname);
            return (
              <NavLink key={k.to} to={k.to} end={!!k.exact} onClick={onClose} className={`pa-nav-kid${kOn ? " on" : ""}`}
                aria-current={kOn ? "page" : undefined}>
                <span>{tl(k.label)}</span>{kOn && <i />}
              </NavLink>
            );
          })}
        </div>
      </div>
    );
  };

  return (
    <div className={`md:hidden pa-drawer-root${open ? " open" : ""}`} aria-hidden={!open}
      style={{ "--acc": accent }}>
      <div className="pa-drawer-backdrop" onClick={onClose} />
      <nav className="pa-drawer" aria-label={t("shell.main_nav")}>
        <div className="pa-drawer-head">
          <span className="pa-side-logo">
            <Logo size={26} />
            <span className="pa-wordmark"><b className="w">PRIMARY</b> <b className="g">ARCH</b></span>
          </span>
          <button onClick={onClose} aria-label={t("shell.close_menu")} className="pa-drawer-close">
            <PaIcon name="close" size={22} color="var(--text-secondary)" />
          </button>
        </div>

        <SectionSwitch section={section} />
        <LangSwitch />

        <div className="pa-drawer-groups">
          {NAV[section].map(g => (
            <div key={g.title} className="pa-nav-group">
              <span className="pa-nav-title">{tl(g.title)}</span>
              {g.items.map(row)}
            </div>
          ))}
          <div className="pa-nav-group">
            <span className="pa-nav-title">{tl("More")}</span>
            {row({ to: "/rankit", label: "RankIt", custom: <RankItMark size={20} /> })}
            {isAdmin && row({ to: "/admin/data", icon: "admin", label: "Admin" })}
          </div>
        </div>

        {isLoggedIn ? (
          <button className="pa-drawer-user" onClick={() => navigate("/profile")}>
            <span className="pa-avatar" style={{ "--acc": accent }}>{user.username?.[0]?.toUpperCase()}</span>
            <span className="who">{user.username}</span>
            <span className="go">{savedCount != null ? tp("shell.saved_rosters", savedCount) : tl("Profile")}</span>
          </button>
        ) : (
          <button className="pa-drawer-user" onClick={() => navigate("/login")}>
            <span className="who">{t("shell.sign_in_to_save")}</span>
            <span className="go">{tl("Sign in")}</span>
          </button>
        )}
      </nav>
    </div>
  );
}
