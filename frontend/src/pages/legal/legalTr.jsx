// Yasal sayfaların TÜRKÇE gövdeleri. İngilizce metin ilgili sayfa dosyasında DEĞİŞMEDEN durur;
// dil seçimi useLang().lang ile yapılır. Anlam birebir, hukuki terimler doğal Türkçe.
// Güncel İngilizce metin değişirse buradaki karşılığı da güncellenmeli.
import { Link } from "react-router-dom";
import { Section } from "./LegalPageLayout";

const LINK = { color: "var(--yamabuki)" };
const MAIL = <a href="mailto:info@primaryarch.net" style={LINK}>info@primaryarch.net</a>;

/** TR sayfalarının başındaki tek satırlık not (EN'de karşılığı yok). */
export const TR_NOTE = "Bu çeviri bilgilendirme amaçlıdır; çelişki halinde İngilizce metin geçerlidir.";

export function AffiliateTr() {
  return (
    <Section>
      <p>
        Primary Arch'taki bazı bağlantılar — örneğin Sorare NBA veya Yahoo Fantasy gibi
        fantezi spor platformlarına giden bağlantılar — ortaklık (affiliate) bağlantısı olabilir.
        Birine tıklayıp kaydolur veya satın alma yaparsanız, size ek bir maliyeti olmadan
        komisyon kazanabiliriz.
      </p>
      <p>
        [YER TUTUCU: bu sayfa, herhangi bir ortaklık programı fiilen onaylanmadan önce yazılmıştır
        (bkz. yol haritası Faz 4.1 — bu başvurular henüz yapılmadı). Bir program yayına girdiğinde,
        belirli ortakları burada adlarıyla listeleyin ve bu bildirimin o programın gerektirdiği
        bildirim diline uyduğunu doğrulayın (örneğin Amazon Associates'in kendi zorunlu ifadesi vardır).]
      </p>
      <p>
        Ortaklık ilişkileri bir oyuncunun, kadronun veya arketipin nasıl puanlandığını asla
        etkilemez — derecelendirme motorunun hiçbir ortaklık programından haberi ya da bağlantısı yoktur.
      </p>
    </Section>
  );
}

export function PrivacyTr() {
  return (
    <>
      <Section heading="Ne topluyoruz">
        <p>
          Hesap oluşturduğunuzda e-posta adresinizi, seçtiğiniz bir kullanıcı adını ve bir parolayı
          topluyoruz (parola tuzlanmış karma olarak saklanır, asla düz metin olarak değil). Lineup Builder
          oyununu oynarsanız ya da bir kadro seçerseniz, kurduğunuz kadroyu, simülasyon sonuçlarınızı
          ve hesabınıza bağlı liderlik tablosu kayıtlarını saklarız.
        </p>
        <p>
          Güvenlik ve kötüye kullanımı önleme amacıyla standart web sunucusu günlüğü tutuyoruz (IP adresi,
          tarayıcı türü, ziyaret edilen sayfalar). [YER TUTUCU: herhangi bir üçüncü taraf analitiğinin —
          örneğin Google Analytics — etkin olup olmadığını doğrulayın; etkinse adını yazın ve kendi
          gizlilik politikasına buradan bağlantı verin.]
        </p>
      </Section>

      <Section heading="Nasıl kullanıyoruz">
        <p>
          Hesap verileri, giriş yapmanızı, oyun sonuçlarını kaydetmenizi, seçtiğiniz kullanıcı adıyla
          liderlik tablolarında yer almanızı ve blog yazılarına yorum yapmanızı sağlamak için kullanılır.
          Kişisel verilerinizi üçüncü taraflara satmıyoruz.
        </p>
      </Section>

      <Section heading="Çerezler">
        <p>
          Site, ziyaretler arasında oturumunuzu açık tutmak için tarayıcıda saklanan bir giriş belirteci
          (localStorage) kullanır. [YER TUTUCU: analitik/reklamlar etkinleşince ek çerezleri listeleyin —
          GA4 ve AdSense kendi çerezlerini yerleştirir ve site AB/Birleşik Krallık ziyaretçilerine hizmet
          veriyorsa buradan, vazgeçme (opt-out) mekanizmasıyla birlikte açıklanmalıdır.]
        </p>
      </Section>

      <Section heading="Haklarınız">
        <p>
          Hakkınızda tuttuğumuz kişisel verilerin bir kopyasını isteyebilir, düzeltmemizi talep edebilir
          veya hesabınızın ve ilişkili verilerin silinmesini isteyebilirsiniz. Hesabınızı istediğiniz zaman
          kendiniz silebilirsiniz: RankIt uygulamasında Profil → Ayarlar (Profile → Settings) altından veya web'de{" "}
          <Link to="/account/delete" style={LINK}>primaryarch.net/account/delete</Link> adresinden.
          Silme işlemi profilinizi ve ona bağlı her şeyi kaldırır; yazdığınız makaleler adınız olmadan
          yayında kalır. Diğer tüm talepler için {MAIL} adresine e-posta gönderin.
          [YER TUTUCU: AB/Birleşik Krallık/Kaliforniya kullanıcılarınız varsa, bir inceleyicinin önerdiği
          GDPR/UK GDPR/CCPA'ya özgü talep işleme dilini ekleyin.]
        </p>
      </Section>

      <Section heading="Çocuklar">
        <p>
          Primary Arch 13 yaşın altındaki çocuklara yönelik değildir ve onlardan bilerek veri toplamayız.
          [YER TUTUCU: bulunduğunuz yargı bölgelerinde geçerli yaş sınırını doğrulayın — ABD'de COPPA
          uyarınca 13, bazı AB üye devletlerinde yerel yasayla düşürülmedikçe 16.]
        </p>
      </Section>

      <Section heading="Bu politikadaki değişiklikler">
        <p>
          Site değiştikçe bu politikayı güncelleyebiliriz. Önemli değişiklikler, metin kesinleştiğinde bu
          sayfadaki "son değiştirilme" tarihinin güncellenmesiyle yansıtılacaktır.
        </p>
      </Section>

      <Section heading="İletişim">
        <p>
          Bu politikayla ilgili sorular için: {MAIL} veya <Link to="/contact" style={LINK}>iletişim sayfası</Link>.
        </p>
      </Section>
    </>
  );
}

export function TermsTr() {
  return (
    <>
      <Section heading="Primary Arch nedir">
        <p>
          Primary Arch bir istatistik ve eğlence sitesidir: basketbol oyuncularını arketiplere ayırır,
          kadroları puanlar ve karşılaştırır, ayrıca simüle edilmiş kadrolar seçip bunları diğer
          kullanıcılara veya simüle edilmiş sezonlara karşı oynadığınız bir oyun ("Lineup Builder") sunar.
          Bu sitedeki hiçbir şey gerçek parayla kumar değildir — giriş ücreti, nakit ödül veya herhangi
          bir bahis yoktur. [YER TUTUCU: gelir modeli ileride değişirse bunun hâlâ geçerli olduğunu doğrulayın.]
        </p>
      </Section>

      <Section heading="İstatistiklerin ve simülasyonların doğruluğu">
        <p>
          Oyuncu arketipleri, skorlar ve simülasyon sonuçları bir algoritma tarafından üretilir ve yalnızca
          eğlence ve analiz amacıyla sunulur. Bunlar gerçek değil, istatistiksel modellerden türetilmiş
          görüşlerdir; bahis, profesyonel izcilik kararları veya yanlışlığın zarara yol açabileceği herhangi
          bir amaç için güvenilmemelidir. Hiçbir istatistiğin veya simüle edilmiş sonucun doğruluğunu,
          eksiksizliğini veya güncelliğini garanti etmeyiz.
        </p>
      </Section>

      <Section heading="Hesaplar">
        <p>
          Giriş bilgilerinizi güvende tutmaktan ve hesabınız altında olan her şeyden siz sorumlusunuz.
          Doğru bir e-posta adresi vermelisiniz. Bu koşulları ihlal eden, oyunun eşleştirme veya liderlik
          tablosu sistemlerini kötüye kullanan ya da aşağıdaki kurallara aykırı içerik paylaşan hesapları
          askıya alabilir veya kapatabiliriz.
        </p>
      </Section>

      <Section heading="Kullanıcı tarafından oluşturulan içerik">
        <p>
          RankIt incelemeleri, yanıtlar, listeler, canlı sohbet mesajları, blog yorumları, kullanıcı adları
          ve paylaştığınız diğer her şey{" "}
          <Link to="/community-guidelines" style={LINK}>Topluluk Kuralları</Link>'na uymalıdır.
          Sakıncalı içeriğe veya kötüye kullanan kullanıcılara <strong>sıfır tolerans</strong> vardır:
          nefret söylemi, taciz, tehdit, cinsel içerik, spam ve yasa dışı içerik hiçbir yerde kabul edilmez.
        </p>
        <p>
          Gönderiler yayımlanmadan önce filtrelenir; her gönderi ve profil şikâyet edilebilir, yazarı
          engellenebilir. Şikâyetleri 24 saat içinde inceler, kuralları çiğneyen içeriği kaldırır ve bunu
          paylaşan hesapları askıya alır veya kapatırız. Paylaştığınız içeriğin sahipliği sizde kalır;
          ancak bize onu sitede ve RankIt uygulamasında görüntüleme lisansı verirsiniz.
        </p>
      </Section>

      <Section heading="Ortaklık ve reklam bildirimi">
        <p>
          Bazı sayfalar ortaklık bağlantıları veya reklam içerebilir — ayrıntılar için ayrı{" "}
          <a href="/affiliate-disclosure" style={LINK}>Ortaklık Bildirimi</a> sayfasına bakın.
        </p>
      </Section>

      <Section heading="Sorumluluğun sınırlandırılması">
        <p>
          Site, herhangi bir türde garanti verilmeksizin "olduğu gibi" sunulur. [YER TUTUCU: bir inceleyici,
          bulunduğunuz yargı bölgesine uygun sorumluluk sınırlama ve tazminat dilini doğrulamalıdır — bu,
          ülkeye/eyalete göre önemli ölçüde değişir.]
        </p>
      </Section>

      <Section heading="Bu koşullardaki değişiklikler">
        <p>
          Site geliştikçe bu koşulları güncelleyebiliriz; bir güncellemeden sonra siteyi kullanmaya devam
          etmeniz, revize edilmiş koşulları kabul ettiğiniz anlamına gelir.
        </p>
      </Section>

      <Section heading="İletişim">
        <p>
          Bu koşullarla ilgili sorular için: {MAIL} veya <Link to="/contact" style={LINK}>iletişim sayfası</Link>.
        </p>
      </Section>
    </>
  );
}

export function GuidelinesTr() {
  return (
    <>
      <Section heading="Nerelerde geçerli">
        <p>
          Primary Arch'ta paylaşım yapabileceğiniz veya konuşabileceğiniz her yerde: RankIt incelemeleri ve
          yanıtları, listeler (başlıklar, açıklamalar ve notlar), canlı maç sohbeti, kullanıcı adları ve blog
          yorumları. Hesap oluştururken kabul ettiğiniz{" "}
          <Link to="/terms-of-service" style={LINK}>Kullanım Koşulları</Link> ile birlikte geçerlidir.
        </p>
      </Section>

      <Section heading="Sıfır tolerans">
        <p>Hiçbir yerde, hiçbir dilde şunlara izin vermiyoruz:</p>
        <ul className="list-disc pl-5 space-y-1.5">
          <li>Irkı, etnik kökeni, uyruğu, dini, cinsiyeti, cinsel yönelimi, engelliliği veya korunan başka bir grubu hedef alan nefret söylemi ya da hakaretler.</li>
          <li>Taciz, zorbalık, tehdit veya şiddeti teşvik — oyunculara, hakemlere, taraftarlara veya diğer üyelere karşı.</li>
          <li>Cinsel içerik ve reşit olmayanları cinselleştiren her şey.</li>
          <li>Spam, dolandırıcılık, reklam, bahis tüyoları veya bunlara giden bağlantılar.</li>
          <li>Birinin özel bilgilerini paylaşmak ya da başkası gibi davranmak.</li>
          <li>Yasa dışı her şey.</li>
        </ul>
        <p>
          Maçlar, takımlar ve oyuncular hakkındaki güçlü görüşler hoş karşılanır — kişiyi değil, oyunu
          eleştirin. Sonucu ele veren incelemeleri spoiler olarak işaretleyin.
        </p>
      </Section>

      <Section heading="Filtreleme">
        <p>
          Gönderiler yayımlanmadan önce kontrol edilir. Hakaretler ve en ağır küfürler engellenir, yanıtlarda
          ve sohbette bağlantılara izin verilmez. Filtre yalnızca ilk savunma hattıdır: geri kalanı üyelerden
          gelen şikâyetlerle yakalanır.
        </p>
      </Section>

      <Section heading="Şikâyet etme">
        <p>
          Her inceleme, yanıt, liste, sohbet mesajı ve profilin <strong>Şikâyet et</strong> (Report) seçeneğini içeren
          bir <strong>⋯</strong> menüsü vardır. Bir neden seçin ve isterseniz not ekleyin. Her şikâyeti{" "}
          <strong>24 saat içinde</strong> inceleriz. Aynı gönderiyi birden fazla üye şikâyet ettiğinde, biz
          bakarken gönderi hemen gizlenir.
        </p>
        <p>
          Ayrıca {MAIL} adresine yazabilir veya{" "}
          <Link to="/contact" style={LINK}>iletişim sayfasını</Link> kullanabilirsiniz.
        </p>
      </Section>

      <Section heading="Engelleme">
        <p>
          Aynı <strong>⋯</strong> menüsünde <strong>Engelle</strong> (Block) seçeneği de vardır. Birini engellediğinizde,
          ikiniz de birbirinizin incelemelerini, yanıtlarını, listelerini veya sohbet mesajlarını görmezsiniz,
          birbirinizi takip etmeyi bırakırsınız ve o kişi sizi takip edemez ya da size yanıt veremez. Ona
          bildirilmez. Engeli RankIt → Ayarlar (Settings) → Engellenen hesaplar (Blocked accounts) bölümünden kaldırabilirsiniz.
        </p>
      </Section>

      <Section heading="Kurallar çiğnendiğinde ne olur">
        <p>
          Bu kurallara aykırı içerik kaldırılır. Bunu paylaşan veya kaldırmadan sonra tekrar tekrar geri gelen
          hesaplar askıya alınır; ciddi durumlar (nefret söylemi, tehdit, reşit olmayanları içeren cinsel içerik)
          ilk ihlalde kapatılır. Yasanın gerektirdiği hâllerde yasa dışı içeriği yetkililere bildiririz.
        </p>
      </Section>
    </>
  );
}
