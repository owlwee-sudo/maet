-- Walk tracking in the database: start / pause / resume / finish a walk,
-- record GPS + step samples while walking, and work out distance, steps and calories.
--
-- App flow (all via supabase.rpc, as the signed-in user):
--   id := start_walk(trip_id?, threshold?)
--   add_walk_sample(id, lat, lon, steps?, accuracy_m?, pm25?)   -- every ~5-10 s
--   pause_walk(id) / resume_walk(id)
--   walk_summary(id)                                            -- live numbers for the screen
--   finish_walk(id)                                             -- saves totals, returns the walk

-- ============ body settings for calories and step length ============
alter table public.profiles
  add column weight_kg  real not null default 50   check (weight_kg between 15 and 250),
  add column height_cm  real not null default 160  check (height_cm between 80 and 230),
  add column step_goal  int  not null default 6000 check (step_goal between 100 and 100000);

-- ============ walk state ============
alter table public.walks
  add column status    text not null default 'done' check (status in ('active','paused','done')),
  add column paused_at timestamptz,
  add column paused_s  real not null default 0 check (paused_s >= 0);
-- at most one walk in progress per user
create unique index walks_one_open_per_user on public.walks (user_id) where status <> 'done';

-- ============ samples recorded while walking ============
create table public.walk_samples (
  walk_id     uuid not null references public.walks(id) on delete cascade,
  user_id     uuid not null default auth.uid() references auth.users(id) on delete cascade,
  recorded_at timestamptz not null default now(),
  lat         double precision not null check (lat between -90 and 90),
  lon         double precision not null check (lon between -180 and 180),
  accuracy_m  real check (accuracy_m >= 0),
  steps       int  check (steps >= 0),      -- phone step counter since the walk started (null = no sensor)
  pm25        real check (pm25 >= 0),       -- PM2.5 the app estimated at this point
  primary key (walk_id, recorded_at)
);
create index walk_samples_user_idx on public.walk_samples (user_id);

alter table public.walk_samples enable row level security;
create policy "own samples read" on public.walk_samples for select to authenticated
  using ((select auth.uid()) = user_id);
create policy "own samples add to open walk" on public.walk_samples for insert to authenticated
  with check ((select auth.uid()) = user_id and exists (
    select 1 from public.walks w
    where w.id = walk_id and w.user_id = (select auth.uid()) and w.status = 'active'));
create policy "own samples delete" on public.walk_samples for delete to authenticated
  using ((select auth.uid()) = user_id);

-- ============ helpers (private schema: not exposed by the API) ============
create schema if not exists private;

create function private.distance_m(lat1 double precision, lon1 double precision,
                                   lat2 double precision, lon2 double precision)
returns double precision language sql immutable parallel safe set search_path = '' as $$
  select 2 * 6371000 * asin(sqrt(
    power(sin(radians(lat2 - lat1) / 2), 2) +
    cos(radians(lat1)) * cos(radians(lat2)) * power(sin(radians(lon2 - lon1) / 2), 2)))
$$;

-- Fill steps (from distance and step length) and calories when the app did not send them.
-- Calories: ACSM walking equation, VO2 = 3.5 + 0.1 × speed (m/min) mL/kg/min, 5 kcal per litre O2
--   => kcal = (3.5 × minutes + 0.1 × metres) × kg / 200
create function private.fill_walk_estimates() returns trigger
language plpgsql set search_path = '' as $$
declare v_kg real := 50; v_cm real := 160;
begin
  if new.status <> 'done' then return new; end if;
  select coalesce(weight_kg, 50), coalesce(height_cm, 160) into v_kg, v_cm from public.profiles where id = new.user_id;
  v_kg := coalesce(v_kg, 50); v_cm := coalesce(v_cm, 160);
  if new.steps is null and new.distance_m is not null then
    new.steps := round(new.distance_m / (v_cm * 0.415 / 100));
    new.step_source := 'gps';
  end if;
  if new.kcal is null and new.duration_s is not null then
    new.kcal := round(((3.5 * new.duration_s / 60 + 0.1 * coalesce(new.distance_m, 0)) * v_kg / 200)::numeric, 1);
  end if;
  new.ended_at := coalesce(new.ended_at, now());
  return new;
