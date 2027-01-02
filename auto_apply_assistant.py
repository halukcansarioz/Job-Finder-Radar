"""
İş Bulucu Radarı — Yerel Yarı Otomatik Başvuru Asistanı (Playwright)

Güvenlik ve Hesap Koruma Tasarımı:
- Görünür tarayıcıda çalışır; varsayılan olarak geçici ve yalıtılmış tarayıcı oturumu açar.
- Varsayılan olarak profil alanlarını doldurmaz ve CV yüklemez.
- --allow-autofill ve her site için ayrı onay olmadan kişisel alanları doldurmaz.
- CV yüklemesi --allow-cv-upload ve her site için ayrı onay gerektirir.
- Yerel/özel ağ hedefleri ve standart dışı URL'ler tarayıcı isteklerinde engellenir.
- Başvuru gönderme düğmesine otomatik tıklamaz; başvuru durumu ancak kullanıcı onayıyla güncellenir.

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

from src.availability import _resolve_public_url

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


def mark_status(db_path: Path, job_id: str, new_status: str) -> None:
    """Update the application status without overwriting the user's existing notes."""
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "UPDATE jobs SET status = ? WHERE job_id = ?",
            (new_status, job_id),
        )


def validate_job_navigation_url(raw_url: str) -> str:
    """Allow only public HTTP(S) destinations on standard ports.

    This validates every initial/navigation/resource URL through the same DNS and
    IP checks used by the availability checker. The browser still performs its
    own connection, so this is defence in depth rather than DNS pinning.
    """
    return _resolve_public_url(raw_url).url


def guard_browser_route(route) -> None:
    """Abort requests to local/private/non-HTTP destinations in the browser."""
    try:
        validate_job_navigation_url(route.request.url)
    except Exception:
        route.abort()
        return
    route.continue_()


def try_autofill(
    page,
    profile: Dict[str, str],
    cover_letter: str,
    *,
    allow_autofill: bool = False,
    allow_cv_upload: bool = False,
) -> List[str]:
    """Fill visible standard fields only after explicit consent from the user."""
    if not allow_autofill:
        return []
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
    if allow_cv_upload and cv_path and Path(cv_path).exists():
        try:
            fi = page.locator("input[type='file']").first
            if fi.count() > 0:
                fi.set_input_files(cv_path, timeout=3000)
                filled.append("CV PDF")
        except Exception:
            pass

    return filled


