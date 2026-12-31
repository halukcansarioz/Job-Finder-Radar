"""Read-only SQLite integrity checks for the GitHub Actions job database cache."""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path
from typing import Sequence


class CacheDatabaseError(RuntimeError):
    """Raised when a cached job database is missing or unsafe to use."""


REQUIRED_COLUMNS = {
    "jobs": frozenset({
        "job_id", "title", "company", "source", "url", "location",
        "category", "summary", "score", "status", "notes", "notified",
        "discovered_at",
    }),
    "scan_logs": frozenset({
        "id", "scanned_at", "total_found", "new_added", "errors",
    }),
}
REQUIRED_TABLES = frozenset(REQUIRED_COLUMNS)


def inspect_database(database_path: str | Path) -> dict[str, int | str]:
    """Validate the SQLite file and return aggregate metadata only.

    This function deliberately never selects or prints job titles, companies,
    URLs, notes, e-mail addresses, or any other row content.
    """
    path = Path(database_path)
    if not path.is_file():
        raise CacheDatabaseError(f"Veritabanı dosyası bulunamadı: {path}")
    size_bytes = path.stat().st_size
    if size_bytes <= 0:
        raise CacheDatabaseError("Veritabanı dosyası boş.")

    connection: sqlite3.Connection | None = None
    try:
        # Open in read-only mode so a cache check never creates or mutates a DB.
        uri = path.resolve().as_uri() + "?mode=ro"
        connection = sqlite3.connect(uri, uri=True, timeout=5)
        connection.execute("PRAGMA query_only = ON")

        integrity_rows = connection.execute("PRAGMA integrity_check").fetchall()
        integrity_values = [str(row[0]) for row in integrity_rows]
        if integrity_values != ["ok"]:
            details = "; ".join(integrity_values[:5]) or "sonuç dönmedi"
            raise CacheDatabaseError("SQLite bütünlük kontrolü başarısız: " + details)

        tables = {
            str(row[0])
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
        missing = sorted(REQUIRED_TABLES - tables)
        if missing:
            raise CacheDatabaseError(
                "Veritabanı beklenen tabloları içermiyor: " + ", ".join(missing)
            )

        for table, required_columns in REQUIRED_COLUMNS.items():
            actual_columns = {
                str(row[1])
                for row in connection.execute(f"PRAGMA table_info({table})").fetchall()
            }
            missing_columns = sorted(required_columns - actual_columns)
            if missing_columns:
                raise CacheDatabaseError(
                    f"Veritabanı beklenen sütunları içermiyor ({table}): "
                    + ", ".join(missing_columns)
                )

        jobs_count = int(connection.execute("SELECT COUNT(*) FROM jobs").fetchone()[0])
        scans_count = int(connection.execute("SELECT COUNT(*) FROM scan_logs").fetchone()[0])
        return {
            "integrity": "ok",
            "size_bytes": size_bytes,
            "jobs_count": jobs_count,
            "scans_count": scans_count,
        }
    except CacheDatabaseError:
        raise
    except sqlite3.DatabaseError as exc:
        raise CacheDatabaseError("SQLite veritabanı okunamadı veya bozuk.") from exc
    except OSError as exc:
        raise CacheDatabaseError("Veritabanı dosyasına erişilemedi.") from exc
    finally:
        if connection is not None:
            connection.close()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="İş Bulucu SQLite önbelleğinin bütünlüğünü kontrol eder."
    )
    parser.add_argument(
        "database",
        nargs="?",
        default="data/jobs.db",
        help="Kontrol edilecek SQLite dosyası (varsayılan: data/jobs.db)",
    )
    args = parser.parse_args(argv)

    try:
        result = inspect_database(args.database)
    except CacheDatabaseError as exc:
        print(f"::error::{exc}", file=sys.stderr)
        return 1

    print(
        "SQLite cache sağlıklı | "
        f"bütünlük={result['integrity']} | "
        f"ilan={result['jobs_count']} | "
        f"tarama={result['scans_count']} | "
        f"boyut={result['size_bytes']} bayt"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
