import json
import sqlite3
from pathlib import Path
from typing import Dict, List, Tuple
from datetime import datetime, timedelta, timezone
from .models import JobPosting
from .deduplication import are_duplicate_postings, build_duplicate_key, build_url_key, normalize_company
from .text_normalization import repair_utf8_mojibake

VALID_STATUSES = ("yeni", "incelendi", "kaydedildi", "basvuruldu", "mulakat", "teklif", "kabul", "red")
FRESH_LISTING_DAYS = 30

# Bu alanlar GitHub Pages tarafından herkese açık iş ilanı akışında kullanılır.
# Kullanıcıya ait başvuru durumu, notlar ve bildirim bilgileri dışarı aktarılmaz.
PUBLIC_JOB_FIELDS = (
    "job_id",
    "title",
    "company",
    "source",
    "url",
    "location",
    "category",
    "listing_type",
    "summary",
    "score",
    "discovered_at",
    "published_at",
    "expires_at",
    "last_seen_at",
    "availability",
    "availability_checked_at",
    "availability_http_status",
    "source_links",
)


class JobStorage:
    def __init__(self, db_path: Path, max_listing_age_days: int = 90) -> None:
        self.db_path = Path(db_path)
        try:
            self.max_listing_age_days = max(1, min(int(max_listing_age_days), 3650))
        except (TypeError, ValueError):
            self.max_listing_age_days = 90
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    company TEXT NOT NULL,
                    source TEXT NOT NULL,
                    url TEXT NOT NULL,
                    location TEXT,
                    category TEXT,
                    listing_type TEXT NOT NULL DEFAULT 'job',
                    summary TEXT,
                    score INTEGER DEFAULT 0,
                    status TEXT DEFAULT 'yeni',
                    notes TEXT DEFAULT '',
                    notified INTEGER DEFAULT 0,
                    availability TEXT NOT NULL DEFAULT 'unknown',
                    availability_checked_at TEXT,
                    availability_http_status INTEGER,
                    availability_not_found_count INTEGER NOT NULL DEFAULT 0,
                    dedupe_key TEXT,
                    url_key TEXT,
                    last_seen_at TEXT NOT NULL DEFAULT '',
                    discovered_at TEXT NOT NULL,
                    published_at TEXT,
                    expires_at TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS job_sources (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id TEXT NOT NULL,
                    source TEXT NOT NULL DEFAULT '',
                    url TEXT NOT NULL,
                    first_seen_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL,
                    UNIQUE(job_id, url)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS scan_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    scanned_at TEXT NOT NULL,
                    total_found INTEGER NOT NULL,
                    new_added INTEGER NOT NULL,
                    errors TEXT DEFAULT ''
                )
                """
            )

            # Backward-compatible migration for databases created before link verification.
            columns = {
                row["name"] for row in conn.execute("PRAGMA table_info(jobs)").fetchall()
            }
            migrations = {
                "listing_type": "TEXT NOT NULL DEFAULT 'job'",
                "availability": "TEXT NOT NULL DEFAULT 'unknown'",
                "availability_checked_at": "TEXT",
                "availability_http_status": "INTEGER",
                "availability_not_found_count": "INTEGER NOT NULL DEFAULT 0",
                "dedupe_key": "TEXT",
                "url_key": "TEXT",
                "last_seen_at": "TEXT NOT NULL DEFAULT ''",
                "published_at": "TEXT",
                "expires_at": "TEXT",
            }
            for column, definition in migrations.items():
                if column not in columns:
                    conn.execute(f"ALTER TABLE jobs ADD COLUMN {column} {definition}")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_dedupe_key ON jobs(dedupe_key)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_url_key ON jobs(url_key)")

            # Classify old pseudo-records before they can be emailed or recommended.
            conn.execute(
                "UPDATE jobs SET listing_type = 'search_link' "
                "WHERE listing_type = 'job' AND category = 'platform'"
            )
            conn.execute(
                """
                UPDATE jobs
                SET listing_type = 'career_portal', category = 'portal', score = 0
                WHERE listing_type = 'job'
                  AND (
                    title LIKE '%Açık Pozisyonlar Portalı%'
                    OR summary LIKE '%kariyer sayfasını doğrudan açıp başvurabilirsiniz%'
                    OR (
                      LOWER(TRIM(title)) = 'all positions'
                      AND (
                        LOWER(url) LIKE 'https://jobs.lever.co/%'
                        OR LOWER(url) LIKE 'https://jobs.eu.lever.co/%'
                      )
                    )
                  )
                """
            )

            # Backfill keys and primary source links for databases created by older versions.
            for row in conn.execute("SELECT job_id, company, title, location, source, url, discovered_at, dedupe_key, url_key, summary FROM jobs").fetchall():
                legacy_summary = row["summary"] or ""
                repaired_summary = repair_utf8_mojibake(legacy_summary)
                if repaired_summary != legacy_summary:
                    conn.execute(
                        "UPDATE jobs SET summary = ? WHERE job_id = ?",
                        (repaired_summary, row["job_id"]),
                    )
                key = row["dedupe_key"] or build_duplicate_key(dict(row))
                if key and not row["dedupe_key"]:
                    conn.execute("UPDATE jobs SET dedupe_key = ? WHERE job_id = ?", (key, row["job_id"]))
                url_key = row["url_key"] or build_url_key(row["url"])
                if url_key and not row["url_key"]:
                    conn.execute("UPDATE jobs SET url_key = ? WHERE job_id = ?", (url_key, row["job_id"]))
                if row["url"]:
                    # Legacy databases cannot recover the exact first scan time.
                    # Keep existing source history intact; seed only missing links.
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO job_sources(
                            job_id, source, url, first_seen_at, last_seen_at
                        ) VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            row["job_id"], row["source"] or "", row["url"],
                            row["discovered_at"], row["discovered_at"],
                        ),
                    )

            # Backfill the aggregate timestamp once. Normal scans will thereafter
            # write the actual observation time instead of the listing publication date.
            conn.execute(
                """
                UPDATE jobs
                SET last_seen_at = COALESCE(
                    NULLIF(last_seen_at, ''),
                    (SELECT MAX(last_seen_at) FROM job_sources WHERE job_id = jobs.job_id),
                    discovered_at
                )
                WHERE last_seen_at IS NULL OR last_seen_at = ''
                """
            )

    @staticmethod
    def _record_source_link(conn, job_id: str, source: str, url: str, first_seen_at: str, last_seen_at: str) -> None:
        if not url:
            return
        conn.execute(
            """
            INSERT INTO job_sources(job_id, source, url, first_seen_at, last_seen_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(job_id, url) DO UPDATE SET
                source = excluded.source,
                last_seen_at = excluded.last_seen_at
            """,
            (job_id, source or "", url, first_seen_at, last_seen_at),
        )

    @classmethod
    def _record_job_links(cls, conn, job: JobPosting, job_id: str, observed_at: str) -> None:
        """Persist the application URL plus any separate visible source-attribution URL."""
        cls._record_source_link(
            conn, job_id, job.source, job.url, observed_at, observed_at,
        )
        source_url = str(getattr(job, "source_url", "") or "").strip()
        if source_url and source_url != job.url:
            cls._record_source_link(
                conn, job_id, job.source, source_url, observed_at, observed_at,
            )

    @staticmethod
    def _attach_source_links(conn, rows):
        jobs = [dict(row) for row in rows]
        if not jobs:
            return jobs
        job_ids = [job["job_id"] for job in jobs]
        placeholders = ",".join("?" for _ in job_ids)
        links = conn.execute(
            f"SELECT job_id, source, url, first_seen_at, last_seen_at FROM job_sources WHERE job_id IN ({placeholders}) ORDER BY source, url",
            job_ids,
        ).fetchall()
        grouped = {}
        for link in links:
            grouped.setdefault(link["job_id"], []).append({
                "source": link["source"],
                "url": link["url"],
                "first_seen_at": link["first_seen_at"],
                "last_seen_at": link["last_seen_at"],
            })
        for job in jobs:
            job["source_links"] = grouped.get(job["job_id"], [])
        return jobs

    def upsert_jobs(self, jobs: List[JobPosting]) -> List[JobPosting]:
        """Insert new postings and attach conservative cross-source duplicates."""
        new_jobs: List[JobPosting] = []
        observed_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._connect() as conn:
            for job in jobs:
                job_data = {
                    "company": job.company,
                    "title": job.title,
                    "location": job.location,
                    "summary": job.summary,
                }
                dedupe_key = build_duplicate_key(job_data)
                url_key = build_url_key(job.url)
                current = conn.execute(
                    "SELECT job_id FROM jobs WHERE job_id = ?", (job.job_id,)
                ).fetchone()

                if current is not None:
                    conn.execute(
                        """
                        UPDATE jobs
                        SET title = ?,
                            company = ?,
                            source = ?,
                            url = ?,
                            location = ?,
                            listing_type = ?,
                            summary = ?,
                            score = ?,
                            category = ?,
                            dedupe_key = ?,
                            url_key = ?,
                            last_seen_at = ?,
                            published_at = COALESCE(?, published_at),
                            expires_at = COALESCE(?, expires_at)
                        WHERE job_id = ?
                        """,
                        (
                            job.title, job.company, job.source, job.url, job.location,
                            job.listing_type, job.summary, job.score, job.category,
                            dedupe_key, url_key, observed_at,
                            job.published_at or None, job.expires_at or None, job.job_id,
                        ),
                    )
                    self._record_job_links(conn, job, job.job_id, observed_at)
                    continue

                # First catch exact posting URLs whose only differences are analytics
                # parameters (utm_source, fbclid, etc.). The displayed/apply URL itself
                # is never modified. Require the same normalized employer to avoid
                # merging a recycled URL belonging to a different company.
                url_canonical = None
                if url_key:
                    url_candidates = conn.execute(
                        "SELECT job_id, company FROM jobs WHERE url_key = ? ORDER BY discovered_at ASC",
                        (url_key,),
                    ).fetchall()
                    incoming_company = normalize_company(job.company)
                    for candidate in url_candidates:
                        if (
                            candidate["job_id"] != job.job_id
                            and incoming_company
                            and incoming_company == normalize_company(candidate["company"])
                        ):
                            url_canonical = candidate
                            break

                if url_canonical is not None:
                    canonical_id = url_canonical["job_id"]
                    self._record_job_links(conn, job, canonical_id, observed_at)
                    if job.source == "Himalayas":
                        # When a Himalayas listing is merged into an existing record,
                        # keep its API applicationLink as the primary Apply action.
                        conn.execute(
                            "UPDATE jobs SET source = ?, url = ?, url_key = ? WHERE job_id = ?",
                            (job.source, job.url, url_key, canonical_id),
                        )
                    conn.execute(
                        """
                        UPDATE jobs
                        SET score = MAX(score, ?),
                            last_seen_at = ?,
                            published_at = COALESCE(?, published_at),
                            expires_at = COALESCE(?, expires_at)
                        WHERE job_id = ?
                        """,
                        (
                            job.score, observed_at,
                            job.published_at or None, job.expires_at or None,
                            canonical_id,
                        ),
                    )
                    continue

                canonical = None
                if dedupe_key:
                    candidates = conn.execute(
                        """
                        SELECT job_id, company, title, location, summary
                        FROM jobs
                        WHERE dedupe_key = ?
                        ORDER BY discovered_at ASC
                        """,
                        (dedupe_key,),
                    ).fetchall()
                    for candidate in candidates:
                        if are_duplicate_postings(dict(candidate), job_data):
                            canonical = candidate
                            break

                if canonical is not None:
                    canonical_id = canonical["job_id"]
                    self._record_job_links(conn, job, canonical_id, observed_at)
                    if job.source == "Himalayas":
                        # When a Himalayas listing is merged into an existing record,
                        # keep its API applicationLink as the primary Apply action.
                        conn.execute(
                            "UPDATE jobs SET source = ?, url = ?, url_key = ? WHERE job_id = ?",
                            (job.source, job.url, url_key, canonical_id),
                        )
                    conn.execute(
                        """
                        UPDATE jobs
                        SET score = MAX(score, ?),
                            last_seen_at = ?,
                            published_at = COALESCE(?, published_at),
                            expires_at = COALESCE(?, expires_at)
                        WHERE job_id = ?
                        """,
                        (
                            job.score, observed_at,
                            job.published_at or None, job.expires_at or None,
                            canonical_id,
                        ),
                    )
                    continue

                conn.execute(
                    """
                    INSERT INTO jobs (
                        job_id, title, company, source, url, location,
                        category, listing_type, summary, score, status, dedupe_key,
                        url_key, discovered_at, last_seen_at, published_at, expires_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        job.job_id,
                        job.title,
                        job.company,
                        job.source,
                        job.url,
                        job.location,
                        job.category,
                        job.listing_type,
                        job.summary,
                        job.score,
                        job.status,
                        dedupe_key,
                        url_key,
                        job.discovered_at,
                        observed_at,
                        job.published_at or None,
                        job.expires_at or None,
                    ),
                )
                self._record_job_links(conn, job, job.job_id, observed_at)
                new_jobs.append(job)
        return new_jobs

    def log_scan(self, total_found: int, new_added: int, errors: List[str]) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO scan_logs (scanned_at, total_found, new_added, errors) VALUES (?, ?, ?, ?)",
                (
                    datetime.now(timezone.utc).isoformat(),
                    total_found,
                    new_added,
                    " | ".join(errors),
                ),
            )

    def mark_notified(self, job_ids: List[str]) -> None:
        if not job_ids:
            return
        with self._connect() as conn:
            conn.executemany(
                "UPDATE jobs SET notified = 1 WHERE job_id = ?",
                [(jid,) for jid in job_ids],
            )

    def list_unnotified_jobs(self, limit: int = 40) -> List[Dict]:
        """E-postası henüz başarıyla gönderilmemiş ilanları öncelik sırasıyla döndürür."""
        safe_limit = max(0, min(int(limit), 5000))
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM jobs
                WHERE notified = 0
                  AND listing_type = 'job'
                  AND last_seen_at >= ?
                  AND (published_at IS NULL OR published_at = '' OR published_at >= ?)
                  AND (expires_at IS NULL OR expires_at = '' OR expires_at > ?)
                ORDER BY score DESC, discovered_at DESC
                LIMIT ?
                """,
                (
                    self._freshness_cutoff(),
                    self._publication_cutoff(),
                    self._utc_now_iso(),
                    safe_limit,
                ),
            ).fetchall()
            return self._attach_source_links(conn, rows)

    @staticmethod
    def _freshness_cutoff() -> str:
        return (
            datetime.now(timezone.utc) - timedelta(days=FRESH_LISTING_DAYS)
        ).isoformat(timespec="seconds")

    def _publication_cutoff(self) -> str:
        return (
            datetime.now(timezone.utc) - timedelta(days=self.max_listing_age_days)
        ).isoformat(timespec="seconds")

    @staticmethod
    def _utc_now_iso() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    def list_recent_jobs(self, limit: int = 200) -> List[Dict]:
        """Return recently observed listings that are not source-dated stale or expired."""
        safe_limit = max(0, min(int(limit), 5000))
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM jobs
                WHERE score >= 0
                  AND listing_type != 'search_link'
                  AND last_seen_at >= ?
                  AND (published_at IS NULL OR published_at = '' OR published_at >= ?)
                  AND (expires_at IS NULL OR expires_at = '' OR expires_at > ?)
                ORDER BY score DESC, discovered_at DESC
                LIMIT ?
                """,
                (
                    self._freshness_cutoff(),
                    self._publication_cutoff(),
                    self._utc_now_iso(),
                    safe_limit,
                ),
            ).fetchall()
            return self._attach_source_links(conn, rows)

    def list_jobs(
        self,
        status: str = "",
        category: str = "",
        min_score: int = 0,
        search: str = "",
        limit: int = 200,
        availability: str = "",
    ) -> List[Dict]:
        query = "SELECT * FROM jobs WHERE score >= ? AND listing_type != 'search_link'"
        params: List = [min_score]
        if status:
            query += " AND status = ?"
            params.append(status)
        if category:
            query += " AND category = ?"
            params.append(category)
        if search:
            query += " AND (LOWER(title) LIKE ? OR LOWER(company) LIKE ? OR LOWER(location) LIKE ?)"
            like = f"%{search.lower()}%"
            params.extend([like, like, like])
        if availability in {"unknown", "active", "suspected_closed", "closed", "unreachable"}:
            query += " AND availability = ?"
            params.append(availability)
        query += " ORDER BY score DESC, discovered_at DESC LIMIT ?"
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return self._attach_source_links(conn, rows)

    def list_jobs_needing_availability_check(
        self, limit: int = 15, checked_before: str = ""
    ) -> List[Dict]:
        safe_limit = max(1, min(int(limit), 100))
        cutoff = checked_before or datetime.now(timezone.utc).isoformat()
        publication_cutoff = self._publication_cutoff()
        now = self._utc_now_iso()
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT job_id, url
                FROM jobs
                WHERE listing_type = 'job'
                  AND availability != 'closed'
                  AND (published_at IS NULL OR published_at = '' OR published_at >= ?)
                  AND (expires_at IS NULL OR expires_at = '' OR expires_at > ?)
                  AND (availability_checked_at IS NULL OR availability_checked_at <= ?)
                ORDER BY
                    CASE WHEN availability_checked_at IS NULL THEN 0 ELSE 1 END,
                    availability_checked_at ASC,
                    score DESC
                LIMIT ?
                """,
                (publication_cutoff, now, cutoff, safe_limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def record_availability_check(self, job_id: str, result: Dict) -> str:
        outcome = result.get("availability", "unknown")
        if outcome not in {"active", "not_found", "unreachable", "unknown"}:
            outcome = "unknown"
        http_status = result.get("http_status")
        if not isinstance(http_status, int) or not 100 <= http_status <= 599:
            http_status = None
        checked_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

        with self._connect() as conn:
            row = conn.execute(
                "SELECT availability, availability_not_found_count FROM jobs WHERE job_id = ?",
                (job_id,),
            ).fetchone()
            if row is None:
                return "unknown"

            current = row["availability"] or "unknown"
            not_found_count = int(row["availability_not_found_count"] or 0)
            if outcome == "active":
                new_status = "active"
                not_found_count = 0
            elif outcome == "not_found":
                not_found_count += 1
                new_status = "closed" if not_found_count >= 2 else "suspected_closed"
            elif outcome == "unreachable":
                new_status = "suspected_closed" if current == "suspected_closed" else "unreachable"
            else:
                new_status = "suspected_closed" if current == "suspected_closed" else "unknown"

            conn.execute(
                """
                UPDATE jobs
                SET availability = ?,
                    availability_checked_at = ?,
                    availability_http_status = ?,
                    availability_not_found_count = ?
                WHERE job_id = ?
                """,
                (new_status, checked_at, http_status, not_found_count, job_id),
            )
        return new_status

    def export_json(self, output_path: Path, limit: int = 500) -> Path:
        """GitHub Pages için kişisel başvuru takibi alanları içermeyen JSON üretir."""
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        # Old listings stay in the local database for application-history
        # review, but disappear from public output after the freshness window.
        records = self.list_recent_jobs(limit=limit)
        public_jobs = [
            {field: job.get(field) for field in PUBLIC_JOB_FIELDS}
            for job in records
            if job.get("listing_type", "job") in {"job", "career_portal"}
        ]
        payload = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "stats": {
                "total": sum(1 for job in public_jobs if job.get("listing_type") == "job"),
                "career_portals": sum(1 for job in public_jobs if job.get("listing_type") == "career_portal"),
            },
            "jobs": public_jobs,
        }
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return out

    def update_status(self, job_id: str, new_status: str, notes: str | None = None) -> Tuple[bool, str]:
        """Update status; preserve notes unless the caller explicitly supplies a new value."""
        if new_status not in VALID_STATUSES:
            return False, f"Geçersiz durum: {new_status}"
        if notes is not None and not isinstance(notes, str):
            return False, "Not alanı metin olmalıdır."
        if notes is not None and len(notes) > 5000:
            return False, "Not alanı 5000 karakteri aşamaz."

        with self._connect() as conn:
            if notes is None:
                cur = conn.execute(
                    "UPDATE jobs SET status = ? WHERE job_id = ?",
                    (new_status, job_id),
                )
            else:
                cur = conn.execute(
                    "UPDATE jobs SET status = ?, notes = ? WHERE job_id = ?",
                    (new_status, notes, job_id),
                )
            if cur.rowcount == 0:
                return False, "İlan bulunamadı."
        return True, "Güncellendi."

    def stats(self) -> Dict:
        with self._connect() as conn:
            total = conn.execute(
                "SELECT COUNT(*) FROM jobs WHERE listing_type = 'job'"
            ).fetchone()[0]
            career_portals = conn.execute(
                "SELECT COUNT(*) FROM jobs WHERE listing_type = 'career_portal'"
            ).fetchone()[0]
            by_status = {
                r["status"]: r["cnt"]
                for r in conn.execute(
                    "SELECT status, COUNT(*) AS cnt FROM jobs WHERE listing_type = 'job' GROUP BY status"
                ).fetchall()
            }
            by_category = {
                r["category"]: r["cnt"]
                for r in conn.execute(
                    "SELECT category, COUNT(*) AS cnt FROM jobs WHERE listing_type = 'job' GROUP BY category"
                ).fetchall()
            }
            last_scan = conn.execute(
                "SELECT * FROM scan_logs ORDER BY id DESC LIMIT 1"
            ).fetchone()
            return {
                "total": total,
                "career_portals": career_portals,
                "by_status": by_status,
                "by_category": by_category,
                "last_scan": dict(last_scan) if last_scan else None,
            }
