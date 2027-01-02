import argparse
import json
import os
from pathlib import Path
from datetime import datetime
from src import cv_mail
from src.availability import verify_job_availability
from src.config import DATA_DIR, DB_PATH, get_env_settings, load_config
from src.dashboard import run_dashboard
from src.matcher import score_job
from src.listing_quality import filter_fresh_listings
from src.profile_matcher import extract_profile_skills, score_profile_match
from src.notifier import build_html_report, save_html_report, send_email_digest
from src.scrapers.ats import GreenhouseApiScraper, LeverApiScraper
from src.scrapers.defense import DefenseCompanyScraper
from src.scrapers.remote_boards import JobicyApiScraper, RemotiveApiScraper, RemoteOkApiScraper
from src.scrapers.additional_remote_boards import (
    ArbeitnowApiScraper,
    HimalayasApiScraper,
    WeWorkRemotelyRssScraper,
)
from src.storage import JobStorage
from src.scan_metrics import format_source_counts


def _configured_storage(cfg=None) -> JobStorage:
    """Create storage using the same publication-age limit for every CLI command."""
    config = cfg if cfg is not None else load_config()
    max_age = config.get("search", {}).get("max_listing_age_days", 90)
    return JobStorage(DB_PATH, max_listing_age_days=max_age)


