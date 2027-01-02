"""
İş Bulucu Radarı — Yerel Yarı Otomatik Başvuru Asistanı (Playwright)

Güvenlik ve Hesap Koruma Tasarımı:
- Kendi bilgisayarınızda ve görünür tarayıcı penceresinde (headless=False) çalışır.
- Şifre istemez veya saklamaz; oturumlarınız yerel ./browser_profile klasöründe kalır.
- Standart form alanlarını (ad, soyad, e-posta, telefon, ön yazı, CV PDF) doldurmayı dener.
- SON "Başvuruyu Gönder / Submit" butonuna ASLA otomatik tıklamaz; kontrol sizdedir.

Kurulum:
    pip install playwright
    playwright install chromium
    cp applicant_profile.example.json applicant_profile.json  # Kendi bilgilerinizi girin

Çalıştırma:
    python auto_apply_assistant.py --limit 5 --min-score 40
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "data" / "jobs.db"
PROFILE_PATH = ROOT / "applicant_profile.json"
EXAMPLE_PROFILE_PATH = ROOT / "applicant_profile.example.json"
BROWSER_PROFILE_DIR = ROOT / "browser_profile"


def load_profile() -> Dict[str, str]:
    target = PROFILE_PATH if PROFILE_PATH.exists() else EXAMPLE_PROFILE_PATH
    if not target.exists():
        return {
            "first_name": "",
            "last_name": "",
            "email": "",
            "phone": "",
            "linkedin_url": "",
            "github_url": "",
            "education": "",
            "skills": "Python, yazılım geliştirme, problem çözme",
            "cv_pdf_path": "",
        }
    return json.loads(target.read_text(encoding="utf-8"))


def copy_to_clipboard(text: str) -> bool:
    """Windows/macOS/Linux panosuna ek bağımlılık olmadan kopyalamayı dener."""
    try:
        if sys.platform == "win32":
            subprocess.run(["clip"], input=text.encode("utf-16-le"), check=True)
            return True
        if sys.platform == "darwin":
            subprocess.run(["pbcopy"], input=text.encode("utf-8"), check=True)
            return True
        subprocess.run(["xclip", "-selection", "clipboard"], input=text.encode("utf-8"), check=True)
        return True
    except Exception:
        return False


def build_cover_letter(job: Dict, profile: Dict[str, str]) -> str:
    full_name = f"{profile.get('first_name', '')} {profile.get('last_name', '')}".strip() or "[Ad Soyad]"
    edu = profile.get("education") or "[Üniversite / Bölüm]"
    skills = profile.get("skills") or "yazılım geliştirme, analitik problem çözme"
    email = profile.get("email") or "[E-posta]"
    phone = profile.get("phone") or "[Telefon]"
    return (
        f"Sayın {job['company']} İnsan Kaynakları Ekibi,\n\n"
        f"{job['location']} lokasyonunda yayımlanan \"{job['title']}\" pozisyonuna başvurmak istiyorum. "
        f"{edu} alanındaki eğitimim ve {skills} konularındaki yetkinliklerimle "
        f"{job['company']} bünyesindeki projelere değer katabileceğime inanıyorum.\n\n"
        f"Uygun görmeniz halinde deneyimlerimi görüşme sırasında paylaşmaktan memnuniyet duyarım.\n\n"
        f"Saygılarımla,\n{full_name}\n{email} | {phone}"
    )


def fetch_unapplied_jobs(db_path: Path, min_score: int, limit: int) -> List[Dict]:
    if not db_path.exists():
        print(f"Veritabanı bulunamadı: {db_path}\nÖnce `python main.py scan` çalıştırın.")
        return []
    # Ensure old SQLite files have the listing_type migration before filtering.
    from src.storage import JobStorage
    JobStorage(db_path)
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT job_id, title, company, source, url, location, score, status
            FROM jobs
            WHERE status IN ('yeni', 'incelendi', 'kaydedildi')
              AND listing_type = 'job'
              AND score >= ?
            ORDER BY score DESC, discovered_at DESC
            LIMIT ?
            """,
            (min_score, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def mark_status(db_path: Path, job_id: str, new_status: str, note: str = "") -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "UPDATE jobs SET status = ?, notes = ? WHERE job_id = ?",
            (new_status, note, job_id),
        )


