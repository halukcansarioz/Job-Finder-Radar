# İş Bulucu Radarı

GitHub Actions üzerinde günde 3 kez (TSİ 09:00, 15:00, 21:00) çalışır, yeni ilanları e-postayla gönderir.
GitHub zamanlanmış işleri gecikmeli başlatabilir.

## Neyi nasıl takip ediyor?

| Kaynak | Yöntem |
|---|---|
| TUSAŞ, ROKETSAN, Baykar, HAVELSAN programları | Kariyer sayfası taranır |
| ASELSAN, HAVELSAN, STM, TÜBİTAK, MKE, FNSS | Alım haberleri (Google Haberler) |
| Diğer şirketler (liste: `config.yaml`) | Taranamıyor; e-postada doğrudan bağlantı |
| LinkedIn, Kariyer.net, Indeed, Youthall | E-postada hazır arama bağlantısı |
| Remotive | API |

Başvuruyu siz gönderirsiniz; uygulama sizin adınıza form doldurmaz.

## Web uygulaması

https://halukcansarioz.github.io/is-bulucu/

CV yükleyin (PDF, DOCX, TXT), eşleşen ilanları sırayla açıp başvurun, ön yazı hazırlayın.
CV tarayıcıdan dışarı çıkmaz. Başvuru kayıtları yalnızca o tarayıcıda tutulur.
Şirketler sekmesinde her sektörden kariyer sayfaları ve CV becerilerine göre platform aramaları vardır.
Beceri listesi `web/match.js`, şirket listesi `config.yaml` içindedir.

## E-posta kurulumu (zorunlu)

Repo → **Settings → Secrets and variables → Actions → New repository secret**:

| Ad | Değer |
|---|---|
| `SMTP_HOST` | `smtp.gmail.com` |
| `SMTP_USER` | Gmail adresiniz |
| `SMTP_PASSWORD` | Google [Uygulama Şifresi](https://myaccount.google.com/apppasswords) (normal şifre değil) |
| `EMAIL_TO` | Bildirimlerin geleceği adres |

Sonra **Actions → Günlük İş İlanı Tarayıcı → Run workflow**. E-posta gönderilemezse çalışma kırmızı görünür.

## Geliştirme

- Anahtar kelime, şehir, şirket: `config.yaml`
- Yerelde: `pip install -r requirements.txt`, `pytest -q`, `python main.py scan`, `python main.py dashboard`
- Repo herkese açık: `data/` altındaki ilan kayıtları da görünür.
