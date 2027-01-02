# İş Bulucu Radarı

Günlük iş ilanlarını tarayan, ilanları kullanıcı kriterlerine göre puanlayan ve başvuru sürecini takip etmeye yardımcı olan kişisel bir iş arama aracıdır.

## Özellikler

- **Otomatik tarama:** GitHub Actions üzerinden günde üç kez çalışır (Türkiye saatiyle 09:00, 15:00 ve 21:00).
- **Kaynak bazlı tarama tanıları:** Actions günlüğünde her kaynak için bulunan ilan adedi ve kaynak adı yazılır; ilan başlığı, URL veya kişisel veri yazılmaz.
- **Şirket kariyer sayfaları:** ASELSAN, ASELSANNet, HAVELSAN, ROKETSAN, Baykar, TUSAŞ, FNSS ve yapılandırılmış diğer kaynaklar.
- **Remote ilanlar:** Remotive, Jobicy ve Remote OK'un herkese açık JSON akışları taranır; JSON yanıtları UTF-8 olarak çözülür ve açıklamalardaki tanınabilir eski UTF-8/Latin-1 kodlama bozulmaları hem yeni ilanlarda hem mevcut SQLite kayıtlarında güvenli biçimde onarılır. Kaynak adı, orijinal ilan bağlantısı ve bulunan yayın tarihi korunur.
- **ATS API kaynakları:** Lever ve Greenhouse açık JSON panoları taranabilir; Lever için ABD ve Avrupa API host'ları desteklenir.
- **Kayıt türleri:** Gerçek açık pozisyonlar, şirket kariyer portalı bağlantıları ve platform arama kısayolları birbirinden ayrılır. Portal/kısayol kayıtları ilan puanına, e-posta bildirimlerine ve otomatik başvuru kuyruğuna dahil edilmez.
- **İlan puanlama:** Anahtar kelime, hariç tutulan kelime, tercih edilen konum ve ilan kategorisine göre 0–100 arası eşleşme skoru hesaplanır. Coğrafi kapsamı US Only / UK Only gibi bölgeyle sınırlı uzaktan ilanlar genel remote bonusu almaz; kullanıcı ayarlarında açıkça seçilmiş bölgeler dikkate alınır.
- **Mükerrer ilan kontrolü:** Aynı şirket, pozisyon, konum ve çok benzer açıklamaya sahip farklı kaynak ilanları tek kayıtta toplar; alternatif başvuru bağlantılarını korur.
- **E-posta özeti:** Yeni ve henüz e-postası başarıyla gönderilmemiş ilanları HTML raporuyla gönderir.
- **Yerel takip paneli:** İlanları arama, filtreleme ve başvuru durumuna göre takip etme olanağı sağlar.
- **Kayıtlı aramalar:** Şirket, pozisyon/anahtar kelime, şehir ve beceri kriterlerini tarayıcıda saklar; yeni eşleşmeler için uygulama içi bildirim oluşturur. Tarayıcı bildirimi isteğe bağlı ve izin kontrollüdür.
- **Başvuru asistanı:** Playwright ile görünür tarayıcıda standart form alanlarını doldurmayı dener; son gönderim kararı kullanıcıda kalır.
- **GitHub Pages arayüzü:** `index.html` ve `data/jobs.json` ile tarama sonuçlarını gösterir.

## Kurulum

Python 3.11 veya üzeri önerilir.

```bash
git clone https://github.com/halukcansarioz/Job-Finder-Radar.git
cd Job-Finder-Radar
python -m venv .venv
```

Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

macOS / Linux:

```bash
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

## Yerel kullanım

```bash
# Birim testleri
python -m pytest -q

# İlanları tara (e-posta göndermez)
python main.py scan

# İlanları tara ve e-posta özeti gönder
python main.py scan --notify

# Yerel panel
python main.py dashboard

# SMTP bağlantı testi
python main.py test-email
```

Yerel panel varsayılan olarak `http://127.0.0.1:8080` adresinde açılır.

## İlan bağlantılarını doğrulama

Tarama sonrasında ilan bağlantıları otomatik olarak küçük partiler hâlinde kontrol edilir. Yerel olarak elle başlatmak için:

```bash
python main.py verify --limit 25 --timeout 8
```

- HTTP 2xx yanıtları bağlantıyı **açık** olarak işaretler.
- 404/410 ilk görüldüğünde **kapanmış olabilir** olarak işaretlenir. İkinci ayrı kontrolde de 404/410 alınırsa **kapalı** olarak doğrulanır.
- 401/403/429, sunucu hataları ve yönlendirme/doğrulama sorunları kapanma kararı oluşturmaz; kontrol edilen yanıt **kontrol edilemedi** etiketi ve varsa HTTP koduyla gösterilir.
- Zaman aşımı ve bağlantı/DNS hataları **erişim sorunu** olarak görünür; bunlar da kapalı ilan anlamına gelmez.
- Kontroller 24 saatten eski veya henüz kontrol edilmemiş kayıtları sırayla ele alır. Her otomatik çalıştırma en fazla 15 ilanı kontrol eder.
- Sonuçlar ilan kartında ve yerel panelde gösterilir. Bağlantı durumu, kullanıcının başvuru aşamasından (başvuruldu, mülakat, teklif vb.) bağımsızdır.
- İlanlar yeniden taramada kaynakta tekrar görülürse önceki kapanma şüphesi sıfırlanır ve kayıt yeniden kontrol kuyruğuna alınır.

