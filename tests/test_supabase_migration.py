from pathlib import Path
import re


MIGRATION = (
    Path(__file__).resolve().parents[1]
    / "supabase"
    / "migrations"
    / "20270102_create_application_backups.sql"
)


def _sql() -> str:
    return re.sub(r"\s+", " ", MIGRATION.read_text(encoding="utf-8").lower())


def test_backup_table_revokes_broad_supabase_default_grants():
    sql = _sql()
    revoke = (
        "revoke all privileges on table public.application_backups "
        "from anon, public, authenticated"
    )
    grant = (
        "grant select, insert, update, delete "
        "on table public.application_backups to authenticated"
    )

    assert revoke in sql
    assert grant in sql
    assert sql.index(revoke) < sql.index(grant)
    assert not re.search(
        r"grant\s+all\s+(privileges\s+)?on\s+table\s+public\.application_backups",
        sql,
    )


def test_every_backup_policy_is_user_scoped_and_authenticated_only():
    sql = _sql()
    assert "enable row level security" in sql
    assert "force row level security" in sql

    policies = [
        "for select to authenticated using ((select auth.uid()) = user_id)",
        "for insert to authenticated with check ((select auth.uid()) = user_id)",
        "for update to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id)",
        "for delete to authenticated using ((select auth.uid()) = user_id)",
    ]
    for policy in policies:
        assert policy in sql


def test_backups_are_private_to_an_auth_user_and_size_limited():
    sql = _sql()
    assert "references auth.users (id) on delete cascade" in sql
    assert "pg_column_size(backup) <= 8388608" in sql
