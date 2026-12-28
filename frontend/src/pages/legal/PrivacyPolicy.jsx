import { Link } from "react-router-dom";
import LegalPageLayout, { Section } from "./LegalPageLayout";
import { useLang } from "../../contexts/LanguageContext";
import { PrivacyTr } from "./legalTr";
import { ADS_ENABLED } from "../../lib/ads";

export default function PrivacyPolicy() {
  const { t, lang } = useLang();
  return (
    <LegalPageLayout
      title={t("lg.privacy.title")}
      description={t("lg.privacy.desc")}
      path="/privacy-policy"
    >
      {lang === "tr" ? <PrivacyTr /> : (
      <>
      <Section heading="What we collect">
        <p>
          When you create an account, we collect your email address, a username you choose,
          and a password (stored as a salted hash, never in plain text). If you play the
          Lineup Builder game or draft a lineup, we store the roster you built, your simulation
          results, and any leaderboard entries tied to your account.
        </p>
        <p>
          We use standard web server logging (IP address, browser type, pages visited) for
          security and abuse prevention.
        </p>
      </Section>

      <Section heading="How we use it">
        <p>
          Account data is used to let you log in, save game results, appear on leaderboards
          under your chosen username, and comment on blog articles. We do not sell your
          personal data to third parties.
        </p>
      </Section>

      <Section heading="Cookies">
        <p>
          The site uses a browser-stored login token (localStorage) to keep you signed in
          between visits.
        </p>
      </Section>

      {ADS_ENABLED && (
        <Section heading="Advertising">
          <p>
            Some pages (blog articles, player pages, the glossary and the about page) show ads from Google AdSense.
            Google and its advertising partners may use cookies, your IP address and similar identifiers to choose
            ads, limit how often you see them, prevent fraud and measure results. Google explains this
            at <a href="https://policies.google.com/technologies/partner-sites" target="_blank" rel="noreferrer" style={{ color: "var(--yamabuki)" }}>How Google uses information from sites that use its services</a>.
          </p>
          <p>
            In the European Economic Area, the United Kingdom and Switzerland we ask for your consent first, and you can
            change it at any time with "Ad choices" at the bottom of the page. Anywhere, you can turn off
            personalized ads in <a href="https://myadcenter.google.com" target="_blank" rel="noreferrer" style={{ color: "var(--yamabuki)" }}>Google My Ad Center</a>.
          </p>
        </Section>
      )}

      <Section heading="Your rights">
        <p>
          You can request a copy of the personal data we hold about you, ask us to correct it,
          or ask us to delete your account and associated data. You can delete your account
          yourself at any time: in the RankIt app under Profile → Settings, or on the web at{" "}
          <Link to="/account/delete" style={{ color: "var(--yamabuki)" }}>primaryarch.net/account/delete</Link>.
          Deletion removes your profile and everything tied to it; articles you wrote stay
          published without your name. For any other request, email{" "}
          <a href="mailto:info@primaryarch.net" style={{ color: "var(--yamabuki)" }}>info@primaryarch.net</a>.
        </p>
      </Section>

      <Section heading="Children">
        <p>
          Primary Arch is not directed at children under 13, and we do not knowingly collect
          data from them.
        </p>
      </Section>

      <Section heading="Changes to this policy">
        <p>
          We may update this policy as the site changes. Material changes will be reflected
          by an updated "last modified" date on this page once it is finalized.
        </p>
      </Section>

      <Section heading="Contact">
        <p>
          Questions about this policy:{" "}
          <a href="mailto:info@primaryarch.net" style={{ color: "var(--yamabuki)" }}>info@primaryarch.net</a>{" "}
          or the <Link to="/contact" style={{ color: "var(--yamabuki)" }}>contact page</Link>.
        </p>
      </Section>
      </>
      )}
    </LegalPageLayout>
  );
}
