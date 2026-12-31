# İş Bulucu Radarı (`is-bulucu`)

Günde **3 kez otomatik çalışan** (GitHub Actions ile TSİ 09:00, 15:00 ve 21:00), **ASELSAN, ASELSANNet, HAVELSAN, ROKETSAN, Baykar** gibi büyük/savunma sanayi şirketlerinin kariyer sayfalarını, açık Remote iş API'lerini ve **LinkedIn, Kariyer.net, Indeed, Youthall** arama listelerini tarayıp **HTML e-posta** olarak gönderen modüler iş takip ve başvuru aracı.

## Neler Yapabilir?

- **Otomatik 3x/Gün Tarama:** `.github/workflows/job_scanner.yml` sayesinde bilgisayarınız kapalıyken bile GitHub üzerinde çalışır.
- **Tekrar Bildirim Önleme:** SQLite (`data/jobs.db`) ile daha önce görülen ilanlar tekrar mail atılmaz.
- **Skorlama ve Filtreleme:** `config.yaml` içindeki anahtar kelimeler, hariç tutulan kelimeler ve tercih edilen şehirlere (Kocaeli, Gebze, İstanbul, Ankara, Uzaktan) göre 0–100 arası puanlar.
- **E-posta Bildirimi:** Yeni ilanları öncelik sırasıyla HTML tablo ve tek tık **Başvur** butonuyla e-postanıza iletir.
- **Yerel Web Paneli:** `python main.py dashboard` komutuyla ilanları tarayıcıda görüntüleyip başvuru durumunu (`yeni`, `incelendi`, `kaydedildi`, `basvuruldu`, `mulakat`, `red`) takip edebilirsiniz.

> **Otomatik Başvuru Notu:** LinkedIn, Kariyer.net ve Indeed gibi platformlarda bot ile tam otomatik form doldurmak kullanım koşullarına aykırı olduğu ve hesap kısıtlaması / CAPTCHA riski taşıdığı için bu uygulama **tarama, eşleştirme, e-posta bildirimi, tek tık doğrudan başvuru bağlantısı ve başvuru durum takibini** güvenli şekilde otomatikleştirir; son "Başvuruyu Gönder" adımını kontrol sizde kalacak biçimde size bırakır.

## Hızlı Kurulum (Kendi GitHub Reponuza Aktarma)

1. GitHub'da yeni bir **Private** (önerilir) repo oluşturun: örn. `is-bulucu`.
2. Bu klasörde terminali açıp gönderin:
   ```bash
   git init
   git add .
   git commit -m "ilk surum: is bulucu radari"
   git branch -M main
   git remote add origin https://github.com/KULLANICI_ADINIZ/is-bulucu.git
   git push -u origin main
   ```
3. GitHub repo sayfasında **Settings → Secrets and variables → Actions → New repository secret** bölümüne şu 5 değeri ekleyin:
   - `SMTP_HOST` → `smtp.gmail.com`
   - `SMTP_PORT` → `587`
   - `SMTP_USER` → Gmail adresiniz
   - `SMTP_PASSWORD` → Google hesabından alınmış 16 haneli **Uygulama Şifresi**
   - `EMAIL_TO` → Bildirimlerin geleceği e-posta adresi
4. **Actions** sekmesine girip **Günlük İş İlanı Tarayıcı (3x/Gün)** iş akışını **Run workflow** ile ilk kez manuel test edin.

## Yerel Kullanım

```bash
pip install -r requirements.txt
cp .env.example .env  # Kendi bilgilerinizi girin
pytest -q
python main.py scan --notify
python main.py dashboard
```

## Sürekli Geliştirme (Yeni Şirket Ekleme)

- Yeni bir şirket eklemek için `config.yaml` altındaki `sources.defense_companies` listesine `name`, `url`, `enabled: true` satırlarını eklemeniz yeterlidir.
- Özel HTML yapısına sahip bir site için `src/scrapers/base.py` sınıfından türeyen yeni bir tarayıcı yazabilirsiniz.
