-- maet database: air data, users & trips, walk history, Anemo knowledge graph

-- ============ 1. Air data (public read, written by the collector) ============
create table public.stations (
  id          text primary key,              -- Air4Thai stationID, e.g. '10t'
  name_th     text,
  name_en     text,
  lat         double precision not null,
  lon         double precision not null,
  updated_at  timestamptz not null default now()
);

create table public.pm25_readings (
  station_id  text not null references public.stations(id) on delete cascade,
  measured_at timestamptz not null,
  pm25        real not null check (pm25 >= 0),
  primary key (station_id, measured_at)
);
create index pm25_readings_measured_at_idx on public.pm25_readings (measured_at desc);

-- ============ 2. Users, settings, saved trips ============
create table public.profiles (
  id               uuid primary key references auth.users(id) on delete cascade,
  lang             text not null default 'th' check (lang in ('th','en')),
  thr_mode         text not null default 'general' check (thr_mode in ('general','sensitive','custom')),
  thr_custom       real not null default 30 check (thr_custom > 0),
  notify_on        boolean not null default false,
  notify_time      time not null default '06:30',
  notify_only_high boolean not null default false,
  notify_trip_id   uuid,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now()
);

create table public.saved_trips (
  id         uuid primary key default gen_random_uuid(),
  user_id    uuid not null default auth.uid() references auth.users(id) on delete cascade,
  from_name  text,                -- null = "my saved location" (GPS)
  from_lat   double precision not null,
  from_lon   double precision not null,
  to_name    text not null,
  to_lat     double precision not null,
  to_lon     double precision not null,
  created_at timestamptz not null default now()
);
create index saved_trips_user_idx on public.saved_trips (user_id);

alter table public.profiles
  add constraint profiles_notify_trip_fk foreign key (notify_trip_id)
  references public.saved_trips(id) on delete set null;
create index profiles_notify_trip_idx on public.profiles (notify_trip_id);

-- ============ 3. Walk history (for long-term dust counter) ============
create table public.walks (
  id            uuid primary key default gen_random_uuid(),
  user_id       uuid not null default auth.uid() references auth.users(id) on delete cascade,
  trip_id       uuid references public.saved_trips(id) on delete set null,
  started_at    timestamptz not null default now(),
  distance_m    real check (distance_m >= 0),
  duration_s    real check (duration_s >= 0),
  avg_pm25      real check (avg_pm25 >= 0),   -- expected PM2.5 along the route
  max_pm25      real check (max_pm25 >= 0),
  dose          real generated always as (avg_pm25 * duration_s / 60) stored,  -- µg/m³ × minutes
  threshold     real,                          -- user's warning level at the time
  recommended   boolean,                       -- was this the recommended route
  route         jsonb                          -- GeoJSON LineString
);
create index walks_user_started_idx on public.walks (user_id, started_at desc);
create index walks_trip_idx on public.walks (trip_id);

-- ============ 4. Anemo knowledge graph (public read) ============
create table public.kg_sources (
  id            text primary key,
  title         text not null,
  kind          text,
  publisher     text,
  url           text,
  evidence_rows int
);

create table public.kg_nodes (
  id          text primary key,
  type        text not null,
  label       text not null,
  category    text,
  degree      int,
  source_ids  text[],
  url         text,
  publisher   text,
  kind        text,
  timeframe   text,
  level       text,
  colour      text,
  range_ugm3  text,
  meaning     text,
  variant_of  text,
  description text
);
create index kg_nodes_type_idx on public.kg_nodes (type);

create table public.kg_edges (
  id                 text primary key,
  source             text not null references public.kg_nodes(id),
  relation           text not null,
  target             text not null references public.kg_nodes(id),
  strength           text,
  evidence_rows      int,
  groups             text[],
  source_ids         text[],
  anemo_components   text[],
  thailand_relevance text,
  numbers_from_source text,
  explanation        text
);
create index kg_edges_source_idx on public.kg_edges (source);
create index kg_edges_target_idx on public.kg_edges (target);

