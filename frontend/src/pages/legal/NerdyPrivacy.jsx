import { SEO } from "../../hooks/useSEO";
import { useLang } from "../../contexts/LanguageContext";
import { Section } from "./LegalPageLayout";
import "./legal.css";

// Football Nerdy / Basketball Nerdy uygulamalarının gizlilik metni (Gökdeniz onayıyla herkese açık).
// Girişsiz, alt bilgide bağlantısı YOK, sitemap'te YOK (noindex).
// Bilinmeyen alanlar (kayıt süresi, ülke, dayanak, yaş, yanıt süresi) bilerek metne konmadı.
const MAIL = <a href="mailto:info@primaryarch.net">info@primaryarch.net</a>;
const DELETE_URL = <a href="https://primaryarch.net/account/delete">https://primaryarch.net/account/delete</a>;
const ADS_URL = "https://policies.google.com/technologies/partner-sites";
const ADS_EN = <a href={ADS_URL}>How Google uses the data</a>;
const ADS_TR = <a href={ADS_URL}>Google'ın veriyi nasıl kullandığı</a>;

function Table({ head, rows }) {
  return (
    <div className="lg-table-wrap" tabIndex={0} role="region" aria-label={head[0]}>
      <table className="lg-table">
        <thead><tr>{head.map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
        <tbody>{rows.map((r) => <tr key={r[0]}>{r.map((c, i) => <td key={i}>{c}</td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}

function En() {
  return (
    <>
      <p>
        This policy covers two Android apps by Primary Arch: <strong>Football Nerdy by Primary Arch</strong> and{" "}
        <strong>Basketball Nerdy by Primary Arch</strong>. Data controller: Primary Arch. Contact: {MAIL}
      </p>
      <Section heading="In short">
        <ul>
          <li>You can use the app without an account. Nothing you write or draw then reaches us.</li>
          <li>If you sign in, your work is also kept on our server so that it stays the same on your devices.</li>
          <li>We do not sell your work or your account data, and we do not give them to advertisers. We do not measure how you use the app.</li>
          <li>The free version shows Google AdMob adverts. AdMob receives data about your device; see section 5. Premium has no adverts.</li>
        </ul>
      </Section>
      <Section heading="1. Without an account">
        <p>These stay only on your device, in the app's own storage:</p>
        <ul>
          <li>boards: player numbers, the player and team names you type, drawings, steps, recorded movements and notes</li>
          <li>
            your team: player names and numbers; with Premium also the calendar, attendance, player notes and goals. Even if
            you sign in, these stay only on your device and in the backup files you make, unless you share the team (section 3)
          </li>
          <li>
            your club (Premium): name, colour and the logo you choose. The logo is not sent to us; it appears only on the
            pictures, pages and videos you share
          </li>
          <li>drills, sessions and weeks</li>
          <li>your settings: language, look, running speed limit</li>
        </ul>
        <p>A message you type under "Build by writing" is read on your device. It is not sent over the internet.</p>
        <p>
          The app does not ask for your location, contacts, camera or microphone. "Record a movement" records where the
          players on the screen go. It does not record sound or video.
        </p>
        <p>
          <strong>How long:</strong> until you delete it, clear the app's data or uninstall the app. We have no copy, so we
          cannot bring it back. To make a backup: menu, "Share and save", "Save everything to a file".
        </p>
      </Section>
      <Section heading="2. What you share">
        <p>
          A picture, video, GIF, sheet, board code or backup file leaves the app only when you share it. The app and the
          person you choose can see what is in it. A backup file holds all your work, including the names you typed. We
          cannot delete a file after you have shared it.
        </p>
      </Section>
      <Section heading="3. If you sign in">
        <p>You sign in on primaryarch.net in your phone's browser. The app never sees your password.</p>
        <Table
          head={["Data", "Why", "How long"]}
          rows={[
            ["Email address, username", "To create the account, sign you in and reset your password", "Until the account is deleted"],
            ["Password (only a hash; never in readable form). There is none if you use Google sign-in", "Signing in", "Until the account is deleted"],
            ["Your boards, drills, sessions and weeks, including the player names, team names and notes in them", "To keep your devices the same", "Until you delete them or the account"],
            ["Your confirmation that you are 18 or older, and its time", "To open the app's account features to adults only", "Until the account is deleted"],
            ["The ID, version and time of change of each item", "To stop one device overwriting another", "With the item; for deleted items see below"],
            ["IP address and request logs", "Security and preventing abuse", "Standard server logging"],
          ]}
        />
        <p>
          Your sign-in key is kept in your phone's secure storage. The connection is encrypted with HTTPS. Your work is not
          end-to-end encrypted on the server, so our authorised staff could technically access it. We do not look at your
          content unless you ask for support, or security or the law requires it.
        </p>
        <p>
          <strong>Google sign-in:</strong> if you link a Google account, we store that Google account's ID and email address.
          When you unlink Google they are deleted; your account's own email address stays.
        </p>
        <p>
          <strong>When you delete a board,</strong> its content is removed from the server at once. Only the item's ID and
          the time of deletion remain, so that your other devices can delete it too. This marker stays for at least 90 days
          and is then cleared the next time your account syncs.
        </p>
        <p><strong>When you sign out,</strong> your work stays both on your device and in your account.</p>
        <p>
          <strong>Who sees it:</strong> we do not sell the data in your account. Only services working for us process it: hosting
          (Railway), account emails (Brevo) and, if you choose it, Google sign-in (Google).
        </p>
        <p>
          <strong>If you share your team or join one</strong> (in versions that have it; account and age 18+ required): a
          server of ours keeps your nickname, shirt number, position, a random ID for your account, and the boards, drills,
          sessions, weeks and calendar days the coach opens. Everyone in that team sees them. Names the coach writes on an
          opened board go along. Player notes, goals, attendance and the names the coach gives players in the squad are not
          sent. Your data is deleted when you leave, when the coach takes you out or closes the team, and within a day after you
          delete your account; if the coach deletes the account, the whole team is closed. Reports about a person are kept
          for 180 days.
        </p>
        <p><strong>Legal basis:</strong> providing the service you asked for and keeping it secure.</p>
      </Section>
      <Section heading="4. Player names and children">
        <p>
          The app is for coaches and adults. It is not directed at children. You can, however, write a player's name on a
          board, and that player may be a child. We suggest:
        </p>
        <ul>
          <li>Use a shirt number, a nickname or an initial instead of a full name.</li>
          <li>Do not write health, injury, phone or address details in notes.</li>
          <li>Remember that names travel with your work when you sync or share a file.</li>
          <li>If you work for a club, follow its consent rules. A parent's consent may be needed for player data.</li>
        </ul>
      </Section>
      <Section heading="5. Adverts">
        <p>
          The free version shows a strip on list pages and, now and then, a full-screen advert. You can also choose to watch an
          advert for one more build; it starts only when you tap. Google AdMob shows them. To show and count adverts and to
          prevent abuse, AdMob receives:
        </p>
        <ul>
          <li>your internet (IP) address and a rough location taken from it; we do not ask for location permission</li>
          <li>the advertising ID and similar device identifiers</li>
          <li>app opens and what you do with an advert, such as a tap</li>
          <li>technical details such as speed and crashes</li>
        </ul>
        <p>
          We ask Google for adverts that are <strong>not personalised</strong>. We do not give Google your boards, player names
          or account for advertising. Where consent is required, you are asked before any advert; change your choice under "Ad
          choices" in Profile. You can delete the advertising ID in Android settings. {ADS_EN}
        </p>
      </Section>
      <Section heading="6. Premium">
        <p>
          Google Play takes the payment; we never see your card details. To know whether Premium is valid, our server keeps the
          purchase key Google gives, the state and end date of the plan, and a random number the app made when it was
          installed. If you are signed in, the purchase is linked to your account. If you delete the account, the purchase
          record stays without your account, because the time you paid for goes on working on that phone.
        </p>
        <p>
          Deleting your account or the app does not cancel a Google Play subscription; cancel it in Google Play as well.
        </p>
      </Section>
      <Section heading="7. Deleting, and your rights">
        <ul>
          <li><strong>One item:</strong> "Delete" in the menu of its row.</li>
          <li><strong>Everything on the device:</strong> clear the app's data in Android settings or uninstall the app.</li>
          <li>
            <strong>Your account:</strong> "Account", "Delete the account" in the app, or directly at {DELETE_URL}. This also
            works if you have uninstalled the app. The account and your work on the server are deleted at once.
          </li>
          <li>
            This deletes your whole Primary Arch account, including your data on the website and in RankIt. An article you
            published stays without your name. Boards on your device are not deleted.
          </li>
          <li><strong>A copy of your data:</strong> ask for it in your account settings on primaryarch.net. It arrives by email.</li>
          <li>For corrections, objections and other rights, write to {MAIL}.</li>
        </ul>
      </Section>
      <Section heading="8. Changes">
        <p>
          If what the app does with data changes, we update this text before the change goes live. We also announce
          important changes in the app.
        </p>
      </Section>
    </>
  );
}

function Tr() {
  return (
    <>
      <p>
        Bu politika, Primary Arch'ın iki Android uygulaması için geçerlidir: <strong>Football Nerdy by Primary Arch</strong> ve{" "}
        <strong>Basketball Nerdy by Primary Arch</strong>. Veri sorumlusu: Primary Arch. İletişim: {MAIL}
      </p>
      <Section heading="Kısaca">
        <ul>
          <li>Uygulamayı hesapsız kullanabilirsin. O zaman yazdığın ve çizdiğin hiçbir şey bize gelmez.</li>
          <li>Hesapla giriş yaparsan çalışmaların cihazların arasında aynı kalsın diye sunucumuzda da saklanır.</li>
          <li>Çalışmalarını ve hesabını satmıyoruz, reklam şirketlerine vermiyoruz. Kullanım ölçümü yapmıyoruz.</li>
          <li>Ücretsiz sürümde Google AdMob reklamları var. AdMob cihazın hakkında veri alır; 5. bölüme bak. Premium'da reklam yok.</li>
        </ul>
      </Section>
      <Section heading="1. Hesapsız kullanım">
        <p>Şunlar yalnız cihazında, uygulamanın kendi alanında durur:</p>
        <ul>
          <li>tahtalar: oyuncu numaraları, yazdığın oyuncu ve takım adları, çizimler, adımlar, kaydettiğin hareketler, notlar</li>
          <li>
            takımın: oyuncu adları ve numaraları; Premium'da takvim, yoklama, oyuncu notları ve hedefleri. Hesap açsan da
            bunlar yalnız cihazında ve aldığın yedek dosyasında durur; takımını paylaşırsan 3. bölüme bak
          </li>
          <li>
            kulübün (Premium): ad, renk ve seçtiğin logo. Logo bize gönderilmez; yalnız senin paylaştığın görsel, sayfa ve
            videolarda yer alır
          </li>
          <li>egzersizler, antrenmanlar ve haftalar</li>
          <li>ayarların: dil, görünüş, koşu sınırı</li>
        </ul>
        <p>"Yazarak kur" bölümüne yazdığın mesaj cihazında okunur, internete gönderilmez.</p>
        <p>
          Uygulama konumuna, rehberine, kamerana ve mikrofonuna erişim istemez. "Hareketi kaydet" ekrandaki oyuncuların
          yerini kaydeder; ses ya da görüntü çekmez.
        </p>
        <p>
          <strong>Ne kadar kalır:</strong> sen silene, uygulamanın verilerini temizleyene ya da uygulamayı kaldırana kadar.
          Bizde kopyası olmadığı için geri getiremeyiz. Yedek almak için: menü, "Paylaş ve kaydet", "Her şeyi dosyaya kaydet".
        </p>
      </Section>
      <Section heading="2. Senin paylaştıkların">
        <p>
          Görsel, video, GIF, sayfa, tahta kodu ya da yedek dosyası ancak sen paylaşınca uygulamadan çıkar. Seçtiğin
          uygulama ve kişi içindekileri görür; yedek dosyasında bütün çalışman ve yazdığın adlar vardır. Paylaştıktan sonra
          o dosyayı biz silemeyiz.
        </p>
      </Section>
      <Section heading="3. Hesapla giriş yaparsan">
        <p>Giriş primaryarch.net üzerinde, telefonunun tarayıcısında yapılır. Uygulama şifreni görmez.</p>
        <Table
          head={["Veri", "Neden", "Ne kadar"]}
          rows={[
            ["E-posta adresi, kullanıcı adı", "Hesabı açmak, giriş, şifre yenileme", "Hesap silinene kadar"],
            ["Şifre (yalnız karması; açık hâli saklanmaz). Google ile girersen şifre yoktur", "Giriş", "Hesap silinene kadar"],
            ["Tahtaların, egzersizlerin, antrenmanların, haftaların; içlerindeki oyuncu ve takım adları ve notlar dahil", "Cihazların arasında aynı tutmak", "Sen silene ya da hesap silinene kadar"],
            ["18 yaşında ya da daha büyük olduğuna dair onayın ve zamanı", "Uygulamanın hesap özelliklerini yalnız yetişkinlere açmak", "Hesap silinene kadar"],
            ["Her parçanın kimliği, sürümü ve değişme zamanı", "İki cihazın birbirini ezmesini önlemek", "Parçayla birlikte; silinen parçanın izi için aşağıya bak"],
            ["IP adresi ve istek kayıtları", "Güvenlik, kötüye kullanımı önleme", "Standart sunucu günlüğü"],
          ]}
        />
        <p>
          Giriş anahtarı telefonunun güvenli deposunda tutulur. Bağlantı HTTPS ile şifrelidir. Çalışmaların sunucuda uçtan
          uca şifreli değildir; yetkili kişilerimiz teknik olarak erişebilir. Destek istemen ya da güvenlik ve hukuki zorunluluk
          dışında içeriğine bakmayız.
        </p>
        <p>
          <strong>Google ile giriş:</strong> bir Google hesabı bağlarsan o Google hesabının kimliğini ve e-posta adresini saklarız.
          Google bağlantısını kesersen ikisi de silinir; hesabının kendi e-posta adresi kalır.
        </p>
        <p>
          <strong>Bir tahtayı silersen</strong> içeriği sunucudan hemen kaldırılır. Öbür cihazların da silebilmesi için yalnız
          parçanın kimliği ve silinme zamanı kalır; bu iz en az 90 gün durur, sonra hesabın ilk eşitlenmesinde temizlenir.
        </p>
        <p><strong>Çıkış yaparsan</strong> çalışmaların hem cihazında hem hesabında kalır.</p>
        <p>
          <strong>Kim görür:</strong> hesabındaki veriyi satmayız. Yalnız bizim adımıza çalışan hizmetler işler: barındırma (Railway),
          hesap e-postaları (Brevo), seçersen Google ile giriş (Google).
        </p>
        <p>
          <strong>Takımını paylaşırsan ya da bir takıma katılırsan</strong> (bu özelliğin olduğu sürümlerde; hesap ve 18 yaş
          şartıyla): takma adın, forma numaran, mevkin, hesabın için üretilen rastgele bir kimlik ve hocanın açtığı tahtalar,
          egzersizler, oturumlar, haftalar ve takvim günleri bir sunucumuzda durur. O takımdaki herkes bunları görür. Hocanın
          açtığı tahtaya yazdığı adlar da gider. Oyuncu notları, hedefler, yoklama ve hocanın kadroda oyunculara verdiği adlar
          gönderilmez. Takımdan ayrılınca, hoca seni çıkarınca ya da takımı kapatınca, hesabını silersen de bir gün içinde
          verin silinir; hoca hesabını silerse takımın tamamı kapanır. Bir kişi hakkındaki bildirimler 180 gün saklanır.
        </p>
        <p><strong>Hukuki dayanak:</strong> istediğin hizmeti sunmak ve hizmeti güvende tutmak.</p>
      </Section>
      <Section heading="4. Oyuncu adları ve çocuklar">
        <p>
          Uygulama antrenörler ve yetişkinler içindir, çocuklara yönelik değildir. Ama tahtaya bir oyuncunun adını yazabilirsin
          ve bu kişi çocuk olabilir. Öneriler:
        </p>
        <ul>
          <li>Tam ad yerine forma numarası, takma ad ya da yalnız ilk harf kullan.</li>
          <li>Notlara sağlık, sakatlık, telefon ya da adres bilgisi yazma.</li>
          <li>Hesapla eşitlerken ya da dosya paylaşırken bu adların da gittiğini unutma.</li>
          <li>Kulüpte çalışıyorsan kulübünün izin kurallarına uy. Oyuncu verisi için veli izni gerekebilir.</li>
        </ul>
      </Section>
      <Section heading="5. Reklamlar">
        <p>
          Ücretsiz sürümde liste sayfalarında şerit reklam, seyrek olarak da tam ekran reklam çıkar. İstersen bir kurma hakkı
          için ayrıca reklam izleyebilirsin; bu yalnız sen dokununca başlar. Reklamı Google AdMob gösterir. AdMob, reklam
          göstermek, saymak ve kötüye kullanımı önlemek için şunları alır:
        </p>
        <ul>
          <li>internet adresi (IP) ve ondan çıkan yaklaşık konum; konum izni istemeyiz</li>
          <li>reklam kimliği ve benzeri cihaz kimlikleri</li>
          <li>uygulamanın açılması ve reklamla etkileşim, örneğin dokunma</li>
          <li>uygulamanın hızı ve çökmeleri gibi teknik bilgiler</li>
        </ul>
        <p>
          Google'dan <strong>kişiselleştirilmemiş</strong> reklam isteriz. Tahtalarını, oyuncu adlarını ve hesabını Google'a
          reklam için vermeyiz. İzin gereken ülkelerde reklamdan önce sana sorulur; seçimini Profil'deki "Reklam tercihleri"
          ile değiştirirsin. Reklam kimliğini Android ayarlarından silebilirsin. {ADS_TR}
        </p>
      </Section>
      <Section heading="6. Premium">
        <p>
          Ödemeyi Google Play alır; kart bilgini görmeyiz. Premium'un geçerli olup olmadığını anlamak için sunucumuzda şunlar
          durur: Google'ın verdiği satın alma anahtarı, paketin durumu ve bitiş tarihi, uygulamanın kurulurken ürettiği
          rastgele numara. Hesapla giriş yaptıysan satın alma hesabına bağlanır. Hesabını silersen satın alma kaydı adsız
          kalır, çünkü ödediğin süre o telefonda çalışmaya devam eder.
        </p>
        <p>
          Hesabı ya da uygulamayı silmek Google Play aboneliğini iptal etmez; aboneliği Google Play'den ayrıca iptal et.
        </p>
      </Section>
      <Section heading="7. Silme ve hakların">
        <ul>
          <li><strong>Tek parça:</strong> listede satırın menüsünden "Sil".</li>
          <li><strong>Cihazdaki her şey:</strong> Android ayarlarında uygulamanın verilerini temizle ya da uygulamayı kaldır.</li>
          <li>
            <strong>Hesap:</strong> uygulamada "Hesap", "Hesabı sil" ya da doğrudan {DELETE_URL}. Uygulamayı kaldırmış olsan da
            çalışır. Hesap ve sunucudaki çalışmaların hemen silinir.
          </li>
          <li>
            Bu, bütün Primary Arch hesabını siler: site ve RankIt'teki verin de gider. Yayımlanmış yazın varsa adın olmadan
            kalır. Cihazındaki tahtalar silinmez.
          </li>
          <li><strong>Verinin kopyası:</strong> primaryarch.net'te hesap ayarlarından iste; e-postana gelir.</li>
          <li>Düzeltme, itiraz ve öbür haklar için {MAIL} adresine yaz.</li>
        </ul>
      </Section>
      <Section heading="8. Değişiklikler">
        <p>
          Uygulamanın veriyle yaptığı şey değişirse bu metin, değişiklik yayına girmeden önce güncellenir. Önemli
          değişiklikleri uygulamada da söyleriz.
        </p>
      </Section>
    </>
  );
}

export default function NerdyPrivacy() {
  const { lang } = useLang();
  const tr = lang === "tr";
  const title = tr ? "Football Nerdy ve Basketball Nerdy Gizlilik Politikası" : "Football Nerdy and Basketball Nerdy Privacy Policy";
  return (
    <div className="lg-page" lang={lang}>
      <SEO title={title} description={tr ? "Football Nerdy ve Basketball Nerdy uygulamalarının gizlilik politikası." : "Privacy policy of the Football Nerdy and Basketball Nerdy apps."} path="/nerdy-privacy" noindex />
      <div className="lg-grid lg-solo">
        <article className="lg-article">
          <h1>{title}</h1>
          <span className="lg-date">{tr ? "Yürürlük tarihi: 2 Ocak 2027" : "Effective date: 2 January 2027"}</span>
          {tr ? <Tr /> : <En />}
        </article>
      </div>
    </div>
  );
}