end $$;
create trigger walks_fill_estimates before insert or update on public.walks
  for each row execute function private.fill_walk_estimates();

-- Totals worked out from the samples of one walk (caller's own walks only, via RLS).
-- GPS points less accurate than 40 m are skipped; jumps faster than 4 m/s (14 km/h) are not counted.
create function private.walk_totals(p_walk_id uuid)
returns table (distance_m double precision, sensor_steps int, avg_pm25 real, max_pm25 real, track jsonb)
language sql stable set search_path = '' as $$
  with s as (
    select recorded_at, lat, lon, steps, pm25
    from public.walk_samples
    where walk_id = p_walk_id and (accuracy_m is null or accuracy_m <= 40)
  ), seg as (
    select s.*,
      private.distance_m(lag(lat) over w, lag(lon) over w, lat, lon) as d,
      extract(epoch from recorded_at - lag(recorded_at) over w) as dt
    from s window w as (order by recorded_at)
  )
  select
    coalesce(sum(d) filter (where d >= 3 and (dt is null or dt <= 0 or d / dt <= 4)), 0),
    max(steps),
    avg(pm25)::real,
    max(pm25),
    case when count(*) >= 2 then jsonb_build_object('type', 'LineString',
      'coordinates', jsonb_agg(jsonb_build_array(round(lon::numeric, 6), round(lat::numeric, 6)) order by recorded_at))
    end
  from seg
$$;

-- ============ API functions (run as the caller, so RLS applies) ============
create function public.start_walk(p_trip_id uuid default null, p_threshold real default null)
returns uuid language plpgsql set search_path = '' as $$
declare v_id uuid;
begin
  if auth.uid() is null then raise exception 'sign in first'; end if;
  insert into public.walks (trip_id, threshold, status, started_at)
  values (p_trip_id, p_threshold, 'active', now())
  returning id into v_id;
  return v_id;
exception when unique_violation then
  raise exception 'a walk is already in progress; finish it first' using errcode = 'P0001';
end $$;

create function public.add_walk_sample(p_walk_id uuid, p_lat double precision, p_lon double precision,
  p_steps int default null, p_accuracy_m real default null, p_pm25 real default null)
returns void language sql set search_path = '' as $$
  insert into public.walk_samples (walk_id, lat, lon, steps, accuracy_m, pm25)
  values (p_walk_id, p_lat, p_lon, p_steps, p_accuracy_m, p_pm25)
  on conflict (walk_id, recorded_at) do nothing
$$;

create function public.pause_walk(p_walk_id uuid) returns void
language sql set search_path = '' as $$
  update public.walks set status = 'paused', paused_at = now()
  where id = p_walk_id and status = 'active'
$$;

create function public.resume_walk(p_walk_id uuid) returns void
language sql set search_path = '' as $$
  update public.walks
  set status = 'active', paused_s = paused_s + extract(epoch from now() - paused_at), paused_at = null
  where id = p_walk_id and status = 'paused'
$$;

-- Live numbers for the screen while walking.
create function public.walk_summary(p_walk_id uuid)
returns table (status text, elapsed_s real, distance_m real, steps int, step_source text,
               kcal real, avg_pm25 real, max_pm25 real, step_goal int, steps_today int)
language plpgsql stable set search_path = '' as $$
#variable_conflict use_column
declare w public.walks; p record; tt record; v_el real; v_steps int; v_src text;
begin
  select * into w from public.walks where id = p_walk_id;
  if w is null then raise exception 'walk not found'; end if;
  select coalesce(pr.weight_kg, 50) as kg, coalesce(pr.height_cm, 160) as cm, coalesce(pr.step_goal, 6000) as goal
    into p from (select 1) x left join public.profiles pr on pr.id = w.user_id;
  if w.status = 'done' then
    v_el := w.duration_s; v_steps := w.steps; v_src := w.step_source;
    select w.distance_m::double precision, w.avg_pm25, w.max_pm25 into tt;
    distance_m := w.distance_m; kcal := w.kcal;
  else
    select * into tt from private.walk_totals(p_walk_id);
    v_el := extract(epoch from coalesce(w.paused_at, now()) - w.started_at) - w.paused_s;
    if tt.sensor_steps is not null then v_steps := tt.sensor_steps; v_src := 'sensor';
    else v_steps := round(tt.distance_m / (p.cm * 0.415 / 100)); v_src := 'gps'; end if;
    distance_m := tt.distance_m;
    kcal := round(((3.5 * v_el / 60 + 0.1 * tt.distance_m) * p.kg / 200)::numeric, 1);
  end if;
  status := w.status; elapsed_s := v_el; steps := v_steps; step_source := v_src;
  avg_pm25 := coalesce(w.avg_pm25, tt.avg_pm25); max_pm25 := coalesce(w.max_pm25, tt.max_pm25);
  step_goal := p.goal;
  select coalesce(sum(x.steps), 0) + case when w.status <> 'done' then v_steps else 0 end into steps_today
  from public.walks x
  where x.user_id = w.user_id and x.status = 'done'
    and (x.started_at at time zone 'Asia/Bangkok')::date = (now() at time zone 'Asia/Bangkok')::date;
  return next;
end $$;

create function public.finish_walk(p_walk_id uuid) returns public.walks
language plpgsql set search_path = '' as $$
declare w public.walks; tt record;
begin
  select * into w from public.walks where id = p_walk_id and status <> 'done' for update;
  if w is null then raise exception 'no open walk with this id'; end if;
  select * into tt from private.walk_totals(p_walk_id);
  update public.walks set
    status      = 'done',
    ended_at    = now(),
    duration_s  = extract(epoch from coalesce(w.paused_at, now()) - w.started_at) - w.paused_s,
    distance_m  = tt.distance_m,
    steps       = tt.sensor_steps,                                 -- null => trigger estimates from distance
    step_source = case when tt.sensor_steps is not null then 'sensor' end,
    kcal        = null,                                            -- trigger works it out
    avg_pm25    = tt.avg_pm25,
    max_pm25    = tt.max_pm25,
    route       = tt.track,
    paused_at   = null
  where id = p_walk_id
  returning * into w;
  return w;
end $$;

revoke execute on function public.start_walk(uuid, real), public.add_walk_sample(uuid, double precision, double precision, int, real, real),
  public.pause_walk(uuid), public.resume_walk(uuid), public.walk_summary(uuid), public.finish_walk(uuid) from public, anon;
grant execute on function public.start_walk(uuid, real), public.add_walk_sample(uuid, double precision, double precision, int, real, real),
  public.pause_walk(uuid), public.resume_walk(uuid), public.walk_summary(uuid), public.finish_walk(uuid) to authenticated;
grant usage on schema private to authenticated;
grant execute on function private.distance_m(double precision, double precision, double precision, double precision),
  private.walk_totals(uuid), private.fill_walk_estimates() to authenticated;

-- ============ totals ============
-- only finished walks count
create or replace view public.my_dose_by_month with (security_invoker = true) as
select user_id, date_trunc('month', started_at at time zone 'Asia/Bangkok')::date as month,
       count(*) as walks, sum(duration_s)/60 as minutes, sum(dose) as dose,
       count(*) filter (where max_pm25 > threshold) as walks_over_threshold,
       sum(steps) as steps, sum(distance_m) as distance_m, sum(kcal) as kcal
from public.walks where status = 'done' group by user_id, 2;

drop view public.my_steps_by_day;
create view public.my_steps_by_day with (security_invoker = true) as
select w.user_id, (w.started_at at time zone 'Asia/Bangkok')::date as day,
       count(*) as walks, sum(w.steps) as steps, sum(w.distance_m) as distance_m,
       sum(w.kcal) as kcal, sum(w.duration_s)/60 as minutes,
       max(p.step_goal) as step_goal, sum(w.steps) >= max(p.step_goal) as goal_met
from public.walks w left join public.profiles p on p.id = w.user_id
where w.status = 'done' group by w.user_id, 2;

-- all-time totals ("ก้าวรวม")
create view public.my_totals with (security_invoker = true) as
select user_id, count(*) as walks, coalesce(sum(steps), 0) as steps, coalesce(sum(distance_m), 0) as distance_m,
       coalesce(sum(kcal), 0) as kcal, coalesce(sum(duration_s), 0) / 60 as minutes, sum(dose) as dose,
       min(started_at) as first_walk, max(started_at) as last_walk
from public.walks where status = 'done' group by user_id;
