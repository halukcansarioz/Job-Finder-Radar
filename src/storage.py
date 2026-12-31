import json
import sqlite3
from pathlib import Path
from typing import Dict, List, Tuple
from datetime import datetime, timezone
from .models import JobPosting

VALID_STATUSES = ("yeni", "incelendi", "kaydedildi", "basvuruldu", "mulakat", "teklif", "kabul", "red")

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
    "summary",
    "score",
    "discovered_at",
    "availability",
    "availability_checked_at",
    "availability_http_status",
)


class JobStorage:
    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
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
                    summary TEXT,
                    score INTEGER DEFAULT 0,
                    status TEXT DEFAULT 'yeni',
                    notes TEXT DEFAULT '',
                    notified INTEGER DEFAULT 0,
                    availability TEXT NOT NULL DEFAULT 'unknown',
                    availability_checked_at TEXT,
                    availability_http_status INTEGER,
                    availability_not_found_count INTEGER NOT NULL DEFAULT 0,
                    discovered_at TEXT NOT NULL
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
                "availability": "TEXT NOT NULL DEFAULT 'unknown'",
                "availability_checked_at": "TEXT",
                "availability_http_status": "INTEGER",
                "availability_not_found_count": "INTEGER NOT NULL DEFAULT 0",
            }
            for column, definition in migrations.items():
                if column not in columns:
                    conn.execute(f"ALTER TABLE jobs ADD COLUMN {column} {definition}")

    def upsert_jobs(self, jobs: List[JobPosting]) -> List[JobPosting]:
        new_jobs: List[JobPosting] = []
        with self._connect() as conn:
            for job in jobs:
                cur = conn.execute(
                    "SELECT job_id FROM jobs WHERE job_id = ?", (job.job_id,)
                )
                if cur.fetchone() is None:
                    conn.execute(
                        """
                        INSERT INTO jobs (
                            job_id, title, company, source, url, location,
                            category, summary, score, status, discovered_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            job.job_id,
                            job.title,
                            job.company,
                            job.source,
                            job.url,
                            job.location,
                            job.category,
                            job.summary,
                            job.score,
                            job.status,
                            job.discovered_at,
                        ),
                    )
                    new_jobs.append(job)
                else:
                    conn.execute(
                        """
                        UPDATE jobs
                        SET score = ?,
                            availability = CASE
                                WHEN availability IN ('closed', 'suspected_closed') THEN 'unknown'
                                ELSE availability
                            END,
                            availability_checked_at = CASE
                                WHEN availability IN ('closed', 'suspected_closed') THEN NULL
                                ELSE availability_checked_at
                            END,
                            availability_http_status = CASE
                                WHEN availability IN ('closed', 'suspected_closed') THEN NULL
                                ELSE availability_http_status
                            END,
                            availability_not_found_count = CASE
                                WHEN availability IN ('closed', 'suspected_closed') THEN 0
                                ELSE availability_not_found_count
                            END
                        WHERE job_id = ?
                        """,
                        (job.score, job.job_id),
                    )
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
                ORDER BY score DESC, discovered_at DESC
                LIMIT ?
                """,
                (safe_limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_jobs(
        self,
        status: str = "",
        category: str = "",
        min_score: int = 0,
        search: str = "",
        limit: int = 200,
        availability: str = "",
    ) -> List[Dict]:
        query = "SELECT * FROM jobs WHERE score >= ?"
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
            return [dict(r) for r in conn.execute(query, params).fetchall()]

    def list_jobs_needing_availability_check(
        self, limit: int = 15, checked_before: str = ""
    ) -> List[Dict]:
        safe_limit = max(1, min(int(limit), 100))
        cutoff = checked_before or datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT job_id, url
                FROM jobs
                WHERE availability != 'closed'
                  AND (availability_checked_at IS NULL OR availability_checked_at <= ?)
                ORDER BY
                    CASE WHEN availability_checked_at IS NULL THEN 0 ELSE 1 END,
                    availability_checked_at ASC,
                    score DESC
                LIMIT ?
                """,
                (cutoff, safe_limit),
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
        public_jobs = [
            {field: job.get(field) for field in PUBLIC_JOB_FIELDS}
            for job in self.list_jobs(limit=limit)
        ]
        payload = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "stats": {
                "total": len(public_jobs),
            },
            "jobs": public_jobs,
        }
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return out

    def update_status(self, job_id: str, new_status: str, notes: str = "") -> Tuple[bool, str]:
        if new_status not in VALID_STATUSES:
            return False, f"Geçersiz durum: {new_status}"
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE jobs SET status = ?, notes = ? WHERE job_id = ?",
                (new_status, notes, job_id),
            )
            if cur.rowcount == 0:
                return False, "İlan bulunamadı."
        return True, "Güncellendi."

    def stats(self) -> Dict:
        with self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
            by_status = {
                r["status"]: r["cnt"]
                for r in conn.execute(
                    "SELECT status, COUNT(*) AS cnt FROM jobs GROUP BY status"
                ).fetchall()
            }
            by_category = {
                r["category"]: r["cnt"]
                for r in conn.execute(
                    "SELECT category, COUNT(*) AS cnt FROM jobs GROUP BY category"
                ).fetchall()
            }
            last_scan = conn.execute(
                "SELECT * FROM scan_logs ORDER BY id DESC LIMIT 1"
            ).fetchone()
            return {
                "total": total,
                "by_status": by_status,
                "by_category": by_category,
                "last_scan": dict(last_scan) if last_scan else None,
            }
