// Tasarım 13 — Kayıtlı ligler ve draftlar. Açınca kaldığın yerden: lig ayarları
// uygulanır, mock sonucuna, asistan işaretlenmiş picklerine döner.
import { useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../../contexts/AuthContext";
import { useLang } from "../../contexts/LanguageContext";
import { SEO } from "../../hooks/useSEO";
import { fz } from "./fantasyApi";
import { LineIcon, ErrorNote, SkeletonList, formatPatch } from "./ui";
import { useFantasy, useIsPhone } from "./useFantasy";

const TABS = ["league", "mock", "assistant"];
const UNDO_MS = 6000;

export default function FantasySaved() {
  const f = useFantasy();
  const { t, fmtDate } = useLang();
  const fmtDay = (iso) => fmtDate(new Date(`${iso.replace(" ", "T")}Z`), { month: "short", day: "numeric" });
  const navigate = useNavigate();
  const phone = useIsPhone();
  const { isLoggedIn } = useAuth();
  const [params, setParams] = useSearchParams();
  const tab = TABS.some((k) => k === params.get("tab")) ? params.get("tab") : "league";
  const [rows, setRows] = useState(null);
  const [error, setError] = useState(null);
  const [pending, setPending] = useState({});   // id → zamanlayıcı (geri alınabilir silme)
  const [menu, setMenu] = useState(null);
  const [busy, setBusy] = useState(false);
  const timers = useRef({});

  const load = () => {
    setError(null);
    fz.drafts.list().then((d) => setRows(d.drafts || [])).catch(setError);
  };
  useEffect(() => { if (isLoggedIn) load(); }, [isLoggedIn]);
  useEffect(() => () => Object.values(timers.current).forEach(clearTimeout), []);

  const open = async (id) => {
    setBusy(true);
    try {
      const d = await fz.drafts.get(id);
      if (d.kind === "league") {
        f.set(formatPatch(d, { id: d.id, name: d.name }));
        navigate("/basketball/fantasy");
        return;
      }
      f.set(formatPatch(d));
      const fmt = d.format.key === "custom" ? { ...d.format, teams: d.teams } : d.format.key;
      if (d.kind === "mock") {
        sessionStorage.setItem(`fz_mock_${JSON.stringify([fmt, d.teams, d.slot])}`, JSON.stringify(d.state));
        navigate("/basketball/fantasy/mock");
      } else {
        localStorage.setItem(`fz_assist_${JSON.stringify([fmt, d.teams, d.slot])}`, JSON.stringify(d.state.order || []));
        navigate("/basketball/fantasy/assistant");
      }
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };

  // Ana sayfadaki "?open=" bağlantısı
  useEffect(() => {
    const id = params.get("open");
    if (id && isLoggedIn) open(Number(id));
  }, []);   // eslint-disable-line react-hooks/exhaustive-deps

  const duplicate = async (id) => {
    try {
      const d = await fz.drafts.get(id);
      await fz.drafts.create({ kind: d.kind, name: t("fz.sv.copy", { name: d.name }).slice(0, 60), format: d.format, teams: d.teams,
                               slot: d.slot, state: d.state, result: d.result || undefined });
      load();
    } catch (e) { setError(e); }
  };

  const remove = (id) => {
    setMenu(null);
    timers.current[id] = setTimeout(() => {
      fz.drafts.remove(id).then(load).catch(setError);
      setPending((p) => { const n = { ...p }; delete n[id]; return n; });
    }, UNDO_MS);
    setPending((p) => ({ ...p, [id]: true }));
  };
  const undo = (id) => {
    clearTimeout(timers.current[id]);
    setPending((p) => { const n = { ...p }; delete n[id]; return n; });
  };

  const list = (rows || []).filter((r) => r.kind === tab);

  const tabBar = (
    <div style={{ display: "flex", gap: 4, boxShadow: "inset 0 -1px 0 var(--raised)", padding: phone ? "0 8px" : 0 }}>
      {TABS.map((k) => (
        <button key={k} onClick={() => setParams({ tab: k }, { replace: true })}
          style={{ flex: phone ? 1 : "none", height: phone ? 48 : 44, padding: "0 14px", border: 0, background: "transparent", cursor: "pointer",
                   color: tab === k ? "var(--text-primary)" : "var(--text-muted)", boxShadow: tab === k ? "inset 0 -2px 0 var(--text-primary)" : "none",
                   fontSize: phone ? 13 : 15, fontWeight: 500 }}>{t(`fz.sv.tab.${k}`)}</button>
      ))}
    </div>
  );

  const meta = (r) => [r.format_label || t("fz.sv.custom"), t("fz.sv.teams", { n: r.teams }), r.slot ? t("fz.sv.slot", { n: r.slot }) : null, fmtDay(r.updated_at)].filter(Boolean).join(" · ");

  return (
    <>
      <SEO title={t("fz.sv.seo_title")} description={t("fz.sv.seo_desc")} path="/basketball/fantasy/saved" />
      <div className="fz-page" style={{ maxWidth: 960 }}>
        <div className="fz-head">
          <p className="pa-eyebrow">{t("fz.sv.eyebrow")}</p>
        <h1 className="fz-h1">{t("fz.sv.h1")}</h1>
          <button className="fz-btn fz-desk-only" onClick={f.openSettings}>{t("fz.sv.new_league")}</button>
        </div>
        {!isLoggedIn ? (
          <div className="fz-state">
            <span className="t">{t("fz.sv.signin_t")}</span>
            <span className="b">{t("fz.sv.signin_b")}</span>
            <button className="fz-btn sm" style={{ marginTop: 6 }} onClick={() => navigate("/login")}>{t("fz.sv.signin")}</button>
          </div>
        ) : (
          <>
            {tabBar}
            {error && <ErrorNote error={error} onRetry={load} what={t("fz.sv.what")} />}
            {!rows && !error && <SkeletonList rows={4} height={64} />}
            <div style={{ display: "flex", flexDirection: "column", opacity: busy ? 0.6 : 1 }}>
              {list.map((r) => (pending[r.id] ? (
                <div key={r.id} className="fz-row" style={{ display: "flex", alignItems: "center", gap: 12, minHeight: phone ? 68 : 64 }}>
                  <span className="fz-sub" style={{ flex: 1 }}>{t("fz.sv.deleted", { name: r.name })}</span>
                  <button className="fz-link" style={{ fontSize: 14, fontWeight: 600 }} onClick={() => undo(r.id)}>{t("fz.sv.undo")}</button>
                </div>
              ) : phone ? (
                <div key={r.id} className="fz-row" style={{ display: "flex", alignItems: "center", gap: 10, minHeight: 68 }}>
                  <button onClick={() => open(r.id)} style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 3, border: 0, background: "none", color: "inherit", textAlign: "left", padding: 0 }}>
                    <span style={{ fontSize: 15, fontWeight: 600 }}>{r.name}</span>
                    <span className="fz-meta" style={{ whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{meta(r)}</span>
                  </button>
                  {r.grade && <span className="fz-num" style={{ fontSize: 17 }}>{r.grade.replace("-", "−")}</span>}
                  <button className="fz-close" style={{ color: "var(--text-primary)", width: 44, height: 44 }} aria-label={t("fz.sv.actions_for", { name: r.name })} onClick={() => setMenu(r)}><LineIcon name="more" size={20} /></button>
                </div>
              ) : (
                <div key={r.id} className="fz-row" style={{ display: "grid", gridTemplateColumns: "minmax(0,1fr) 110px auto", gap: 18, alignItems: "center", minHeight: 64 }}>
                  <div style={{ display: "flex", flexDirection: "column", gap: 3, minWidth: 0 }}>
                    <span style={{ fontSize: 15, fontWeight: 600 }}>{r.name}</span><span className="fz-sub" style={{ fontSize: 13 }}>{meta(r)}</span>
                  </div>
                  <span className="fz-num" style={{ fontSize: 18, textAlign: "right" }}>{r.grade ? r.grade.replace("-", "−") : ""}</span>
                  <div style={{ display: "flex", gap: 4 }}>
                    <button className="fz-btn sm" onClick={() => open(r.id)}>{t("fz.sv.open")}</button>
                    <button className="fz-btn sm quiet" onClick={() => duplicate(r.id)}>{t("fz.sv.duplicate")}</button>
                    <button className="fz-btn sm quiet fz-muted danger" onClick={() => remove(r.id)}>{t("fz.sv.delete")}</button>
                  </div>
                </div>
              )))}
              {rows && list.length === 0 && (
                <div className="fz-state" style={{ padding: "48px 0" }}>
                  <span className="t">{t("fz.sv.nothing")}</span>
                  <span className="b">{t(`fz.sv.empty.${tab}`)}</span>
                  {tab === "assistant" && <button className="fz-btn" style={{ marginTop: 6 }} onClick={() => navigate("/basketball/fantasy/assistant")}>{t("fz.sv.open_assistant")}</button>}
                  {tab === "mock" && <button className="fz-btn" style={{ marginTop: 6 }} onClick={() => navigate("/basketball/fantasy/mock")}>{t("fz.sv.start_mock")}</button>}
                  {tab === "league" && <button className="fz-btn" style={{ marginTop: 6 }} onClick={f.openSettings}>{t("fz.sv.new_league")}</button>}
                </div>
              )}
            </div>
          </>
        )}
      </div>
      {menu && (
        <div className="fz-sheet-root" onClick={() => setMenu(null)}>
          <div className="fz-sheet" onClick={(e) => e.stopPropagation()} role="dialog" aria-label={t("fz.sv.actions_for", { name: menu.name })} style={{ gap: 0, padding: "8px 8px 20px" }}>
            <span className="fz-grip" style={{ marginBottom: 10 }} />
            <span className="fz-meta" style={{ padding: "4px 12px 8px" }}>{menu.name}</span>
            {[[t("fz.sv.open"), () => { setMenu(null); open(menu.id); }], [t("fz.sv.duplicate"), () => { setMenu(null); duplicate(menu.id); }]].map(([l, fn]) => (
              <button key={l} onClick={fn} style={{ height: 52, border: 0, borderRadius: "var(--radius)", background: "transparent", color: "var(--text-primary)", fontSize: 16, textAlign: "left", padding: "0 12px" }}>{l}</button>
            ))}
            <button onClick={() => remove(menu.id)} style={{ height: 52, border: 0, borderRadius: "var(--radius)", background: "transparent", color: "var(--danger)", fontSize: 16, textAlign: "left", padding: "0 12px" }}>{t("fz.sv.delete")}</button>
            <button className="fz-btn" style={{ height: 52, marginTop: 6, fontSize: 16 }} onClick={() => setMenu(null)}>{t("fz.sv.cancel")}</button>
          </div>
        </div>
      )}
    </>
  );
}
