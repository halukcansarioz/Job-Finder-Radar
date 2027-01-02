# Job Finder Radar

A personal job search tool that scans daily job postings, scores them against user criteria, and helps track the application process.

## Features

- **Automated scanning:** Runs three times a day via GitHub Actions (09:00, 15:00, and 21:00 Turkey time).
- **Source-based scan diagnostics:** The Actions log records the number of listings found per source and the source name; no job titles, URLs, or personal data are logged.
- **Company career pages:** ASELSAN, ASELSANNet, HAVELSAN, ROKETSAN, Baykar, TUSAŞ, FNSS, and other configured sources.
- **Remote listings:** Scans the public JSON feeds of Remotive, Jobicy, and Remote OK; JSON responses are decoded as UTF-8, and recognizable legacy UTF-8/Latin-1 encoding artifacts in descriptions are safely repaired in both new listings and existing SQLite records. The source name, original listing link, and available publication date are preserved.
- **ATS API sources:** Public JSON boards from Lever and Greenhouse can be scanned; both US and European API hosts are supported for Lever.
- **Record types:** Actual open positions, company career portal links, and platform search shortcuts are kept separate. Portal/shortcut records are excluded from job scoring, email notifications, and the auto-apply queue.
- **Job scoring:** Calculates a 0–100 match score based on keywords, excluded keywords, preferred locations, and listing category. Remote listings restricted to a specific region such as US Only / UK Only do not receive the general remote bonus; regions explicitly selected in user settings are taken into account.
- **Duplicate listing control:** Groups cross-source listings with the same company, position, location, and very similar description into a single record while preserving alternative application links.
- **Email digest:** Sends an HTML report of new listings for which an email has not yet been successfully delivered.
- **Local tracking panel:** Allows searching, filtering, and tracking listings by application status.
- **Saved searches:** Stores company, position/keyword, city, and skill criteria in the browser and creates in-app notifications for new matches. Browser notifications are optional and permission-controlled.
- **Application assistant:** Attempts to fill standard form fields in a visible browser via Playwright; the final submission decision remains with the user.
- **GitHub Pages interface:** Displays scan results using `index.html` and `data/jobs.json`.

## Installation

Python 3.11 or higher is recommended.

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

## Local usage

```bash
# Unit tests
python -m pytest -q

# Scan listings (does not send email)
python main.py scan

# Scan listings and send email digest
python main.py scan --notify

# Local dashboard
python main.py dashboard

# SMTP connection test
python main.py test-email
```

The local dashboard opens at `http://127.0.0.1:8080` by default.

## Verifying listing links

After scanning, listing links are automatically checked in small batches. To run manually locally:

```bash
python main.py verify --limit 25 --timeout 8
```

- HTTP 2xx responses mark the link as **open**.
- When 404/410 is seen for the first time, it is marked as **possibly closed**. If 404/410 is also received on a second separate check, it is verified as **closed**.
- 401/403/429, server errors, and redirect/verification issues do not trigger a closed decision; the checked response is shown with the **could not verify** label and the HTTP code if available.
- Timeouts and connection/DNS errors appear as **access issue**; these do not mean the listing is closed either.
- Checks process records that are older than 24 hours or have not yet been checked in order. Each automated run checks at most 15 listings.
- Results are shown on the listing card and in the local dashboard. Link status is independent of the user's application stage (applied, interview, offer, etc.).
- If a listing appears again at the source during a rescan, the previous closure suspicion is reset and the record is placed back in the recheck queue.

Checks only target HTTP/HTTPS and public addresses; local/private network addresses and unsupported ports are rejected. If a GET fallback is required, the response body is opened as a stream and is not downloaded.

## Listing freshness and retention

The scanner keeps three different dates separate: `published_at` is the publication date reported by a source (when available), `discovered_at` is when the app first recorded the listing, and `last_seen_at` is the most recent scan that saw it again.