def try_autofill(page, profile: Dict[str, str], cover_letter: str) -> List[str]:
    """Yalnızca görünür ve standart input alanlarını güvenli şekilde doldurmayı dener."""
    filled: List[str] = []
    field_rules = [
        ("input[name*='first' i], input[autocomplete='given-name']", profile.get("first_name", ""), "ad"),
        ("input[name*='last' i], input[autocomplete='family-name']", profile.get("last_name", ""), "soyad"),
        ("input[type='email'], input[name*='email' i]", profile.get("email", ""), "e-posta"),
        ("input[type='tel'], input[name*='phone' i], input[name*='tel' i]", profile.get("phone", ""), "telefon"),
        ("input[name*='linkedin' i]", profile.get("linkedin_url", ""), "linkedin"),
        ("input[name*='github' i]", profile.get("github_url", ""), "github"),
    ]
    for selector, value, label in field_rules:
        if not value:
            continue
        try:
            loc = page.locator(selector).first
            if loc.count() > 0 and loc.is_visible() and not loc.input_value():
                loc.fill(value, timeout=2000)
                filled.append(label)
        except Exception:
            continue

    try:
        ta = page.locator("textarea").first
        if ta.count() > 0 and ta.is_visible() and not ta.input_value():
            ta.fill(cover_letter, timeout=2000)
            filled.append("ön yazı")
    except Exception:
        pass

    cv_path = profile.get("cv_pdf_path", "")
    if cv_path and Path(cv_path).exists():
        try:
            fi = page.locator("input[type='file']").first
            if fi.count() > 0:
                fi.set_input_files(cv_path, timeout=3000)
                filled.append("CV PDF")
        except Exception:
            pass

    return filled


def main() -> None:
    parser = argparse.ArgumentParser(description="Yarı otomatik başvuru asistanı")
    parser.add_argument("--limit", type=int, default=5, help="Tek oturumda açılacak en fazla ilan sayısı")
    parser.add_argument("--min-score", type=int, default=35, help="Minimum eşleşme skoru")
    parser.add_argument("--db", type=Path, default=DB_PATH, help="SQLite veritabanı yolu")
    args = parser.parse_args()

    jobs = fetch_unapplied_jobs(args.db, args.min_score, args.limit)
    if not jobs:
        print("Kriterlere uyan başvurulmamış ilan bulunamadı.")
        return

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright kurulu değil. Kurmak için:\n  pip install playwright\n  playwright install chromium")
        return

    profile = load_profile()
    BROWSER_PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    print(f"{len(jobs)} ilan sıraya alındı. Tarayıcı penceresi açılıyor...")

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(BROWSER_PROFILE_DIR),
            headless=False,
            viewport={"width": 1280, "height": 840},
        )
        page = context.pages[0] if context.pages else context.new_page()

        for idx, job in enumerate(jobs, start=1):
            print("\n" + "=" * 68)
            print(f"[{idx}/{len(jobs)}] {job['company']} — {job['title']} (Skor: {job['score']})")
            print(f"URL: {job['url']}")

            cover = build_cover_letter(job, profile)
            if copy_to_clipboard(cover):
                print("-> Ön yazı panoya kopyalandı (Ctrl+V ile yapıştırabilirsiniz).")

            try:
                page.goto(job["url"], wait_until="domcontentloaded", timeout=25000)
                page.wait_for_timeout(1500)
                filled = try_autofill(page, profile, cover)
                if filled:
                    print(f"-> Otomatik doldurulan alanlar: {', '.join(filled)}")
                else:
                    print("-> Bu sayfada otomatik doldurulabilir standart alan bulunamadı; formu manuel tamamlayın.")
            except Exception as exc:
                print(f"-> Sayfa açılırken uyarı: {exc}")

            print("NOT: Başvuruyu göndermeden önce bilgileri ve ek soruları mutlaka kontrol edin.")
            choice = input("[Enter] = Başvuruldu işaretle | [s] = Atla | [q] = Çık : ").strip().lower()
            if choice == "q":
                break
            if choice == "s":
                mark_status(args.db, job["job_id"], "incelendi", "Asistan ile atlandı")
                print("-> 'incelendi' olarak işaretlendi.")
            else:
                mark_status(args.db, job["job_id"], "basvuruldu", "Playwright asistanı ile başvuruldu")
                print("-> 'basvuruldu' olarak işaretlendi.")

        context.close()
    print("Oturum tamamlandı.")


if __name__ == "__main__":
    main()
