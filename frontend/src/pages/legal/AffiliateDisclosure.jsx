import LegalPageLayout, { Section } from "./LegalPageLayout";
import { useLang } from "../../contexts/LanguageContext";
import { AffiliateTr } from "./legalTr";

export default function AffiliateDisclosure() {
  const { t, lang } = useLang();
  return (
    <LegalPageLayout
      title={t("lg.affiliate.title")}
      description={t("lg.affiliate.desc")}
      path="/affiliate-disclosure"
    >
      {lang === "tr" ? <AffiliateTr /> : (
      <Section>
        <p>
          Some links on Primary Arch — for example, links to fantasy-sports platforms like
          Sorare NBA or Yahoo Fantasy — may be affiliate links. If you click one and sign up
          or make a purchase, we may earn a commission at no extra cost to you.
        </p>
        <p>
          Affiliate relationships never influence how a player, lineup, or archetype is
          scored — the rating engine has no knowledge of, or connection to, any affiliate
          program.
        </p>
      </Section>
      )}
    </LegalPageLayout>
  );
}
