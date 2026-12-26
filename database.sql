-- For a NEW, EMPTY Supabase project. Creates the tables and keeps them private.
begin;
create table public.apartments (
  id bigint generated always as identity primary key,
  name text not null,
  is_deleted boolean not null default false
);
create table public.students (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  name text not null, phone text not null, parent_phone text,
  apartment_id bigint references public.apartments(id),
  contract_date date, notes text,
  is_deleted boolean not null default false,
  file_id text, file_contract text, file_kumbiala text
);
-- No rules are added, so Supabase's public key can read and change nothing.
alter table public.students   enable row level security;
alter table public.apartments enable row level security;
revoke all on table public.students, public.apartments from public, anon, authenticated;
grant select, insert, update, delete on table public.students, public.apartments to service_role;
insert into storage.buckets (id, name, public) values ('student_files', 'student_files', false);
commit;