def cmd_scan(notify: bool = False) -> None:
    cfg = load_config()
    env = get_env_settings()
    max_listing_age_days = cfg["search"].get("max_listing_age_days", 90)
    storage = _configured_storage(cfg)

    scrapers = [
        DefenseCompanyScraper(
            cfg["sources"]["defense_companies"],
            live_scan=env["live_scan"],
        ),
        RemotiveApiScraper(
            enabled=cfg["sources"]["remote_apis"].get("remotive_enabled", True),
            limit=cfg["sources"]["remote_apis"].get("remotive_limit", 20),
            live_scan=env["live_scan"],
        ),
        JobicyApiScraper(
            enabled=cfg["sources"]["remote_apis"].get("jobicy_enabled", True),
            limit=cfg["sources"]["remote_apis"].get("jobicy_limit", 50),
            geo=cfg["sources"]["remote_apis"].get("jobicy_geo", "anywhere,europe"),
            live_scan=env["live_scan"],
        ),
        RemoteOkApiScraper(
            enabled=cfg["sources"]["remote_apis"].get("remoteok_enabled", True),
            limit=cfg["sources"]["remote_apis"].get("remoteok_limit", 30),
            tags=cfg["sources"]["remote_apis"].get("remoteok_tags", ["programming", "devops"]),
            live_scan=env["live_scan"],
        ),
        HimalayasApiScraper(
            enabled=cfg["sources"]["remote_apis"].get("himalayas_enabled", True),
            limit=cfg["sources"]["remote_apis"].get("himalayas_limit", 40),
            queries=cfg["sources"]["remote_apis"].get(
                "himalayas_queries",
                ["software engineer", "python engineer", "QA engineer", "embedded software"],
            ),
            live_scan=env["live_scan"],
            max_pages_per_query=cfg["sources"]["remote_apis"].get("himalayas_max_pages_per_query", 2),
        ),
        WeWorkRemotelyRssScraper(
            enabled=cfg["sources"]["remote_apis"].get("weworkremotely_enabled", True),
            limit=cfg["sources"]["remote_apis"].get("weworkremotely_limit", 50),
            feed_url=cfg["sources"]["remote_apis"].get("weworkremotely_feed", ""),
            live_scan=env["live_scan"],
        ),
        ArbeitnowApiScraper(
            enabled=cfg["sources"]["remote_apis"].get("arbeitnow_enabled", True),
            limit=cfg["sources"]["remote_apis"].get("arbeitnow_limit", 50),
            remote_only=cfg["sources"]["remote_apis"].get("arbeitnow_remote_only", True),
            live_scan=env["live_scan"],
            max_pages=cfg["sources"]["remote_apis"].get("arbeitnow_max_pages", 5),
        ),
        LeverApiScraper(
            companies=cfg["sources"].get("ats_boards", {}).get("lever", []),
            live_scan=env["live_scan"],
        ),
        GreenhouseApiScraper(
            companies=cfg["sources"].get("ats_boards", {}).get("greenhouse", []),
            live_scan=env["live_scan"],
        ),
    ]

    all_jobs = []
    all_errors = []
    for scraper in scrapers:
        found, errs = scraper.fetch()
        print(f"  - {scraper.name}: {len(found)} ilan | {len(errs)} hata")
        scraper_name = getattr(scraper, "name", scraper.__class__.__name__)
        print(
            f"Kaynak taraması | {scraper_name}: {len(found)} ilan | "
            f"{format_source_counts(found)}"
        )
        all_jobs.extend(found)
        all_errors.extend(errs)

    fresh_jobs, quality_metrics = filter_fresh_listings(
        all_jobs, max_age_days=max_listing_age_days
    )

    min_score = cfg["search"].get("min_score", 0)
    scored = []
    excluded_count = 0
    below_min_count = 0
    for job in fresh_jobs:
        listing_type = getattr(job, "listing_type", "job")
        if listing_type == "career_portal":
            job.score = 0
            scored.append(job)
            continue
        if listing_type != "job":
            continue
        job.score = score_job(job, cfg["search"])
        if job.score == 0:
            excluded_count += 1
            continue
        if job.score >= min_score or job.category == "savunma":
            scored.append(job)
        else:
            below_min_count += 1

    new_jobs = storage.upsert_jobs(scored)
    storage.log_scan(len(all_jobs), len(new_jobs), all_errors)
    json_path = storage.export_json(DATA_DIR / "jobs.json")
    print(f"JSON çıktı kaydedildi: {json_path}")

    actual_matches = sum(1 for job in scored if getattr(job, "listing_type", "job") == "job")
    portal_count = sum(1 for job in scored if getattr(job, "listing_type", "job") == "career_portal")
    print(
        "Tarama tamamlandı. "
        f"Bulunan: {len(all_jobs)} | Gerçek ilan: {actual_matches} | "
        f"Kariyer portalı: {portal_count} | Yeni kayıt: {len(new_jobs)}"
    )
    stale_count = sum(item["stale"] for item in quality_metrics.values())
    expired_count = sum(item["expired"] for item in quality_metrics.values())
    print(
        "Filtre özeti | "
        f"Eski yayın tarihi: {stale_count} | Süresi dolmuş: {expired_count} | "
        f"Hariç tutulan (score=0): {excluded_count} | "
        f"Eşik altı (<{min_score}): {below_min_count}"
    )
    if quality_metrics:
        print("Kaynak kalite özeti | yayın tarihi bilinmeyen kayıtlar korunur:")
        for source, stats in sorted(quality_metrics.items()):
            print(
                f"  - {source}: {stats['kept']}/{stats['scanned']} tutuldu | "
                f"{stats['stale']} eski | {stats['expired']} süresi dolmuş | "
                f"{stats['missing_publication_date']} yayın tarihi yok | "
                f"{stats['future_publication_date']} ileri tarihli"
            )
    if all_errors:
        print("Uyarılar:", " | ".join(all_errors))

    max_email_items = int(cfg["notifications"].get("max_items_per_email", 40))
    if cfg["notifications"].get("send_only_new", True):
        # Yalnızca yeni eklenenleri değil, daha önce e-postası gönderilememiş
        # tüm ilanları seç. Gönderim başarısızsa notified=0 kalır ve sonraki
        # taramada yeniden denenir.
        report_items = storage.list_unnotified_jobs(limit=max_email_items)
    else:
        report_items = storage.list_recent_jobs(limit=max_email_items)

    # Only real vacancies appear in vacancy reports; portal links remain separately accessible.
    report_items = [
        item for item in report_items
        if item.get("listing_type", "job") == "job"
    ]

    report_path = DATA_DIR / "latest_report.html"
    html_report = build_html_report(report_items, title="İş Bulucu Radarı — Günlük Rapor")
    save_html_report(html_report, report_path)
    print(f"HTML rapor kaydedildi: {report_path}")

    if not (notify and cfg["notifications"].get("email_enabled", True)):
        return

    # CV_TEXT (veya CV_SKILLS) tanımlıysa yalnızca uyan ilanlar gönderilir. Bu içerik kişiseldir:
    # dosyaya kaydedilmez ve loga yazılmaz.
    cv_text = os.getenv("CV_TEXT", "")
    skills = extract_profile_skills(
        {"skills": cv_mail.extract_skills(cv_text) + os.getenv("CV_SKILLS", "").split(",")}
    )
    if cv_text.strip() and not skills:
        print("::warning::CV_TEXT içinde tanınan beceri bulunamadı.")
    mail_items, mail_html, label = report_items, html_report, "Yeni İş İlanı"
    if skills:
        mail_items = cv_mail.select(storage.list_unnotified_jobs(limit=5000), skills, max_email_items)
        mail_html = cv_mail.build_email(mail_items, skills, os.getenv("CV_NAME") or cv_mail.extract_name(cv_text))
        label = "CV'ne Uyan İlan"

    if not mail_items:
        print("E-postayla gönderilecek yeni ilan yok.")
        return
    prefix = cfg["notifications"].get("subject_prefix", "[İş Radarı]")
    subject = f"{prefix} {len(mail_items)} {label} ({datetime.now().strftime('%d.%m.%Y %H:%M')})"
    ok, msg = send_email_digest(subject, mail_html, env)
    if ok:
        print("E-posta gönderildi.")
        storage.mark_notified([j["job_id"] for j in mail_items if "job_id" in j])
    else:
        print(f"::warning::{msg}")