Kontrol, yalnızca HTTP/HTTPS ve herkese açık adreslere yönelir; yerel/özel ağ adresleri ve desteklenmeyen portlar reddedilir. GET yedeği gerekiyorsa yanıt gövdesi akış olarak açılır ve indirilmez.

## Farklı kaynaklardaki mükerrer ilanlar

Tarama sırasında aynı pozisyon birden fazla kariyer sayfasında veya iş platformunda bulunduğunda sistem, gereksiz tekrar kayıtlarını azaltmak için temkinli bir eşleştirme uygular:

- Şirket adı (yaygın şirket türü ekleri normalize edilir), pozisyon başlığı ve konum aynı olmalıdır.
- Açıklamalar da yüksek oranda benzemelidir. Açıklama eksikse veya farklıysa ilanlar otomatik birleştirilmez.
- Eşleşen kayıt tek ilan olarak tutulur; her kaynağın URL'si ve ilk/son görülme zamanı ayrı saklanır. İlan kartında alternatif kaynak bağlantıları gösterilir.
- SQLite veritabanı eski sürümlerden otomatik olarak güncellenir ve mevcut ilanların ana kaynak bağlantısı geriye dönük kaydedilir.
- Bu kontrol yeni taramalarda uygulanır; eski veritabanındaki farklı kayıtlar otomatik olarak silinmez veya topluca birleştirilmez.

Amaç, aynı başlıkla açılmış farklı şehir veya farklı gereksinimli pozisyonları kaybetmemektir. Bu nedenle sistem yüksek doğruluk için daha katı eşleşmeyi tercih eder; benzer ama aynı olduğu kanıtlanmayan ilanları ayrı bırakır.

## Kayıtlı aramalar ve yeni eşleşmeler

İlan Radarı sekmesindeki **Kayıtlı aramalar ve yeni eşleşmeler** alanında arama oluşturabilirsiniz. Arama adı zorunludur; şirket, pozisyon/anahtar kelime, şehir ve beceri alanlarından en az biri doldurulmalıdır.

- Doldurulan farklı alanlar birlikte uygulanır (AND); aynı alana virgülle yazılan kelimelerden herhangi biri eşleşebilir (OR).
- Arama kaydedildiğinde mevcut ilanlar başlangıç listesi kabul edilir; geçmiş ilanlar için bildirim oluşturulmaz.
- Yeni ilanlar, `data/jobs.json` akışı sayfa açıldığında eşitlendiğinde eşleştirilir. Yeni eşleşmeler uygulama içinde kalıcı bildirim oluşturur; yeni akışı kontrol etmek için sayfayı yenileyin.
- **Tarayıcı bildirimi aç** düğmesi yalnızca o kayıtlı arama için tarayıcı izni ister. Sayfa kapalıyken arka plan push bildirimi gönderilmez.
- Kriterler, bilinen ilan kimlikleri ve bildirimler bu tarayıcının `localStorage` alanında kalır; sunucuya veya e-postaya gönderilmez.
- Aramalar duraklatılabilir, yeniden etkinleştirilebilir veya silinebilir. Duraklatılmış arama, bu sırada gelen eşleşmeleri sessizce başlangıç listesine alır; yeniden etkinleştirildiğinde eski ilanlar için toplu/gecikmiş bildirim oluşturmaz.

## E-posta ayarları

`.env` dosyasına SMTP bilgilerini girin. Gmail kullanıyorsanız hesabınızda iki adımlı doğrulamayı açıp Google Uygulama Şifresi oluşturun.

```dotenv
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=ornek@gmail.com
SMTP_PASSWORD=uygulama_sifresi
EMAIL_TO=bildirimlerin_gidecegi_adres@gmail.com
EMAIL_FROM_NAME=İş Bulucu Radarı
LIVE_SCAN=1
```

