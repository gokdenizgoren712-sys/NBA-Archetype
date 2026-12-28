// Explore başlığı (handoff 8a/8b/11a): 40px "Explore" + alt çizgili sekmeler
// solda, sekmeye özgü kontroller (arama, sayı…) sağda. Sekmeler kendi URL'lerini
// korur (bookmark/SEO) — geçiş sadece navigate.
import { useEffect, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { useLang } from "../../contexts/LanguageContext";
import "./explore.css";

export const EXPLORE_TABS = [
  { key: "map",      path: "/basketball/explore",  label: "Map" },
  { key: "compare",  path: "/basketball/compare",  label: "Compare" },
  { key: "affinity", path: "/basketball/affinity", label: "Affinity" },
];

export default function ExploreHeader({ active, aside, title = "Explore", tabs = EXPLORE_TABS, eyebrow }) {
  const { t } = useLang();
  // Etiketler İngilizce kalır ("Map", "Compare"…); çeviri anahtarı etiketten türer, yoksa etiketin kendisi
  const tr = (s) => { const k = `ex.t.${String(s).toLowerCase().replace(/[^a-z0-9]+/g, "_")}`; const v = t(k); return v === k ? s : v; };
  const label = tabs.find(x => x.key === active)?.label;
  const navigate = useNavigate();
  // Çok sekmeli başlıkta (History/Lab) etkin sekme kaydırılabilir şeritte görünür kalsın.
  const nav = useRef(null);
  useEffect(() => {
    const el = nav.current?.querySelector(".on");
    if (el && nav.current && nav.current.scrollWidth > nav.current.clientWidth) nav.current.scrollLeft = el.offsetLeft - 16;
  }, [active]);
  return (
    <header className="ex-head">
      <div className="ex-head-l">
        <div>
          <p className="pa-eyebrow">{eyebrow || (label ? t("ex.eyebrow_tab", { title: tr(title), label: tr(label) }) : t("ex.eyebrow", { title: tr(title) }))}</p>
          <h1>{tr(title)}</h1>
        </div>
        <nav className="ex-tabs" role="tablist" ref={nav}>
          {tabs.map(x => (
            <button key={x.key} role="tab" aria-selected={active === x.key}
              className={active === x.key ? "on" : ""}
              onClick={() => active !== x.key && navigate(x.path)}>{tr(x.label)}</button>
          ))}
        </nav>
      </div>
      {aside && <div className="ex-head-r">{aside}</div>}
    </header>
  );
}