def cmd_recommend(profile_path: Path, limit: int = 20, min_match: int = 1) -> None:
    """Rank locally stored jobs against a private applicant profile."""
    if not profile_path.exists():
        raise SystemExit(
            f"Aday profili bulunamadı: {profile_path}\n"
            "Önce applicant_profile.example.json dosyasını applicant_profile.json olarak kopyalayın."
        )
    try:
        profile = json.loads(profile_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"Aday profili okunamadı: {exc}") from exc

    skills = extract_profile_skills(profile)
    if not skills:
        raise SystemExit("Aday profilinde beceri bulunamadı. 'skills' alanını doldurun.")

    jobs = [
        job for job in _configured_storage().list_recent_jobs(limit=5000)
        if job.get("listing_type", "job") == "job"
    ]
    if not jobs:
        raise SystemExit("Henüz ilan bulunamadı. Önce 'python main.py scan' komutunu çalıştırın.")

    ranked = []
    for job in jobs:
        fit = score_profile_match(job, profile)
        if fit["score"] >= min_match:
            ranked.append((fit, job))
    ranked.sort(key=lambda item: (item[0]["score"], item[1].get("score", 0)), reverse=True)

    print(f"Profildeki beceri sayısı: {len(skills)} | Uyan ilan: {len(ranked)}")
    print("Not: Bu puan anahtar beceri örtüşmesini gösterir; işe alım olasılığı değildir.")
    print("-" * 92)
    for fit, job in ranked[:max(1, limit)]:
        matched = ", ".join(fit["matched_skills"]) or "Doğrudan beceri eşleşmesi yok"
        print(
            f"%{fit['score']:>3} profil uyumu | {job.get('score', 0):>3}/100 genel skor | "
            f"{job.get('company', 'Şirket')} — {job.get('title', 'Pozisyon')}"
        )
        print(f"    Eşleşen beceriler: {matched}")
        print(f"    İlan: {job.get('url', '')}")


def cmd_verify(limit: int = 15, timeout: float = 8.0) -> None:
    """Check public job links and refresh the public JSON feed."""
    storage = _configured_storage()
    summary = verify_job_availability(storage, limit=limit, timeout=timeout)
    json_path = storage.export_json(DATA_DIR / "jobs.json")
    print(
        "İlan bağlantı kontrolü tamamlandı. "
        f"Kontrol: {summary['checked']} | Açık: {summary['active']} | "
        f"Kapanmış olabilir: {summary['suspected_closed']} | "
        f"Kapalı (iki kontrol): {summary['closed']} | "
        f"Erişim sorunu: {summary['unreachable']} | "
        f"Doğrulanamadı: {summary['unknown']}"
    )
    print(f"Güncel ilan akışı kaydedildi: {json_path}")
    print("Not: Tek 404/410 yanıtı ilanı kapalı yapmaz; iki ayrı kontrol gerekir.")


def cmd_test_email() -> None:
    env = get_env_settings()
    html = build_html_report([], title="İş Bulucu Radarı — Test E-postası")
    ok, msg = send_email_digest("[İş Radarı] Bağlantı Testi", html, env)
    print(msg)
    if not ok:
        raise SystemExit(1)


def main() -> None:
    parser = argparse.ArgumentParser(description="İş Bulucu Radarı CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    scan_p = sub.add_parser("scan", help="İş ilanlarını tara")
    scan_p.add_argument("--notify", action="store_true", help="E-posta bildirimi gönder")

    dash_p = sub.add_parser("dashboard", help="Yerel web panelini aç")
    dash_p.add_argument("--port", type=int, default=8080)

    verify_p = sub.add_parser("verify", help="İlan bağlantılarının güncelliğini kontrol et")
    verify_p.add_argument("--limit", type=int, default=15, help="Kontrol edilecek en fazla ilan sayısı (1-100)")
    verify_p.add_argument("--timeout", type=float, default=8.0, help="Her bağlantı için zaman aşımı (1-20 saniye)")

    sub.add_parser("test-email", help="SMTP e-posta ayarlarını test et")

    recommend_p = sub.add_parser("recommend", help="Aday profiline en uygun ilanları sırala")
    recommend_p.add_argument(
        "--profile",
        type=Path,
        default=DB_PATH.parent.parent / "applicant_profile.json",
        help="Yerel aday profili JSON dosyası",
    )
    recommend_p.add_argument("--limit", type=int, default=20, help="Gösterilecek en fazla ilan sayısı")
    recommend_p.add_argument("--min-match", type=int, default=1, help="En düşük profil uyum puanı (0-100)")

    args = parser.parse_args()
    if args.command == "scan":
        cmd_scan(notify=args.notify)
    elif args.command == "dashboard":
        run_dashboard(_configured_storage(), port=args.port)
    elif args.command == "verify":
        cmd_verify(limit=args.limit, timeout=args.timeout)
    elif args.command == "test-email":
        cmd_test_email()
    elif args.command == "recommend":
        cmd_recommend(args.profile, limit=args.limit, min_match=args.min_match)


if __name__ == "__main__":
    main()
