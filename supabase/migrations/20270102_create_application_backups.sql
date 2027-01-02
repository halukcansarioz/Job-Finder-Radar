-- Private per-user application backups for Job Finder Radar.
-- Run this SQL in the SQL Editor of your own Supabase project.

create table if not exists public.application_backups (
  user_id uuid primary key references auth.users (id) on delete cascade,
  backup jsonb not null,
  updated_at timestamptz not null default now(),
  constraint application_backups_backup_object
    check (jsonb_typeof(backup) = 'object' and pg_column_size(backup) <= 8388608)
);

alter table public.application_backups enable row level security;
alter table public.application_backups force row level security;

-- Supabase can apply broad default grants (including TRUNCATE) to new
-- public tables. RLS does not protect TRUNCATE, so remove inherited grants
-- before granting the minimum required DML privileges to signed-in users.
revoke all privileges on table public.application_backups
  from anon, public, authenticated;

grant select, insert, update, delete
  on table public.application_backups to authenticated;

drop policy if exists "Users can read their own application backup" on public.application_backups;
create policy "Users can read their own application backup"
  on public.application_backups for select to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "Users can create their own application backup" on public.application_backups;
create policy "Users can create their own application backup"
  on public.application_backups for insert to authenticated
  with check ((select auth.uid()) = user_id);

drop policy if exists "Users can update their own application backup" on public.application_backups;
create policy "Users can update their own application backup"
  on public.application_backups for update to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);

drop policy if exists "Users can delete their own application backup" on public.application_backups;
create policy "Users can delete their own application backup"
  on public.application_backups for delete to authenticated
  using ((select auth.uid()) = user_id);

comment on table public.application_backups is
  'Private Job Finder Radar application backup; each authenticated user can access only their own row.';