- Remote API/RSS sources that provide a publication date are filtered before scoring. By default, listings older than 60 days are skipped; change `sources.remote_apis.max_listing_age_days` in `config.yaml` to adjust the threshold.
- Missing or unparseable publication dates are treated as unknown and are **not** discarded by the age filter. This avoids excluding a potentially active job merely because a source omits its date.
- The parsed `published_at` timestamp is stored in SQLite and included in the public `data/jobs.json` feed. The scan warnings report how many known-old listings were skipped per source.
- Himalayas `expiryDate` and We Work Remotely `expires_at` are also stored as `expires_at`. Once that known deadline passes, the listing is immediately omitted from the public feed, new e-mails, profile recommendations, and availability-check queue—even if its last source observation was recent. Its record and application history remain in the local database.
- Storage uses the same `sources.remote_apis.max_listing_age_days` setting as source ingestion, so an older listing already in SQLite cannot remain in active views after it crosses the configured age limit.
- Separately, listings not seen again by any source within the last 30 days are excluded from the public feed and new email notifications. This observation window is controlled by `FRESH_LISTING_DAYS` in `src/storage.py`.
- The same last-seen freshness filter applies to CV-matching email selection and profile-based recommendations. Old records are not deleted from SQLite; application history, status, and personal notes remain intact.
- A source's limited feed or a temporary scanning outage may cause a still-open listing to disappear from the public feed. Its local record is retained and it returns to the current feed if a source reports it again.

## Duplicate listings across different sources

When the same position is found on multiple career pages or job platforms during scanning, the system applies conservative matching to reduce unnecessary duplicate records:

- Company name (common company-type suffixes are normalized), position title, and location must match.
- Descriptions must also be highly similar. If a description is missing or different, listings are not merged automatically.
- Matched records are kept as a single listing; each source's URL and first/last seen timestamps are stored separately. Alternative source links are shown on the listing card.
- The SQLite database is automatically upgraded from older versions, and the primary source link of existing listings is recorded retroactively.
- This check applies to new scans; distinct records in an older database are not automatically deleted or bulk-merged.

The goal is to avoid losing positions with the same title that are in different cities or have different requirements. Therefore, the system prefers stricter matching for high accuracy and leaves similar listings separate when they are not proven to be identical.

## Saved searches and new matches

You can create a search in the **Saved searches and new matches** section on the Job Radar tab. A search name is required; at least one of the company, position/keyword, city, or skill fields must be filled in.

- Different populated fields are combined with AND; comma-separated terms within the same field match with OR.
- When a search is saved, current listings are treated as the baseline list; no notifications are created for past listings.
- New listings are matched when the `data/jobs.json` feed is synced upon opening the page. New matches create persistent in-app notifications; refresh the page to check for a new feed.
- The **Enable browser notification** button requests browser permission only for that saved search. No background push notifications are sent while the page is closed.
- Criteria, known listing IDs, and notifications stay in this browser's `localStorage`; they are not sent to any server or email.
- Searches can be paused, re-enabled, or deleted. A paused search silently adds matches received during that time to its baseline list; when re-enabled, it does not emit bulk/delayed notifications for older listings.

## Email settings

Enter your SMTP details in the `.env` file. If you use Gmail, enable two-step verification on your account and create a Google App Password.

```dotenv
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=ornek@gmail.com
SMTP_PASSWORD=uygulama_sifresi
EMAIL_TO=bildirimlerin_gidecegi_adres@gmail.com
EMAIL_FROM_NAME=Job Finder Radar
LIVE_SCAN=1
```

For GitHub Actions, add repository secrets under **Settings → Secrets and variables → Actions**: `SMTP_USER`, `SMTP_PASSWORD`, and `EMAIL_TO` are required. `SMTP_HOST` and `SMTP_PORT` are optional; they default to Gmail (`smtp.gmail.com`, port `587`). Set them only when you use another SMTP provider.

## Receiving CV-matching listings by email

Open your CV, select and copy all text, and paste it into a secret named `CV_TEXT` in the same place (up to 48 KB).
Skills are extracted from this text on each scan; update the secret whenever your CV changes.

Optional: `CV_NAME` (cover letter signature), `CV_SKILLS` (additional unrecognized skills, comma-separated).

Only matching listings are emailed, along with a ready-to-use cover letter and application link.
This information is not written to files or logs. Do not commit your CV file to the repository. You submit the application yourself.