create table public.kg_evidence (
  row_id             text primary key,
  edge_id            text references public.kg_edges(id),
  part               text,
  category           text,
  source             text,
  relation           text,
  target             text,
  "group"            text,
  direction          text,
  strength           text,
  timeframe          text,
  duration           text,
  band_id            text,
  risk_level         text,
  month              text,
  level              text,
  thailand_relevance text,
  thailand_note      text,
  explanation        text,
  number_from_source text,
  anemo_component    text,
  source_ids         text[]
);
create index kg_evidence_edge_idx on public.kg_evidence (edge_id);

create table public.kg_season_calendar (
  region_id  text not null,
  region     text not null,
  month      text not null,
  level      text,
  note       text,
  row_id     text,
  source_ids text[],
  primary key (region_id, month)
);

create table public.kg_facts (
  id         text primary key,
  topic      text,
  fact       text not null,
  value      text,
  confidence text check (confidence in ('sourced','estimate','team_judgment')),
  source_ids text[]
);

-- ============ 5. Row level security ============
alter table public.stations           enable row level security;
alter table public.pm25_readings      enable row level security;
alter table public.profiles           enable row level security;
alter table public.saved_trips        enable row level security;
alter table public.walks              enable row level security;
alter table public.kg_sources         enable row level security;
alter table public.kg_nodes           enable row level security;
alter table public.kg_edges           enable row level security;
alter table public.kg_evidence        enable row level security;
alter table public.kg_season_calendar enable row level security;
alter table public.kg_facts           enable row level security;

-- public data: anyone can read; only service role (collector / loader) writes
create policy "public read" on public.stations           for select to anon, authenticated using (true);
create policy "public read" on public.pm25_readings      for select to anon, authenticated using (true);
create policy "public read" on public.kg_sources         for select to anon, authenticated using (true);
create policy "public read" on public.kg_nodes           for select to anon, authenticated using (true);
create policy "public read" on public.kg_edges           for select to anon, authenticated using (true);
create policy "public read" on public.kg_evidence        for select to anon, authenticated using (true);
create policy "public read" on public.kg_season_calendar for select to anon, authenticated using (true);
create policy "public read" on public.kg_facts           for select to anon, authenticated using (true);

-- personal data: owner only
create policy "own profile select" on public.profiles for select to authenticated using ((select auth.uid()) = id);
create policy "own profile insert" on public.profiles for insert to authenticated with check ((select auth.uid()) = id);
create policy "own profile update" on public.profiles for update to authenticated using ((select auth.uid()) = id) with check ((select auth.uid()) = id);

create policy "own trips" on public.saved_trips for all to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy "own walks" on public.walks for all to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);

-- ============ 6. Helpers ============
-- auto-create a profile when someone signs up
create function public.handle_new_user() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  insert into public.profiles (id) values (new.id) on conflict do nothing;
  return new;
end $$;
revoke execute on function public.handle_new_user() from public, anon, authenticated;
create trigger on_auth_user_created after insert on auth.users
  for each row execute function public.handle_new_user();

create function public.touch_updated_at() returns trigger
language plpgsql set search_path = '' as $$
begin new.updated_at = now(); return new; end $$;
create trigger profiles_touch before update on public.profiles
  for each row execute function public.touch_updated_at();

-- latest reading per station (what the app needs on load)
create view public.latest_pm25 with (security_invoker = true) as
select distinct on (r.station_id)
  r.station_id, s.name_th, s.name_en, s.lat, s.lon, r.pm25, r.measured_at
from public.pm25_readings r join public.stations s on s.id = r.station_id
order by r.station_id, r.measured_at desc;

-- long-term dust counter per user (RLS on walks limits it to the caller)
create view public.my_dose_by_month with (security_invoker = true) as
select user_id, date_trunc('month', started_at at time zone 'Asia/Bangkok')::date as month,
       count(*) as walks, sum(duration_s)/60 as minutes, sum(dose) as dose,
       count(*) filter (where max_pm25 > threshold) as walks_over_threshold
from public.walks group by user_id, 2;
