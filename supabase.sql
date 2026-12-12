-- Run once in the Supabase SQL editor.
insert into storage.buckets (id, name, public) values ('clips', 'clips', false) on conflict (id) do nothing;

create table if not exists public.saved_clips (
  path text primary key,
  job_id text not null,
  title text,
  start_s double precision,
  end_s double precision,
  score double precision,
  saved_at timestamptz not null default now()
);

-- No public policies: only the backend (secret key) can read or write.
alter table public.saved_clips enable row level security;
grant all on public.saved_clips to service_role;