## Settings and adding new sources

- Keywords, excluded keywords, preferred cities, and minimum score are managed in `config.yaml`.
- Company career pages are defined under `sources.defense_companies`. Specify the sector by adding `category: "savunma"` or `category: "genel"` to each source; if omitted, the listing is classified as general as a safe default. The defense bonus and minimum score exception apply only to sources explicitly tagged as defense.
- Remote job APIs can be toggled under `sources.remote_apis`.
- Lever and Greenhouse boards are defined under `sources.ats_boards.lever` and `sources.ats_boards.greenhouse`. Lever requires `name` and `slug`; Greenhouse requires `name` and `board_token`. Add optional `region: "eu"` for European Lever boards. Verify slug/token values on the official career page.
- A new custom scraper can be added under `src/scrapers/` by subclassing `src/scrapers/base.py`.

## Privacy and data retention

- `.env`, `applicant_profile.json`, and `browser_profile/` stay local and must not be added to the repository.
- `data/jobs.json` published to GitHub Pages contains only listing information. Application status, personal notes, and email-sent flags are not exported.
- The automated scan database is stored in the GitHub Actions cache using the `job-db-v3-` prefix. `data/jobs.db` is excluded by `.gitignore` and is not present in the current `main` tree; only public listing/report outputs (`data/jobs.json` and `data/latest_report.html`) are committed. Each scan attempts to restore a compatible cache, validates SQLite integrity and the expected table/column schema when a database is available, then saves a per-run cache snapshot after scanning. If no cache is available, the workflow creates a fresh database. To confirm restoration for a particular run, inspect the **Cache restore result and SQLite integrity** step and look for `Actions cache bulundu:`. On manual **workflow_dispatch** runs, email notifications are off by default; scheduled scans retain existing email behavior.
- Because the repository is public, a database file that was committed in the past may remain available through older commit history even after it is deleted from the current branch.

**Optional history cleanup:** The repository includes a guarded workflow named **Purge historical SQLite database snapshots** under GitHub Actions. Run it from `main` only when you are ready to rewrite Git history:
1. Open **Actions → Purge historical SQLite database snapshots → Run workflow**.
2. Enter the exact confirmation text `PURGE JOBS DB HISTORY`.
3. The workflow mirror-clones all advertised branches and tags, removes `data/jobs.db` from reachable history, force-updates every branch/tag, and verifies the rewritten refs.
4. After it completes, discard old local clones and clone the repository again. Existing bookmarks and old commit links may no longer work; coordinate with anyone holding a local clone.

This changes commit hashes across the repository and is not reversible through a normal push. Back up any unpushed work first. GitHub may retain internal pull-request refs or cached views that are not writable through branch/tag pushes; contact GitHub Support if the historical file contained sensitive information. The presence of the file in history does not by itself establish that it contained personal application notes.

## Auto-apply safety

The application assistant does not ask for passwords and never clicks the final Submit Application step automatically. Before submitting an application, review the form fields, additional questions, and the CV to be uploaded. The Playwright component is optional:

```bash
pip install -r requirements-assistant.txt
playwright install chromium
```

To use your own profile, copy `applicant_profile.example.json` to `applicant_profile.json` and enter your details.

## Profile-based job matching

To rank listings in the local database according to candidate skills:

1. Copy `applicant_profile.example.json` as `applicant_profile.json`.
2. Update the `skills` field with your own skills. You can separate multiple skills with commas.
3. After scanning listings, run:
```bash
python main.py recommend --limit 20
```

Optional parameters:

```bash
python main.py recommend --profile applicant_profile.json --min-match 25 --limit 10
```

The matcher gives higher weight to skills found in the title than in the description, normalizes Turkish characters, and shows matched skills individually. This method is explainable keyword matching; it is not a semantic AI evaluation or a hiring probability estimate. The profile file stays local and is not committed to Git.

## Running the live AI career assistant

The AI integration runs as a local service so that your API key is not placed in the browser or the GitHub repository. The service listens only on `127.0.0.1` and also serves the web interface.

