import argparse
import json
from datetime import datetime
from pathlib import Path
from src.config import DATA_DIR, DB_PATH, get_env_settings, load_config
from src.dashboard import run_dashboard
from src.matcher import is_excluded, score_job
from src.notifier import build_html_report, save_html_report, send_email_digest
from src.scrapers.defense import DefenseCompanyScraper
from src.scrapers.news import NewsAlertScraper
from src.scrapers.portals import build_search_links
from src.scrapers.remote_boards import RemotiveApiScraper
from src.storage import JobStorage


WEB_APP_URL = "https://halukcansarioz.github.io/is-bulucu/"


def write_web_data(cfg) -> None:
    """Web uygulamasının okuduğu şirket ve platform listeleri."""
    companies = [
        {**{k: c.get(k, "") for k in ("name", "sector", "city", "url", "email")},
         "scanned": bool(c.get("link_pattern"))}
        for c in cfg["sources"]["companies"]
    ]
    for name, data in (("companies", companies), ("platforms", cfg["sources"]["platform_watchlists"])):
        (DATA_DIR / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def cmd_scan(notify: bool = False) -> None:
    cfg = load_config()
    env = get_env_settings()
    storage = JobStorage(DB_PATH)

    scrapers = [
        DefenseCompanyScraper(
            cfg["sources"]["companies"],
            live_scan=env["live_scan"],
        ),
        RemotiveApiScraper(
            enabled=cfg["sources"]["remote_apis"].get("remotive_enabled", True),
            limit=cfg["sources"]["remote_apis"].get("remotive_limit", 20),
            live_scan=env["live_scan"],
        ),
        NewsAlertScraper(
            cfg["sources"].get("news_alerts", []),
            live_scan=env["live_scan"],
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
        if is_excluded(job, cfg["search"]):
            continue
        job.score = score_job(job, cfg["search"])
        if job.score >= min_score or job.category in ("savunma", "duyuru"):
            scored.append(job)

    new_jobs = storage.upsert_jobs(scored)
    storage.log_scan(len(all_jobs), len(new_jobs), all_errors)

    print(f"Tarama tamamlandı. Bulunan: {len(all_jobs)} | Eşleşen: {len(scored)} | Yeni eklenen: {len(new_jobs)}")
    if all_errors:
        print("Uyarılar:", " | ".join(all_errors))

    # Web uygulamasının okuduğu açık ilan listesi
    fields = ("job_id", "title", "company", "location", "source", "url")
    (DATA_DIR / "jobs.json").write_text(
        json.dumps([{k: getattr(j, k) for k in fields} for j in {j.job_id: j for j in scored}.values()],
                   ensure_ascii=False, indent=1),
        encoding="utf-8",
    )

    write_web_data(cfg)

    pending = storage.pending_ids()
    items = {j.job_id: j for j in scored}
    if cfg["notifications"].get("send_only_new", True):
        items = {i: j for i, j in items.items() if i in pending}
    ranked = sorted(items.values(), key=lambda j: j.score, reverse=True)
    report_items = [j.__dict__ for j in ranked][: cfg["notifications"].get("max_items_per_email", 60)]

    report_path = DATA_DIR / "latest_report.html"
    html_report = build_html_report(
        report_items,
        title="İş Bulucu Radarı — Yeni İlanlar",
        search_links=build_search_links(
            cfg["sources"]["platform_watchlists"], cfg["search"]["keywords"][:5]
        ),
        portals=[{"name": "Tüm şirketlerin kariyer sayfaları (web uygulaması)", "url": WEB_APP_URL}],
        errors=all_errors,
    )
    save_html_report(html_report, report_path)
    print(f"HTML rapor kaydedildi: {report_path}")

    if notify and cfg["notifications"].get("email_enabled", True) and report_items:
        prefix = cfg["notifications"].get("subject_prefix", "[İş Radarı]")
        subject = f"{prefix} {len(report_items)} Yeni İlan ({datetime.now().strftime('%d.%m.%Y %H:%M')})"
        ok, msg = send_email_digest(subject, html_report, env)
        print(msg)
        if not ok:
            # İş akışı kırmızı görünsün ki sorun fark edilsin
            raise SystemExit(1)
        storage.mark_notified([j["job_id"] for j in report_items])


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
