import sqlite3

import pytest

from src.cache_health import CacheDatabaseError, inspect_database, main


def create_valid_database(path):
    with sqlite3.connect(path) as connection:
        connection.executescript(
            """
            CREATE TABLE jobs (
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
                discovered_at TEXT NOT NULL
            );
            CREATE TABLE scan_logs (
                id INTEGER PRIMARY KEY,
                scanned_at TEXT NOT NULL,
                total_found INTEGER NOT NULL,
                new_added INTEGER NOT NULL,
                errors TEXT DEFAULT ''
            );
            INSERT INTO jobs (
                job_id, title, company, source, url, discovered_at
            ) VALUES (
                'private-id', 'Private Job Title', 'Example', 'Fixture',
                'https://example.com/job', '2026-12-31T10:00:00+00:00'
            );
            INSERT INTO scan_logs (id, scanned_at, total_found, new_added)
            VALUES (1, '2026-12-31T10:00:00+00:00', 10, 2);
            """
        )


def test_inspect_database_returns_only_integrity_and_aggregate_counts(tmp_path):
    path = tmp_path / "jobs.db"
    create_valid_database(path)

    result = inspect_database(path)

    assert result["integrity"] == "ok"
    assert result["jobs_count"] == 1
    assert result["scans_count"] == 1
    assert result["size_bytes"] == path.stat().st_size
    assert "Private Job Title" not in repr(result)
    assert "private-id" not in repr(result)


def test_inspect_database_rejects_missing_file_without_creating_it(tmp_path):
    path = tmp_path / "missing.db"

    with pytest.raises(CacheDatabaseError, match="bulunamadı"):
        inspect_database(path)

    assert not path.exists()


def test_inspect_database_rejects_empty_database_file(tmp_path):
    path = tmp_path / "empty.db"
    path.write_bytes(b"")

    with pytest.raises(CacheDatabaseError, match="boş"):
        inspect_database(path)


def test_inspect_database_rejects_corrupt_sqlite_file(tmp_path):
    path = tmp_path / "corrupt.db"
    path.write_bytes(b"not a sqlite database")

    with pytest.raises(CacheDatabaseError, match="okunamadı veya bozuk"):
        inspect_database(path)



def test_inspect_database_rejects_missing_required_columns(tmp_path):
    path = tmp_path / "missing-columns.db"
    with sqlite3.connect(path) as connection:
        connection.executescript(
            """
            CREATE TABLE jobs (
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
                notes TEXT DEFAULT ''
            );
            CREATE TABLE scan_logs (
                id INTEGER PRIMARY KEY,
                scanned_at TEXT NOT NULL,
                total_found INTEGER NOT NULL,
                new_added INTEGER NOT NULL,
                errors TEXT DEFAULT ''
            );
            """
        )

    with pytest.raises(CacheDatabaseError, match="beklenen sütunları.*notified"):
        inspect_database(path)


def test_inspect_database_rejects_database_missing_required_tables(tmp_path):
    path = tmp_path / "wrong-schema.db"
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE other (id INTEGER PRIMARY KEY)")

    with pytest.raises(CacheDatabaseError, match="beklenen tabloları"):
        inspect_database(path)


def test_cli_emits_aggregate_health_without_personal_job_data(tmp_path, capsys):
    path = tmp_path / "jobs.db"
    create_valid_database(path)

    assert main([str(path)]) == 0
    output = capsys.readouterr().out

    assert "SQLite cache sağlıklı" in output
    assert "ilan=1" in output
    assert "tarama=1" in output
    assert "Private Job Title" not in output


def test_cli_returns_failure_for_invalid_database(tmp_path, capsys):
    path = tmp_path / "missing.db"

    assert main([str(path)]) == 1
    assert "::error::" in capsys.readouterr().err
