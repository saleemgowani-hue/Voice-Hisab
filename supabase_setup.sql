-- SN Voice Hisab: Supabase SQL Editor me ek baar chalayein
create table if not exists hisab_entries (
  id serial primary key, edate text not null, etime text default '',
  etype text not null check (etype in ('IN','OUT')), party text default '', head text default '',
  amount double precision not null, mode text not null, reference text default '', note text default '',
  source text default 'manual', created_at timestamp default current_timestamp
);
create index if not exists ix_hisab_entries_date on hisab_entries(edate);
create index if not exists ix_hisab_entries_party on hisab_entries(party);
create table if not exists hisab_parties (name text primary key, phone text default '', opening double precision default 0, notes text default '');
create table if not exists hisab_heads (name text primary key, htype text default 'EXPENSE');
create table if not exists hisab_opening (mode text primary key, amount double precision default 0);
create table if not exists hisab_settings (key text primary key, value text);

grant usage on schema public to service_role;
grant all on table public.hisab_entries, public.hisab_parties, public.hisab_heads,
                   public.hisab_opening, public.hisab_settings to service_role;
grant usage, select on sequence public.hisab_entries_id_seq to service_role;

alter table hisab_entries  enable row level security;
alter table hisab_parties  enable row level security;
alter table hisab_heads    enable row level security;
alter table hisab_opening  enable row level security;
alter table hisab_settings enable row level security;