def main() -> None:
    parser = argparse.ArgumentParser(description="Güvenli, yarı otomatik başvuru asistanı")
    parser.add_argument("--limit", type=int, default=5, help="Tek oturumda açılacak en fazla ilan sayısı")
    parser.add_argument("--min-score", type=int, default=35, help="Minimum eşleşme skoru")
    parser.add_argument("--db", type=Path, default=DB_PATH, help="SQLite veritabanı yolu")
    parser.add_argument(
        "--allow-autofill",
        action="store_true",
        help="Her ilan sitesinde ayrıca onay verdikten sonra profil alanlarını doldurmayı etkinleştir",
    )
    parser.add_argument(
        "--allow-cv-upload",
        action="store_true",
        help="CV yüklemeyi etkinleştir; her ilan için ayrıca açık onay istenir",
    )
    parser.add_argument(
        "--reuse-browser-profile",
        action="store_true",
        help="Mevcut tarayıcı oturumlarını kullanır; yalnızca güvendiğiniz ilan sitelerinde tercih edin",
    )
    args = parser.parse_args()
    if args.allow_cv_upload and not args.allow_autofill:
        parser.error("--allow-cv-upload kullanmak için --allow-autofill da gereklidir.")

    jobs = fetch_unapplied_jobs(args.db, args.min_score, args.limit)
    if not jobs:
        print("Kriterlere uyan başvurulmamış ilan bulunamadı.")
        return

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright kurulu değil. Kurmak için:")
        print("  pip install playwright")
        print("  playwright install chromium")
        return

    profile = load_profile()
    if args.allow_autofill:
        print("Profil alanlarını otomatik doldurma etkin; her site için ayrıca onay istenecek.")
    else:
        print("Güvenli varsayılan: kişisel profil alanları otomatik doldurulmaz.")
    if args.allow_cv_upload:
        print("CV yükleme etkin; PDF her ilan için ayrıca onaylanmadan yüklenmez.")
    if args.reuse_browser_profile:
        print("UYARI: Mevcut tarayıcı oturumları kullanılacak. Yalnızca güvendiğiniz işveren/ATS sayfalarında devam edin.")

    with sync_playwright() as p:
        browser = None
        if args.reuse_browser_profile:
            BROWSER_PROFILE_DIR.mkdir(parents=True, exist_ok=True)
            context = p.chromium.launch_persistent_context(
                user_data_dir=str(BROWSER_PROFILE_DIR),
                headless=False,
                viewport={"width": 1280, "height": 840},
                service_workers="block",
            )
            page = context.pages[0] if context.pages else context.new_page()
        else:
            browser = p.chromium.launch(headless=False)
            context = browser.new_context(
                viewport={"width": 1280, "height": 840},
                service_workers="block",
            )
            page = context.new_page()

        context.route("**/*", guard_browser_route)

        try:
            for idx, job in enumerate(jobs, start=1):
                print()
                print("=" * 68)
                print(f"[{idx}/{len(jobs)}] {job['company']} — {job['title']} (Skor: {job['score']})")

                try:
                    safe_url = validate_job_navigation_url(job["url"])
                except Exception as exc:
                    print(f"-> Güvenli olmayan veya doğrulanamayan ilan bağlantısı açılmadı ({type(exc).__name__}).")
                    choice = input("[s] = İncelendi işaretle | [q] = Çık | [Enter] = Durumu koru : ").strip().lower()
                    if choice == "q":
                        break
                    if choice == "s":
                        mark_status(args.db, job["job_id"], "incelendi")
                    continue

                print(f"URL: {safe_url}")
                cover = build_cover_letter(job, profile)
                if copy_to_clipboard(cover):
                    print("-> Ön yazı panoya kopyalandı (Ctrl+V ile yapıştırabilirsiniz).")

                try:
                    page.goto(safe_url, wait_until="domcontentloaded", timeout=25000)
                    page.wait_for_timeout(1200)
                except Exception as exc:
                    print(f"-> Sayfa açılırken uyarı: {type(exc).__name__}")
                    print("-> Güvenlik filtresi doğrulanamayan veya özel ağ hedefine giden isteği engellemiş olabilir.")

                if args.allow_autofill:
                    consent = input("Bu sitede ad/e-posta/telefon/ön yazı alanlarını doldurmaya izin veriyor musunuz? [e/H]: ").strip().lower()
                    if consent in {"e", "evet", "y", "yes"}:
                        upload_cv = False
                        if args.allow_cv_upload and profile.get("cv_pdf_path"):
                            cv_consent = input("Kişisel CV PDF dosyasının bu siteye yüklenmesini ayrıca onaylıyor musunuz? [e/H]: ").strip().lower()
                            upload_cv = cv_consent in {"e", "evet", "y", "yes"}
                        filled = try_autofill(
                            page,
                            profile,
                            cover,
                            allow_autofill=True,
                            allow_cv_upload=upload_cv,
                        )
                        if filled:
                            print(f"-> Onayınızla doldurulan alanlar: {', '.join(filled)}")
                        else:
                            print("-> Onay verildi ancak doldurulabilecek boş ve görünür standart alan bulunamadı.")
                    else:
                        print("-> Otomatik doldurma bu site için atlandı.")
                else:
                    print("-> Form alanlarına kişisel bilgi veya CV otomatik yerleştirilmedi.")

                print("NOT: Başvuruyu işveren sitesinde kendiniz inceleyip göndermelisiniz.")
                choice = input(
                    "[a] = Başvuruyu gerçekten gönderdiysen 'başvuruldu' işaretle | "
                    "[s] = İncelendi işaretle | [Enter] = Durumu koru | [q] = Çık : "
                ).strip().lower()
                if choice == "q":
                    break
                if choice == "s":
                    mark_status(args.db, job["job_id"], "incelendi")
                    print("-> 'incelendi' olarak işaretlendi.")
                elif choice in {"a", "applied"}:
                    mark_status(args.db, job["job_id"], "basvuruldu")
                    print("-> Kullanıcı onayıyla 'basvuruldu' olarak işaretlendi.")
                else:
                    print("-> Başvuru durumu değiştirilmedi.")
        finally:
            context.close()
            if browser is not None:
                browser.close()
    print("Oturum tamamlandı.")


if __name__ == "__main__":
    main()