GitHub Actions için aynı değerleri **Settings → Secrets and variables → Actions** bölümünden repository secret olarak ekleyin: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` ve `EMAIL_TO`.

## CV'ye uyan ilanları e-postayla alma

CV'nizi açın, tüm metni seçip kopyalayın ve aynı yerden `CV_TEXT` adlı secret'a yapıştırın (en fazla 48 KB).
Beceriler her taramada bu metinden çıkarılır; CV değişince secret'ı güncelleyin.

İsteğe bağlı: `CV_NAME` (ön yazı imzası), `CV_SKILLS` (tanınmayan ek beceriler, virgülle).

E-postaya yalnızca uyan ilanlar, hazır ön yazı ve başvuru bağlantısıyla gelir.
Bu bilgiler dosyalara veya loga yazılmaz. CV dosyasını depoya koymayın. Başvuruyu siz gönderirsiniz.

## Ayarlar ve yeni kaynak ekleme

- Anahtar kelimeler, hariç tutulan kelimeler, tercih edilen şehirler ve minimum puan `config.yaml` dosyasından yönetilir.
- Şirket kariyer sayfaları `sources.defense_companies` altında tanımlanır. Her kaynağa `category: "savunma"` veya `category: "genel"` ekleyerek sektörünü belirtin; alan eksikse ilan güvenli varsayılan olarak genel sınıflanır. Savunma bonusu ve minimum puan istisnası yalnızca açıkça savunma olarak etiketlenen kaynaklara uygulanır.
- Uzaktan iş API'si `sources.remote_apis` altında açılıp kapatılabilir.
- Lever ve Greenhouse panoları `sources.ats_boards.lever` ve `sources.ats_boards.greenhouse` altında tanımlanır. Lever için `name` ve `slug`; Greenhouse için `name` ve `board_token` alanları gerekir. Lever Avrupa panosu için isteğe bağlı `region: "eu"` ekleyin. Slug/token değerlerini resmi kariyer sayfasından doğrulayın.
- Yeni bir özel scraper, `src/scrapers/base.py` sınıfından türetilerek `src/scrapers/` altına eklenebilir.

## Gizlilik ve veri saklama

- `.env`, `applicant_profile.json` ve `browser_profile/` yerel kalır; repoya eklenmemelidir.
- GitHub Pages'e yayımlanan `data/jobs.json` yalnızca ilan bilgilerini içerir. Başvuru durumu, kişisel notlar ve e-posta gönderim işaretleri dışa aktarılmaz.
- Otomatik tarama veritabanı GitHub Actions cache ile saklanır. Cache anahtarı `job-db-v3-` öneki kullanır; iş akışı cache geri yükleme sonucunu ve SQLite bütünlük/tablo/sütun şemasını tarama öncesi ve sonrası doğrular. Loglarda ilan başlığı, şirket, URL veya kişisel notlar yazılmaz; yalnızca bütünlük ve toplam satır sayıları gösterilir. İlk cache kaydı 31.12.2026 tarihli manuel taramada oluşturuldu; ikinci bir ana dal çalıştırmasında `Actions cache bulundu:` mesajı görülmeden takipli `data/jobs.db` dosyası silinmemelidir. Manuel **workflow_dispatch** çalıştırmasında e-posta bildirimi varsayılan olarak kapalıdır; ilk cache oluşturma/doğrulama için GitHub Actions ekranından `Günlük İş İlanı Tarayıcı (3x/Gün)` iş akışını e-posta seçeneğini kapalı bırakarak çalıştırabilirsiniz. Zamanlanmış taramalarda mevcut e-posta davranışı korunur.
- Depo herkese açık olduğundan, daha önce commit edilmiş veritabanı dosyasının eski Git geçmişinde de bulunabileceğini unutmayın. Geçmişten tamamen kaldırma gerekiyorsa ayrıca geçmiş temizliği yapılmalıdır.

## Otomatik başvuru güvenliği

Başvuru asistanı şifre istemez ve son **Başvuruyu Gönder** adımına otomatik tıklamaz. Başvuru gönderilmeden önce form alanlarını, ek soruları ve yüklenecek CV'yi kontrol edin. Playwright bileşeni isteğe bağlıdır:

```bash
pip install -r requirements-assistant.txt
playwright install chromium
```

Kendi profilinizi kullanmak için `applicant_profile.example.json` dosyasını `applicant_profile.json` olarak kopyalayıp bilgilerinizi girin.

## Profil bazlı ilan eşleştirme

Aday becerilerine göre yerel veritabanındaki ilanları sıralamak için:

1. `applicant_profile.example.json` dosyasını `applicant_profile.json` adıyla kopyalayın.
2. `skills` alanını kendi becerilerinizle güncelleyin. Birden fazla beceriyi virgülle ayırabilirsiniz.
3. İlanları taradıktan sonra şu komutu çalıştırın:

```bash
python main.py recommend --limit 20
```

İsteğe bağlı parametreler:

```bash
python main.py recommend --profile applicant_profile.json --min-match 25 --limit 10
```

Eşleştirici; başlıkta bulunan becerilere açıklamada bulunanlardan daha fazla ağırlık verir, Türkçe karakterleri normalize eder ve eşleşen becerileri ayrı ayrı gösterir. Bu yöntem açıklanabilir anahtar kelime eşleştirmesidir; semantik yapay zekâ değerlendirmesi veya işe alınma olasılığı tahmini değildir. Profil dosyası yerel kalır ve Git'e eklenmez.

## Gerçek AI kariyer asistanını çalıştırma

AI entegrasyonu, API anahtarını tarayıcıya veya GitHub deposuna koymamak için **yerel servis** olarak çalışır. Servis yalnızca `127.0.0.1` üzerinde dinler ve aynı zamanda web arayüzünü sunar.

1. OpenAI Platform üzerinden bir API anahtarı oluşturun ve API kullanım/billing ayarlarını kontrol edin.
2. `.env.example` dosyasını `.env` olarak kopyalayın.
3. Yerel `.env` dosyasındaki `OPENAI_API_KEY` alanına kendi anahtarınızı girin. Anahtarı GitHub'a, HTML'e veya ekran görüntülerine eklemeyin.
4. `OPENAI_MODEL` varsayılanı `gpt-6-luna`'dır; hesabınızda erişiminiz olan başka bir Responses API modelini yazabilirsiniz.
5. Bağımlılıkları kurup servisi başlatın:

```bash
pip install -r requirements.txt
python ai_server.py
```

6. Tarayıcıda `http://127.0.0.1:8765` adresini açın. GitHub Pages'te kullandığınız profil bilgileri bu adresin tarayıcı depolamasında ayrı tutulur; ad, e-posta ve telefon alanlarını yeniden doldurmanız gerekebilir. İlan kartında **Ön Yazı → AI Kariyer Asistanı** alanına gelin; paylaşım onay kutusunu işaretleyip analizi başlatın.