1. Create an API key on OpenAI Platform and check your API usage/billing settings.
2. Copy `.env.example` to `.env`.
3. Enter your own key in the `OPENAI_API_KEY` field in your local `.env` file. Do not add the key to GitHub, HTML, or screenshots.
4. `OPENAI_MODEL` defaults to `gpt-6-luna`; you can enter another Responses API model available on your account.
5. Install dependencies and start the service:
```bash
pip install -r requirements.txt
python ai_server.py
```
6. Open `http://127.0.0.1:8765` in your browser. Profile information you use on GitHub Pages is stored separately in that origin's browser storage; you may need to re-enter your name, email, and phone fields. On a listing card, go to Cover Letter → AI Career Assistant; check the sharing confirmation box and start the analysis.

## Backing up and migrating the candidate profile

The **Download Profile JSON** and **Upload Profile Backup** buttons in the Settings tab can be used to move browser profiles across different origins such as GitHub Pages and localhost. First export the profile from the old address, then import the file at the new address. The backup contains only candidate profile fields; it does not transfer listings, API keys, CV files, or application history. Importing replaces existing profile fields after your confirmation. If the file contains a name, email, or phone number, store it privately and do not commit it to Git.

## GitHub Actions automation view

The automation panel in the Settings tab reads the latest run of the job scan workflow and the test workflow separately from the public GitHub Actions API. Status, run time in Turkey time, trigger type, and run number are displayed. The **Refresh Status** button re-queries both workflows. If the API is unreachable, the panel does not fabricate a successful status; it clearly reports the access issue. It also links to the Actions page for manual runs and detailed history.

## Full application backup and restore

The **Download Full Backup** and **Restore from Backup** features in the Settings tab are designed to transfer application data across browsers/devices and protect against local data loss. The versioned JSON backup includes listings, notes, application history, follow-up dates, matching settings, candidate profile, preparation list, company application flags, favorite/hidden listing lists, saved searches, notifications, and alternative application links across sources.

- Export includes only permitted fields. API keys, CV files, and raw CV text are not added to the backup.
- Favorite and hidden listing flags are also exported; if these fields are absent in older full backups, the existing browser flags are preserved.
- Before importing, JSON format, the 8 MB file limit, listing IDs, statuses, dates, link protocols, and field lengths are validated.
- Only HTTP/HTTPS links are accepted. Addresses such as `javascript:`, duplicate IDs, and malformed date fields are rejected.
- Before restoring, it explains that existing data will be replaced and requests user confirmation. If writing to browser storage fails, it attempts to restore the previous values.
- Legacy `{ jobs, config }` JSON backups are also supported. In this format, the profile, preparation list, company flags, saved searches, and notifications are preserved.
- If an earlier full backup version lacks saved search/notification fields, those existing values in the current browser are preserved.

**Privacy:** A full backup may contain a name, email, phone number, personal notes, and application history. Do not upload the file to GitHub, a public channel, or a shared folder. The backup is created locally and is not sent to any application server. Store it only on your own trusted devices.

### What information is sent to AI?

Only when you explicitly start an analysis request are the selected listing's title/company/location/description along with profile skills/education and an optional brief experience/project summary sent to the OpenAI Responses API. Name, email, phone number, listing URL, or the CV file itself are not included as separate fields in the request. In addition, email, phone, and URL patterns inside all free-text fields sent to the model are masked beforehand; because automated masking may not catch every identifier, do not write personal information in these fields.

