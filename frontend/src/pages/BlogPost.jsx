import { useState, useEffect, useMemo } from "react";
import { useParams, Link } from "react-router-dom";
import { useAuth } from "../contexts/AuthContext";
import DOMPurify from "dompurify";
import { SEO } from "../hooks/useSEO";
import { useLang } from "../contexts/LanguageContext";
import { EmptyState } from "../components/states/States";
import AdSlot from "../components/ads/AdSlot";
import { articleTheme, fmtDate } from "./Blog";
import "./blog.css";

// ── Blog yazısı (handoff 11e / mobil 21d) ───────────────────────────────────
// Ortalı 720px makale: kırıntı, 48px başlık, yazar satırı, görsel, 17px/1.75
// gövde. Yorumlar altta, aynı dilde (kutusuz satırlar).
export default function BlogPost() {
  const { t, locale } = useLang();
  const { slug } = useParams();
  const { token, user, isLoggedIn } = useAuth();
  const [article, setArticle] = useState(null);
  const [comments, setComments] = useState([]);
  const [comment, setComment] = useState("");
  const [loading, setLoading] = useState(true);
  const [posting, setPosting] = useState(false);
  const [error, setError]   = useState("");
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    setLoading(true);
    Promise.all([
      fetch(`/api/articles/${slug}`).then(r => { if (!r.ok) throw new Error(); return r.json(); }),
      fetch(`/api/articles/${slug}/comments`).then(r => r.json()),
    ]).then(([art, com]) => { setArticle(art); setComments(com.comments || []); })
      .catch(() => setArticle(null))
      .finally(() => setLoading(false));
  }, [slug]);

  // Sunucu da temizliyor (nh3); burada ikinci kat — HTML'e script/olay
  // özniteliği sızarsa okuyanın oturumu (localStorage token) çalınırdı.
  const html = useMemo(() => DOMPurify.sanitize(article?.content || "", { USE_PROFILES: { html: true } }), [article]);
  const minutes = useMemo(() => {
    const words = (html.replace(/<[^>]+>/g, " ").match(/\S+/g) || []).length;
    return words ? Math.max(1, Math.round(words / 220)) : null;
  }, [html]);

  const submitComment = async () => {
    if (!comment.trim()) return;
    setPosting(true); setError("");
    try {
      const res = await fetch(`/api/articles/${slug}/comments`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body: JSON.stringify({ content: comment }),
      });
      if (!res.ok) throw new Error("__nopost");
      const data = await res.json();
      setComments(c => [...c, { id: data.id, content: comment, username: user.username, user_id: user.id, created_at: new Date().toISOString() }]);
      setComment("");
    } catch (e) { setError(e.message); }
    finally { setPosting(false); }
  };

  const deleteComment = async (id) => {
    const r = await fetch(`/api/comments/${id}`, { method: "DELETE", headers: { Authorization: `Bearer ${token}` } });
    if (r.ok) setComments(c => c.filter(x => x.id !== id));
  };

  const share = async () => {
    const url = window.location.href;
    if (navigator.share) await navigator.share({ title: article?.title, url }).catch(() => {});
    else { await navigator.clipboard.writeText(url).catch(() => {}); setCopied(true); setTimeout(() => setCopied(false), 2000); }
  };

  if (loading) return <div className="bl-page"><div className="bp-article"><div className="pa-skel" style={{ height: 48, width: "80%" }} /><div className="pa-skel" style={{ height: 260, borderRadius: "var(--radius-frame)" }} /></div></div>;
  if (!article) return (
    <EmptyState title={t("gm.bl.missing_t")} body={t("gm.bl.missing_x")}
      actions={[{ label: t("gm.bl.back"), primary: true, onClick: () => { window.location.href = "/blog"; } }]} />
  );

  const th = articleTheme(article.title);

  return (
    <>
      <SEO title={article.title} description={article.title} path={`/blog/${slug}`} />
      <div className="bl-page" style={{ "--c": th.c }}>
        <article className="bp-article">
          <div className="bp-crumb">
            <span><Link to="/blog">{t("gm.bl.h1")}</Link>{th.tag && <> <i>/</i> <em>{th.tag}</em></>}</span>
            <button onClick={share}>{copied ? t("gm.bl.link_copied") : t("gm.bl.share")}</button>
          </div>
          <h1>{article.title}</h1>
          <div className="bp-by">
            <span className="av">{(article.author || "?")[0].toUpperCase()}</span>
            <span>{[article.author, fmtDate(article.created_at, locale), minutes ? t("gm.bl.read_min", { n: minutes }) : null].filter(Boolean).join(" · ")}</span>
            {user?.role === "admin" && <Link to={`/admin/articles/${article.id}/edit`}>{t("gm.bl.edit")}</Link>}
          </div>
          {(article.cover_image_url || th.art) && (
            <div className="bp-hero">
              {article.cover_image_url ? <img className="cover" src={article.cover_image_url} alt="" /> : <img className="art" src={th.art} alt="" />}
            </div>
          )}
          <div className="prose-nba bp-prose" dangerouslySetInnerHTML={{ __html: html }} />
          <AdSlot key={slug} />

          <section className="bp-comments">
            <h2>{t("gm.bl.comments")}{comments.length > 0 && <em>{comments.length}</em>}</h2>
            {isLoggedIn ? (
              <div className="bp-write">
                <textarea value={comment} onChange={e => setComment(e.target.value)} rows={3} placeholder={t("gm.bl.add_ph")} aria-label={t("gm.bl.write_aria")} />
                {error && <p className="bp-err">{error === "__nopost" ? t("gm.bl.not_posted") : error}</p>}
                <button onClick={submitComment} disabled={posting || !comment.trim()} className="pa-btn-primary">{posting ? t("gm.bl.posting") : t("gm.bl.post")}</button>
              </div>
            ) : (
              <p className="bp-signin"><Link to={`/login?next=/blog/${slug}`}>{t("gm.bl.signin_pre")}</Link>{t("gm.bl.signin_post")}</p>
            )}
            {comments.length === 0 ? <p className="bp-none">{t("gm.bl.no_comments")}</p> : comments.map(c => (
              <div key={c.id} className="bp-c">
                <div className="h">
                  <b>{c.username}</b>
                  <span>{fmtDate(c.created_at)}</span>
                  {(user?.id === c.user_id || user?.role === "admin") && <button onClick={() => deleteComment(c.id)}>{t("gm.bl.delete")}</button>}
                </div>
                <p>{c.content}</p>
              </div>
            ))}
          </section>
        </article>
      </div>
    </>
  );
}