### Aday profilini yedekleme ve taşıma

Ayarlar sekmesindeki **Profili JSON İndir** ve **Profil Yedeği Yükle** düğmeleri, GitHub Pages ve localhost gibi farklı adreslerdeki tarayıcı profillerini taşımak için kullanılabilir. Önce eski adresteki profili dışa aktarın, yeni adreste dosyayı içe aktarın. Yedek yalnızca aday profil alanlarını içerir; ilanları, API anahtarını, CV dosyasını veya başvuru geçmişini taşımaz. İçe aktarma mevcut profil alanlarını onayınızla değiştirir. Dosya ad, e-posta ve telefon içeriyorsa onu özel saklayın ve Git'e eklemeyin.

## GitHub Actions otomasyon görünümü

Ayarlar sekmesindeki otomasyon paneli, herkese açık GitHub Actions API'sinden ilan tarama workflow'u ve test workflow'unun son çalıştırmasını ayrı ayrı okur. Durum, çalıştırma zamanı Türkiye saatine göre, tetikleme türü ve çalıştırma numarasıyla gösterilir. **Durumu Yenile** düğmesi iki workflow'u yeniden sorgular. API erişilemezse panel başarılıymış gibi bir durum üretmez; erişim sorununu açıkça gösterir. Manuel çalıştırma ve ayrıntılı geçmiş için Actions sayfasına bağlantı verir.

## Tam uygulama yedekleme ve geri yükleme

Ayarlar sekmesindeki **Tam Yedek İndir** ve **Yedekten Geri Yükle** işlevleri, tarayıcılar/cihazlar arasında başvuru verilerini taşımak ve yerel verilerin kaybolmasına karşı korumak için tasarlanmıştır. Sürümlü JSON yedeği ilanları, notları, başvuru geçmişini, takip tarihlerini, eşleşme ayarlarını, aday profilini, hazırlık listesini, şirket başvuru işaretlerini, favori/gizlenen ilan listelerini, kayıtlı aramaları, bildirimleri ve farklı kaynaklardaki alternatif başvuru bağlantılarını içerir.

- Dışa aktarma yalnızca izin verilen alanları alır. API anahtarı, CV dosyası ve CV ham metni yedeğe eklenmez.
- Favori ve gizlenen ilan işaretleri de dışa aktarılır; eski tam yedeklerde bu alan yoksa mevcut tarayıcıdaki işaretler korunur.
- İçe aktarma öncesinde JSON biçimi, 8 MB dosya sınırı, ilan kimlikleri, durumlar, tarihler, bağlantı protokolleri ve alan uzunlukları doğrulanır.
- Yalnızca HTTP/HTTPS bağlantıları kabul edilir. javascript: benzeri adresler, yinelenen kimlikler ve bozuk tarih alanları reddedilir.
- Geri yükleme öncesinde mevcut verilerin değişeceği açıklanır ve kullanıcı onayı istenir. Tarayıcı depolamasına yazma başarısız olursa eski değerler geri yüklenmeye çalışılır.
- Eski { jobs, config } JSON yedekleri de desteklenir. Bu biçimde profil, hazırlık listesi, şirket işaretleri, kayıtlı aramalar ve bildirimler korunur.
- Daha önceki tam yedek sürümünde kayıtlı arama/bildirim alanları yoksa mevcut tarayıcıdaki bu veriler korunur.

**Gizlilik:** Tam yedek ad, e-posta, telefon, kişisel notlar ve başvuru geçmişi içerebilir. Dosyayı GitHub'a, herkese açık bir kanala veya paylaşılan klasöre yüklemeyin. Yedek yerel olarak oluşturulur; uygulamanın sunucusuna gönderilmez. Yalnızca kendi güvendiğiniz cihazlarda saklayın.

### AI'ya hangi bilgiler gönderilir?