The API key stays inside `.env`; the server binds only to `127.0.0.1`. The service validates expected localhost Host/Origin values and limits POST bodies to a maximum of 16 KB even when no Content-Length header is present. The API request uses `store: false`, but this setting does not mean OpenAI's applicable service/data policies or potential security/abuse logs are eliminated. Review OpenAI's current [API data policies](https://platform.openai.com/docs/guides/your-data). Separate confirmation is requested before sending data to AI for each analysis. The service accepts at most 5 requests per 10 minutes per device/IP. Results are not saved to the application database or `localStorage`.

This integration may incur API usage charges; a ChatGPT subscription does not substitute for API credits. AI evaluation is not a hiring decision or guarantee of success. Always review the cover letter before sending it.

**Note:** GitHub Pages hosts only static files and cannot hold secret API keys. For AI features, run the local server in this repository and open the interface from the localhost address above. If the local server is stopped, the AI button will not work.

## Per-listing application assistant

The **Cover Letter** button on a listing card compares technical requirements recognized in the title and description against the skills in the candidate profile. The modal shows matched skills, requirements not verified in the profile, and the skill coverage ratio. Missing skills can be added to the preparation list. Turkish and English cover letter drafts are generated and can be edited by the user.

This feature currently does not use an external LLM/AI service. It is a catalog-based, deterministic comparison; it does not infer requirements not present in the listing text and is designed not to fabricate claims about candidate experience that are not in the profile. The skill coverage percentage is not a hiring probability. The draft should be reviewed by the candidate before sending.

## Application history and interview tracking

The **History** button on a listing card opens a dated timeline for each application. General notes, application submissions, interviews, technical interviews, HR interviews, job offers, offer acceptances, and rejections can be added as separate entries. Interview and feedback notes can be written on entries.

Application, interview, and offer dates are displayed on the listing card; offer and acceptance are separate stages on Kanban. Changes to applied/interview/offer/accepted/rejected made from the status dropdown are also automatically recorded in the timeline. The Kanban summary counts process stages; CSV export includes application, interview, and offer dates along with outcome notes and history records.

Like listings, timeline entries are stored only in the current browser's `localStorage`. Up to the 100 most recent history entries are kept per listing. Listings without older records are not backfilled with fake entries.

## Application follow-up dates and calendar

Using the **Follow-up date** button on a listing card or Kanban column, you can set a separate check-in, interview prep, or re-contact date for each listing. The application tracking screen separately counts overdue items, items due today, items within the next 7 days, and later dates, displaying the first 8 upcoming follow-up records. On Job Radar, you can filter overdue, due today, and 7-day follow-ups with one click. Dates are also included in CSV export.

The card's calendar button downloads the saved follow-up date as an all-day `.ics` event. If no date is set yet, the next day is used. Like other application data in the app, follow-up dates are stored only in this browser's `localStorage`. No automatic notifications are sent while the app is closed; you can add the downloaded calendar event to your calendar app.

## Extracting skills from CV

The **Extract Skills from CV** section in the Settings tab processes PDF and DOCX files in the browser. PDF text extraction uses PDF.js and DOCX text extraction uses Mammoth.js. Recognized technical skills are shown as a selectable list; the user selects items to add to profile skills and saves. A detected email address is suggested if the profile email field is empty.

- CV file contents are not sent to any backend or GitHub.
- Raw CV text and the file itself are not saved to `localStorage` by the application.
- Files up to 10 MB and the first 50 pages of a PDF are processed.
- OCR for image-based/scanned PDFs is not included in this version; documents without a text layer must be filled in manually.
- Skill extraction is keyword scanning over known skill names; it is not an AI model that semantically evaluates the entire CV.

## Tests

On every push and pull request, `.github/workflows/tests.yml` runs Python tests. The scan workflow also runs the same tests before live scanning.

## Company Directory

The "Platform Search" tab includes career pages across industries (`data/companies.json`) and ready-made LinkedIn, Kariyer.net, Indeed, and Youthall searches based on profile skills. To add a new company, enter `name`, `sector`, `city`, and `url` fields (and `email` if available) in the file. Applications are not submitted automatically.

## Remote job listing sources

The scanner combines six public remote-job feeds. Each source can be enabled or disabled independently in `config.yaml`; one source failing does not stop the others.

- **Remotive:** Public software-development jobs JSON feed.
- **Jobicy:** Public jobs JSON feed. The default `geo=anywhere,europe` query requests worldwide and Europe listings; the source applies its own publication delay.
- **Remote OK:** Public JSON feed. The configured `programming` and `devops` tags are applied locally after downloading the feed.
- **Himalayas:** Public search API with configurable search terms. Search results are interleaved round-robin so the first query cannot consume the full source limit; short non-empty pages are followed up to `himalayas_max_pages_per_query`. The main **Apply** button uses the API's `applicationLink` unchanged; a separate visible **Himalayas** source link opens the source job page from `guid` (or the Himalayas home page if the feed omits a usable job URL). Expired records are discarded.
- **We Work Remotely:** Official public RSS feed for remote programming jobs. Links point to the original We Work Remotely job pages; expired and malformed records are discarded.
- **Arbeitnow:** Public jobs JSON API. The default `arbeitnow_remote_only: true` setting admits only records that the source explicitly marks as remote. The scanner follows the API's `links.next` pagination URL after validating its HTTPS host and endpoint path; `arbeitnow_max_pages` caps requests per scan. Set remote-only to `false` to include other locations.

Source labels are retained on job cards and source links are stored separately so a merged listing can still expose links from multiple sources. Descriptions are converted from HTML to plain text and bounded before storage. Records with a missing title/company, an unsafe URL, expired status where available, or invalid API structure are skipped or reported as source warnings.

You can manage feeds in `sources.remote_apis`:

| Setting | Purpose |
|---|---|
| `remotive_enabled`, `jobicy_enabled`, `remoteok_enabled` | Toggle the original JSON feeds |
| `himalayas_enabled`, `weworkremotely_enabled`, `arbeitnow_enabled` | Toggle the additional feeds |
| `jobicy_geo`, `remoteok_tags`, `himalayas_queries` | Source-specific query filters |
| `*_limit` | Per-source maximum number of listings |
| `weworkremotely_feed` | WWR RSS feed URL; only the official host is accepted |
| `arbeitnow_remote_only` | Keep only explicitly remote Arbeitnow records by default |
| `himalayas_max_pages_per_query` | Maximum search pages per Himalayas query (1–5; default 2) |
| `arbeitnow_max_pages` | Maximum Arbeitnow API pages per scan (1–10; default 5) |

The scanner validates each source's expected host and URL form before storing links. Pagination is bounded to avoid unexpectedly long scans; a malformed, cyclic or off-host next-page link is never followed. Himalayas application links are not rewritten. For all sources, remote work does not automatically mean that an employer accepts applicants from Turkey; check location, work authorization and visa requirements on the source's application page.

### Duplicate handling

Duplicate detection uses two conservative checks:

1. Exact listing URLs are canonicalized for comparison by ignoring common analytics parameters such as `utm_*`, `fbclid` and `gclid`. The URL presented to the applicant is never rewritten.
2. When source URLs differ, the existing strict company/title/location and description-similarity check is still required.

An exact URL match is merged only when the normalized company name also matches. Every discovered source URL is preserved in the source-link history. The SQLite migration adds the comparison key and backfills it for older databases without deleting or rewriting existing application links.

### Pinned Python dependencies

`requirements.in` records the direct Python dependencies. `requirements.txt` is the fully version-pinned runtime/test environment used by GitHub Actions. The optional browser-assistant dependencies in `requirements-assistant.txt` are pinned separately.

When intentionally upgrading packages, update `requirements.in`, regenerate the resolved `requirements.txt` with `pip-compile`, update the optional assistant pins when needed, then run the Python and Browser E2E workflows before merging. The dependency-lock tests reject unpinned or duplicate entries.

## Private cloud backup (Supabase)

Optional cloud backup requires your own Supabase project; the application does not provide a database on your behalf.

1. In the Supabase SQL Editor, run [supabase/migrations/20270102_create_application_backups.sql](supabase/migrations/20270102_create_application_backups.sql).
2. Enable the Email provider in Authentication and add your full GitHub Pages URL to URL Configuration / Redirect URLs (e.g., `https://<kullanici>.github.io/Job-Finder-Radar/`).
3. Copy the Project URL and **publishable key** (public `anon` key in older projects) from Project Settings / API.
4. In the app, go to Settings → Candidate Profile, enter these values, and click **Save Connection**. Never enter `service_role` or `sb_secret_` keys into the browser.
5. Sign in via email link. After checking explicit consent, click **Back Up to Cloud** or **Restore from Cloud**.

The backup may contain the candidate profile, listings, application notes/history, follow-up dates, saved searches, and preparation list. No automatic sync is performed. Restoring replaces local records with the backup data after confirmation. RLS policies restrict each account to its own `auth.uid()` row only. The publishable/anon key in the browser is not secret; data access is restricted by database Row Level Security policies. Backups are stored in your Supabase project and are governed by that project's retention/privacy settings.

Cloud operations will not work until the Supabase project, migration, email provider, and redirect URL setup are completed.

## Location eligibility check from Turkey

Listing cards display three distinct signals regarding eligibility from Turkey based on location information provided by sources:

- **Location: Turkey / worldwide** — the location field contains Turkey, a city in Turkey, or an explicit worldwide/anywhere/global indicator.
- **Turkey location restriction** — the source location field is limited to another specific country or an explicit region such as US/UK/EU/EEA/North America only.
- **Verify country eligibility** — labels like Europe, EMEA, Asia, or just Remote do not prove that Turkey is covered. If the description mentions country-specific right-to-work/authorization requirements or signals that visa sponsorship is not offered, the listing also remains in this group; the system does not assume the user's actual work authorization status.

These statuses can be selected separately in the Radar filter. This indicator is not a work/residence permit determination and does not guarantee eligibility. In particular, work authorization, visa sponsorship, residency, and employer country policies must be verified on each listing's own application page. Conditions that are not explicitly stated are not automatically treated as eligible.

Explicit location restrictions (e.g., Remote - United States, US Only, or "must be based in Germany") are flagged as **Turkey location restriction**. Explicitly labeled location fields inside descriptions such as `Location: India-Remote` are also considered; casual mentions of companies/countries do not count as location restrictions. Work-authorization/sponsorship statements such as "Authorized/eligible/right to work in [country]", "visa sponsorship is not available", and "we don't sponsor visas" do not produce an automated legal verdict; they are placed under **Verify country eligibility**. This keeps geographic restrictions, employer sponsorship policy, and candidate personal work authorization separate.

## Visa sponsorship and work authorization signals

Listing cards scan explicit phrases in the listing title/description and show visa and work authorization status with a separate badge:

- **Visa sponsorship stated:** Contains an explicit statement that the employer offers visa/work permit sponsorship or support.
- **Visa sponsorship not offered:** Contains an explicit statement that the employer does not sponsor.
- **Existing work authorization required:** States that the candidate must already have the right/authorization to work; this alone does not prove the employer does not sponsor.
- **Verify visa condition:** The text contains conflicting signals.
- **Visa condition not specified:** No explicit signal is found in the text; this does not mean sponsorship is unavailable.

These classes can be selected separately in the Radar filter. The **Turkey + Visa + Profile Match** sort considers the Turkey location signal first, then the visa/authorization signal, and finally saved profile match and listing score. Existing listing scores and profile match percentages are not changed.

This feature is keyword/phrase-based pre-screening; it does not verify the employer's current policy, a person's legal right to work, or whether sponsorship will actually be provided. No visa/permit decisions are made automatically. Verify conditions on the official application page before applying.

### Scope of listing descriptions

For listings from Remotive, Jobicy, and Remote OK, the first 5,000 cleaned characters of the full description are stored whenever possible (summary field up to 6,000 characters). For Jobicy, the full description is preferred over the short excerpt when available. This reduces the chance of losing statements such as visa sponsorship, work authorization, and country requirements that appear later in the listing. If the source itself provides an incomplete description, the app does not claim to fill in the missing text.

## Listing filters

Filter by city, company, level, work mode, and date added; favorites and "Not interested".
Level and work mode are inferred from the listing text. Selections are stored only in that browser.

## Author & Contact

**Haluk Can Sarıöz** — System & Test Engineer @ TÜBİTAK BİLGEM

- [Portfolio](https://halukcansarioz.github.io/)
- [LinkedIn](https://www.linkedin.com/in/halukcan-sar%C4%B1%C3%B6z/)
- [GitHub](https://github.com/halukcansarioz)
- [X](https://x.com/OzHalukcan)
- [Email](mailto:halukcansarioz19@gmail.com)
