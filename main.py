import argparse
from datetime import datetime
from src.config import DATA_DIR, DB_PATH, get_env_settings, load_config
from src.dashboard import run_dashboard
from src.matcher import score_job
from src.notifier import build_html_report, save_html_report, send_email_digest
from src.scrapers.defense import DefenseCompanyScraper
from src.scrapers.portals import PlatformWatchlistGenerator
from src.scrapers.remote_boards import RemotiveApiScraper
from src.storage import JobStorage


def cmd_scan(notify: bool = False) -> None:
    cfg = load_config()
    env = get_env_settings()
    storage = JobStorage(DB_PATH)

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
        PlatformWatchlistGenerator(
            cfg["sources"]["platform_watchlists"],
            cfg["search"]["keywords"],
        ),
    ]

    all_jobs = []
    all_errors = []
    for scraper in scrapers:
        found, errs = scraper.fetch()
        all_jobs.extend(found)
        all_errors.extend(errs)

    min_score = cfg["search"].get("min_score", 0)
    scored = []
    for job in all_jobs:
        job.score = score_job(job, cfg["search"])
        if job.score == 0:
            continue
        if job.score >= min_score or job.category == "savunma":
            scored.append(job)

    new_jobs = storage.upsert_jobs(scored)
    storage.log_scan(len(all_jobs), len(new_jobs), all_errors)
    json_path = storage.export_json(DATA_DIR / "jobs.json")
    print(f"JSON çıktı kaydedildi: {json_path}")

    print(f"Tarama tamamlandı. Bulunan: {len(all_jobs)} | Eşleşen: {len(scored)} | Yeni eklenen: {len(new_jobs)}")
    if all_errors:
        print("Uyarılar:", " | ".join(all_errors))

    max_email_items = int(cfg["notifications"].get("max_items_per_email", 40))
    if cfg["notifications"].get("send_only_new", True):
        # Yalnızca yeni eklenenleri değil, daha önce e-postası gönderilememiş
        # tüm ilanları seç. Gönderim başarısızsa notified=0 kalır ve sonraki
        # taramada yeniden denenir.
        report_items = storage.list_unnotified_jobs(limit=max_email_items)
    else:
        report_items = storage.list_jobs(limit=max_email_items)

    report_path = DATA_DIR / "latest_report.html"
    html_report = build_html_report(report_items, title="İş Bulucu Radarı — Günlük Rapor")
    save_html_report(html_report, report_path)
    print(f"HTML rapor kaydedildi: {report_path}")

    if notify and cfg["notifications"].get("email_enabled", True) and report_items:
        prefix = cfg["notifications"].get("subject_prefix", "[İş Radarı]")
        subject = f"{prefix} {len(report_items)} Yeni İş İlanı ({datetime.now().strftime('%d.%m.%Y %H:%M')})"
        ok, msg = send_email_digest(subject, html_report, env)
        print(msg)
        if ok:
            storage.mark_notified([j["job_id"] for j in report_items if "job_id" in j])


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

    sub.add_parser("test-email", help="SMTP e-posta ayarlarını test et")

    args = parser.parse_args()
    if args.command == "scan":
        cmd_scan(notify=args.notify)
    elif args.command == "dashboard":
        run_dashboard(JobStorage(DB_PATH), port=args.port)
    elif args.command == "test-email":
        cmd_test_email()


if __name__ == "__main__":
    main()