Yalnızca analiz isteğini açıkça başlattığınızda, seçili ilanın başlığı/şirketi/konumu/açıklaması ile profil becerileri/eğitimi ve isteğe bağlı kısa deneyim-proje özeti OpenAI Responses API'ye gönderilir. Ad, e-posta, telefon, ilan URL'si veya CV dosyasının kendisi ayrı alanlar olarak isteğe dahil edilmez. Buna ek olarak modele giden tüm serbest metin alanlarındaki e-posta, telefon ve URL biçimleri gönderimden önce maskelenir; otomatik maskeleme her kimlik bilgisini yakalayamayabileceği için bu alanlara kişisel bilgi yazmayın.

API anahtarı `.env` içinde kalır; sunucu sadece `127.0.0.1` adresine bağlanır. Servis beklenen localhost Host/Origin değerlerini doğrular ve POST gövdelerini, Content-Length başlığı bulunmasa dahi, en fazla 16 KB ile sınırlar. API isteği `store: false` kullanır, fakat bu ayar OpenAI'nin geçerli servis/veri politikalarını veya olası güvenlik/abuse kayıtlarını ortadan kaldırdığı anlamına gelmez. OpenAI'nin güncel [API veri politikalarını](https://platform.openai.com/docs/guides/your-data) inceleyin. AI'ya veri gönderimi için her analizde ayrıca onay istenir. Servis, aynı cihaz/IP için 10 dakikada en fazla 5 istek kabul eder. Sonuçlar uygulama veritabanına veya localStorage'a kaydedilmez.

Bu entegrasyon bir API kullanım ücreti doğurabilir; ChatGPT aboneliği API kredisi yerine geçmez. AI değerlendirmesi işe alım kararı ya da başarı garantisi değildir. Ön yazıyı göndermeden önce mutlaka doğrulayın.

**Not:** GitHub Pages yalnızca statik dosya barındırır ve gizli API anahtarı tutamaz. AI özellikleri için bu repodaki yerel sunucuyu çalıştırıp arayüzü yukarıdaki localhost adresinden açın. Yerel sunucu kapalıysa AI butonu çalışmaz.

## İlan bazlı başvuru asistanı

İlan kartındaki **Ön Yazı** düğmesi, başlık ve açıklamada tanınan teknik gereksinimleri aday profilindeki becerilerle karşılaştırır. Pencere; eşleşen becerileri, profilde doğrulanamayan gereksinimleri ve beceri kapsam oranını gösterir. Eksik görünen beceriler hazırlık listesine eklenebilir. Türkçe ve İngilizce ön yazı taslağı üretilir ve kullanıcı tarafından düzenlenebilir.

Bu özellik şu an harici bir LLM/AI servisi kullanmaz. Katalog tabanlı, deterministik bir karşılaştırmadır; ilan metninde olmayan gereksinimleri tahmin etmez ve adayın deneyimi hakkında profilinde bulunmayan iddialar üretmemek üzere tasarlanmıştır. Beceri kapsam yüzdesi işe alınma olasılığı değildir. Taslak gönderilmeden önce aday tarafından kontrol edilmelidir.

## Başvuru geçmişi ve mülakat takibi

İlan kartındaki **Geçmiş** düğmesi her başvuru için tarihli bir zaman çizelgesi açar. Genel not, başvuru gönderimi, mülakat, teknik görüşme, İK görüşmesi, iş teklifi, teklif kabulü ve olumsuz sonuç ayrı kayıtlar olarak eklenebilir. Kayıtlara görüşme ve geri bildirim notları yazılabilir.

Başvuru, mülakat ve teklif tarihleri ilan kartında gösterilir; teklif ve kabul Kanban'da ayrı aşamalardır. Durum açılır menüsünden yapılan başvuru/mülakat/teklif/kabul/red değişiklikleri de otomatik olarak zaman çizelgesine kaydedilir. Kanban özeti süreç aşamalarını sayar; CSV dışa aktarımı başvuru, mülakat, teklif tarihleri ile sonuç notunu ve geçmiş kaydını içerir.

Zaman çizelgesi kayıtları ilanlarla aynı şekilde yalnızca mevcut tarayıcının `localStorage` alanında tutulur. Bir ilan için en fazla son 100 geçmiş kaydı saklanır. Eski kaydı olmayan ilanlar geriye dönük sahte kayıtla doldurulmaz.

## Başvuru takip tarihleri ve takvim

İlan kartında veya Kanban sütununda **Takip tarihi** düğmesiyle her ilan için ayrı bir geri dönüş kontrolü, mülakat hazırlığı ya da yeniden iletişim tarihi belirlenebilir. Başvuru takibi ekranı gecikenleri, bugün yapılacakları, önümüzdeki 7 günü ve daha ileri tarihleri ayrı sayar; ilk 8 yakın takip kaydını gösterir. İlan Radarı'nda geciken, bugün yapılacak ve 7 gün içindeki takipleri tek tıkla filtreleyebilirsiniz. Tarihler CSV dışa aktarımına da eklenir.

Kartın takvim düğmesi, kayıtlı takip tarihini tüm gün süren bir `.ics` etkinliği olarak indirir. Henüz tarih belirlenmemişse ertesi gün kullanılır. Takip tarihleri uygulamanın diğer başvuru bilgileri gibi yalnızca bu tarayıcının `localStorage` alanında saklanır. Uygulama kapalıyken kendiliğinden bildirim göndermez; indirilen takvim etkinliğini kullandığınız takvim uygulamasına ekleyebilirsiniz.

## CV'den beceri çıkarımı

Ayarlar sekmesindeki **CV'den Beceri Çıkar** alanı PDF ve DOCX dosyalarını tarayıcıda işler. PDF metin çıkarımı PDF.js, DOCX metin çıkarımı Mammoth.js kullanır. Tanınan teknik beceriler seçilebilir liste olarak gösterilir; kullanıcı seçtiklerini profil becerilerine ekleyip kaydeder. Bulunan e-posta adresi, profil e-posta alanı boşsa öneri olarak doldurulur.

- CV dosyasının içeriği backend'e veya GitHub'a gönderilmez.
- CV'nin ham metni ve dosyası uygulama tarafından `localStorage` içine kaydedilmez.
- En fazla 10 MB dosya ve PDF için ilk 50 sayfa işlenir.
- Görüntü tabanlı/taranmış PDF'ler için OCR bu sürümde yoktur; metin katmanı bulunmayan belgeler manuel doldurulmalıdır.
- Beceri çıkarımı bilinen beceri adları üzerinde anahtar kelime taramasıdır; CV'nin tamamını semantik olarak değerlendiren bir AI modeli değildir.

## Testler

Her push ve pull request'te `.github/workflows/tests.yml` Python testlerini çalıştırır. Tarama iş akışı da canlı taramadan önce aynı testleri çalıştırır.

## Yerel yarı otomatik başvuru asistanı

`auto_apply_assistant.py` ilan sayfalarını görünür tarayıcıda açar; varsayılan olarak hiçbir kişisel profil alanını doldurmaz ve CV yüklemez. Ayrıca başvuru gönderme işlemini otomatik yapmaz.

```bash
python auto_apply_assistant.py --limit 5 --min-score 40
```

- Otomatik form doldurma için `--allow-autofill` ekleyin. Her ilan sitesinde ad, e-posta, telefon ve ön yazı alanlarını doldurmadan önce ayrı onay istenir.
- CV dosyası yüklemek için ayrıca `--allow-cv-upload` ekleyin. CV'nin her işveren/ATS sitesine gönderilmesi için ayrıca onay istenir.
- Varsayılan tarayıcı oturumu geçicidir ve mevcut tarayıcı çerezlerini kullanmaz. `--reuse-browser-profile` yalnızca özellikle güvendiğiniz başvuru sitelerinde mevcut oturumları kullanmak istediğinizde tercih edilmelidir.
- İlk URL ile tarayıcının ağ istekleri HTTP/HTTPS, standart port ve genel IP kontrollerinden geçirilir; localhost ve özel ağ hedefleri engellenir. Tarayıcı DNS çözümlemesi ayrı yapıldığı için bu kontrol mutlak DNS-rebinding koruması değildir.
- Başvuru durumu varsayılan olarak değişmez. `basvuruldu` yalnızca kullanıcı başvuruyu gerçekten gönderdikten sonra `a` seçerse kaydedilir. `Enter` mevcut durumu korur; `s` yalnızca incelendi olarak işaretler.
- Durum güncellemesi mevcut kişisel notları silmez.

## Şirket Dizini

"Platform Arama" sekmesinde her sektörden kariyer sayfaları (`data/companies.json`) ve profil becerilerine göre
hazır LinkedIn, Kariyer.net, Indeed ve Youthall aramaları bulunur. Yeni şirket eklemek için dosyaya
`name`, `sector`, `city`, `url` alanlarını (varsa `email`) yazın. Başvurular otomatik gönderilmez.

## Uzaktan iş ilanı kaynakları

Tarayıcı, yapılandırmadan açılıp kapatılabilen üç herkese açık JSON kaynağını kullanır:

- **Remotive:** Yazılım geliştirme kategorisindeki ilanları alır.
- **Jobicy:** API anahtarı gerektirmeyen `https://jobicy.com/api/jobs` akışını kullanır. Varsayılan `geo=anywhere,europe` filtresi dünyanın her yerinden başvurulabilen ve Avrupa uygunluklu ilanları hedefler. Bu akış son 7 günde yayımlanan ilanları içerir; kaynak üç saatlik yayın gecikmesi uygular.
- **Remote OK:** API anahtarı gerektirmeyen `https://remoteok.com/api` JSON akışını kullanır. Varsayılan etiketler `programming` ve `devops`'tur.

Her kaynak ayrı `source` değeriyle gösterilir ve ilanın orijinal kaynak sayfasına bağlantı korunur. Remote OK'un kullanım koşullarındaki atıf gereği, arayüzde ve raporlarda kaynak adı **Remote OK** olarak belirtilir ve kayıt bağlantısı Remote OK ilanına gider. Jobicy kayıtları da Jobicy kaynak adı ve bağlantısıyla gösterilir. API yanıtlarındaki HTML açıklamalar düz metne çevrilir; eksik başlık/şirket/HTTP(S) bağlantısı olan kayıtlar atlanır.

Kaynakları `config.yaml` içindeki `sources.remote_apis` bölümünden yönetebilirsiniz: `remotive_enabled`, `jobicy_enabled`, `remoteok_enabled` anahtarları ilgili kaynağı kapatır. `jobicy_limit` ve `remoteok_limit` her taramadaki üst sınırı, `jobicy_geo` ve `remoteok_tags` ise kaynak filtrelerini belirler. Kaynak hatası diğer tarayıcıları durdurmaz; hata tarama uyarılarına eklenir.

Not: Bu kaynakların tamamı uzaktan çalışma ilanı sunar; her ilanın Türkiye'den başvuruya açık olduğu anlamına gelmez. İlanın ülke/çalışma izni koşullarını başvuru sayfasında kontrol edin.

## Özel bulut yedekleme (Supabase)

İsteğe bağlı bulut yedekleme için kendi Supabase projeniz gerekir; uygulama sizin adınıza veritabanı sağlamaz.

1. Supabase SQL Editor'de [supabase/migrations/20270102_create_application_backups.sql](supabase/migrations/20270102_create_application_backups.sql) dosyasını çalıştırın.
2. Authentication'da Email sağlayıcısını etkinleştirin ve URL Configuration / Redirect URLs listesine tam GitHub Pages URL'nizi ekleyin (ör. `https://<kullanici>.github.io/Job-Finder-Radar/`).
3. Project Settings / API ekranından Project URL ve **publishable key** (eski projelerde public `anon` key) alın.
4. Uygulamada Ayarlar → Aday Profili bölümüne bu değerleri girip **Bağlantıyı Kaydet** düğmesine basın. `service_role` veya `sb_secret_` anahtarını tarayıcıya asla girmeyin.
5. E-posta bağlantısıyla giriş yapın. Açık rızayı işaretledikten sonra **Buluta Yedekle** veya **Buluttan Geri Yükle** düğmesine basın.

Yedek; aday profili, ilanlar, başvuru notları/geçmişi, takip tarihleri, kayıtlı aramalar ve hazırlık listesini içerebilir. Otomatik aktarım yapılmaz. Geri yükleme, onaydan sonra yerel kayıtları yedekteki verilerle değiştirir. RLS politikaları her hesap için yalnızca `auth.uid()` satırına erişim sağlar. Tarayıcıdaki publishable/anon anahtarı gizli değildir; veri erişimini veritabanındaki Row Level Security politikaları sınırlar. Yedekler sizin Supabase projenizde tutulur ve o projenin saklama/gizlilik ayarlarına tabidir.

Supabase projesi, migration, e-posta sağlayıcısı ve redirect URL ayarı tamamlanmadan bulut işlemleri çalışmaz.

## Türkiye'den başvuru konum kontrolü

İlan kartları, kaynakların verdiği konum bilgisini kullanarak Türkiye'den başvuru açısından üç ayrı sinyal gösterir:

- **Konum: Türkiye / worldwide** — konum alanında Türkiye, Türkiye'deki bir şehir veya açıkça worldwide/anywhere/global ifadesi bulunur.
- **Türkiye konum kısıtı** — kaynak konum alanı belirli başka bir ülke ya da US/UK/EU/EEA/North America only gibi açık bir bölgeyle sınırlıdır.
- **Ülke koşulunu doğrula** — Europe, EMEA, Asia veya yalnızca Remote gibi ifadeler Türkiye'nin kapsamda olduğunu kanıtlamaz. Açıklamada ülkeye özgü çalışma hakkı/izni şartı veya vize sponsorluğu sunulmadığına dair sinyal varsa da ilan bu grupta kalır; sistem kullanıcının gerçek çalışma izni durumunu varsaymaz.

Radar filtresinden bu durumlar ayrı ayrı seçilebilir. Bu gösterge iş/oturum izni kararı değildir ve başvuru garantisi vermez. Özellikle çalışma izni, sponsorlu vize, ikamet ve işverenin ülke politikası her ilanın kendi başvuru sayfasında kontrol edilmelidir. Açıkça belirtilmeyen koşullar otomatik olarak uygun kabul edilmez.

Açık konum kısıtları (ör. Remote - United States, US Only veya "must be based in Germany") **Türkiye konum kısıtı** olarak işaretlenir. Açıklama içindeki `Location: India-Remote` gibi açıkça etiketlenmiş konum alanları da dikkate alınır; sıradan şirket/ülke anmaları konum kısıtı sayılmaz. "Authorized/eligible/right to work in [country]", "visa sponsorship is not available", "we don't sponsor visas" ve benzeri çalışma hakkı/sponsorluk koşulları ise otomatik hukuki sonuç üretmez; **Ülke koşulunu doğrula** durumuna alınır. Böylece coğrafi kısıt, işverenin sponsor politikası ve adayın kişisel çalışma izni birbirine karıştırılmaz.

## Vize sponsorluğu ve çalışma izni sinyalleri

İlan kartları, ilan başlığı/açıklaması içindeki açık ifadeleri tarayarak vize ve çalışma izni durumunu ayrı bir rozetle gösterir:

- **Vize sponsorluğu belirtilmiş:** İşverenin vize/çalışma izni sponsorluğu veya desteği sunduğunu belirten açık ifade bulunur.
- **Vize sponsorluğu sunulmuyor:** İşverenin sponsor olmadığını belirten açık ifade bulunur.
- **Mevcut çalışma izni şartı:** Adayın önceden çalışma hakkına/iznine sahip olması istendiği yazılıdır; bu, işverenin sponsor olmadığını tek başına kanıtlamaz.
- **Vize koşulunu doğrula:** Metin birbiriyle çelişen sinyaller içerir.
- **Vize koşulu belirtilmemiş:** Metinde açık bir sinyal bulunmaz; bu, sponsorluğun olmadığı anlamına gelmez.

Radar filtresinde bu sınıflar ayrı ayrı seçilebilir. **Türkiye + Vize + Profil Uyumu** sıralaması önce Türkiye konum sinyalini, sonra vize/izin sinyalini, ardından kayıtlı profil uyumunu ve ilan puanını dikkate alır. Var olan ilan puanı veya profil uyumu yüzdesi değiştirilmez.

**Öncelikli doğrulama (60+)** hızlı filtresi, eşleşme puanı en az 60 olan gerçek ilanlardan Türkiye konum kapsamı belirsiz (verify) veya vize/çalışma izni bilgisi bilinmeyen/doğrulanması gereken kayıtları listeler. Açıkça Türkiye dışı konumla sınırlandırılmış ilanlar bu listeye alınmaz. Kart üzerinde ayrıca “Öncelikli doğrulama” rozeti gösterilir. Bu görünüm, başvuru uygunluğu kararı değil; resmi ilan sayfasından koşulları kontrol etmek için bir öncelik sırasıdır.

Bu özellik anahtar ifade tabanlı bir ön elemedir; işverenin güncel politikasını, kişinin hukuki çalışma hakkını veya sponsorluğun gerçekten sağlanacağını doğrulamaz. Otomatik olarak hiçbir vize/izin kararı verilmez. Başvurmadan önce ilanın resmi başvuru sayfasındaki koşulları kontrol edin.



### Başvuru önerileri ve sonraki adım kuyruğu

İlan kartları; başvuru geçmişini, takip tarihini, Türkiye'den çalışma kapsamı sinyallerini, vize/çalışma izni sınıflandırmasını ve son otomatik bağlantı kontrolünü birlikte değerlendirerek **önerilen sonraki adımı** gösterir. **Başvuru önerileri** hızlı filtresi; takip tarihi geciken/bugün gelen kayıtları, bağlantı sorunu olan ilanları, konum veya çalışma izni bilgisi doğrulanması gerekenleri ve başvuru takibi için tarih belirlenmesi gereken kayıtları önceliklendirir. Sıralama; aciliyet, takip tarihi ve eşleşme puanını kullanır.

Bu liste otomatik başvuru yapmaz ve işe alınma olasılığı tahmini değildir. Kaynak URL'si bir ilan/kaynak bağlantısıdır; her kaynak bağlantısı işverenin resmi başvuru sayfası olarak doğrulanmış sayılmaz. Kapanmış veya erişilemeyen bağlantılar, ilan kesin olarak kapandı anlamına gelmeyebilir. Vize, çalışma izni ve Türkiye'den çalışma koşulları yalnızca ön eleme sinyalleridir; başvuru öncesinde işverenin güncel ilan koşullarını doğrulayın.

### İlan açıklamalarının kapsamı

Remotive, Jobicy ve Remote OK kaynaklarından gelen ilanlarda mümkün olduğunda tam açıklamanın temizlenmiş ilk 5.000 karakteri saklanır (özet alanı en fazla 6.000 karakter). Jobicy kaynağında tam açıklama varsa kısa alıntı yerine tam açıklama tercih edilir. Böylece vize sponsorluğu, çalışma izni ve ülke koşulları gibi ilanın ilerleyen kısımlarında yer alan ifadelerin kaybolma olasılığı azaltılır. Kaynağın kendisi açıklamayı eksik veriyorsa uygulama eksik metni tamamladığını iddia etmez.

## İlan filtreleri

Şehir, şirket, düzey, çalışma şekli ve eklenme tarihine göre filtreleme; favoriler ve "İlgilenmiyorum".
Düzey ve çalışma şekli ilan metninden tahmin edilir. Seçimler yalnızca o tarayıcıda saklanır.
