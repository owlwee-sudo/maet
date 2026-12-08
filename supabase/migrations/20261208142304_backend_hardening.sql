-- Backend hardening:
--   2. auto-finish walks that were left open
--   3. only the scheduled job may run collect-pm25 (shared secret kept in Vault)
--   4. hourly health check of PM2.5 collection
--   5. prune raw GPS samples of finished walks after 7 days

-- ============ 2. auto-finish abandoned walks ============
-- Shared by finish_walk (end = now) and the cleanup job (end = last activity).
-- Runs as the caller: for app users RLS limits it to their own walks.
create function private.close_walk(p_walk_id uuid, p_end timestamptz) returns public.walks
language plpgsql set search_path = '' as $$
declare w public.walks; tt record;
begin
  select * into w from public.walks where id = p_walk_id and status <> 'done' for update;
  if w is null then raise exception 'no open walk with this id'; end if;
  select * into tt from private.walk_totals(p_walk_id);
  update public.walks set
    status      = 'done',
    ended_at    = p_end,
    duration_s  = greatest(0, extract(epoch from coalesce(w.paused_at, p_end) - w.started_at) - w.paused_s),
    distance_m  = tt.distance_m,
    steps       = tt.sensor_steps,          -- null => trigger estimates from distance
    step_source = case when tt.sensor_steps is not null then 'sensor' end,
    kcal        = null,                     -- trigger works it out
    avg_pm25    = tt.avg_pm25,
    max_pm25    = tt.max_pm25,
    route       = tt.track,
    paused_at   = null
  where id = p_walk_id
  returning * into w;
  return w;
end $$;
grant execute on function private.close_walk(uuid, timestamptz) to authenticated;

create or replace function public.finish_walk(p_walk_id uuid) returns public.walks
language sql set search_path = '' as $$
  select * from private.close_walk(p_walk_id, now())
$$;

-- A walk with no new GPS point (or pause) for 2 hours is closed at its last activity,
-- so the idle time is not counted and the user can start a new walk.
create function private.finish_stale_walks() returns int
language plpgsql set search_path = '' as $$
declare r record; n int := 0;
begin
  for r in
    select w.id, greatest(w.started_at, w.paused_at, max(s.recorded_at)) as last_seen
    from public.walks w left join public.walk_samples s on s.walk_id = w.id
    where w.status <> 'done'
    group by w.id
    having greatest(w.started_at, w.paused_at, max(s.recorded_at)) < now() - interval '2 hours'
  loop
    perform private.close_walk(r.id, r.last_seen);
    n := n + 1;
  end loop;
  return n;
end $$;
revoke execute on function private.finish_stale_walks() from public, authenticated;

select cron.schedule('finish-stale-walks', '*/15 * * * *', $$ select private.finish_stale_walks() $$);

-- ============ 3. secret for the collector ============
-- Random secret in Vault. The cron job sends it; the Edge Function checks it through
-- check_collector_secret(), which only the service role (the function itself) may call.
select vault.create_secret(
  replace(gen_random_uuid()::text || gen_random_uuid()::text, '-', ''),
  'collect_pm25_secret', 'shared secret between pg_cron and the collect-pm25 Edge Function');

create function public.check_collector_secret(p_secret text) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from vault.decrypted_secrets
                 where name = 'collect_pm25_secret' and decrypted_secret = p_secret)
$$;
revoke execute on function public.check_collector_secret(text) from public, anon, authenticated;
grant execute on function public.check_collector_secret(text) to service_role;

select cron.unschedule('collect-pm25-hourly');
select cron.schedule(
  'collect-pm25-hourly',
  '25 * * * *',
  $$
  select net.http_post(
    url     := 'https://dmkndixpblxzkaaytzyy.supabase.co/functions/v1/collect-pm25',
    headers := jsonb_build_object(
      'Content-Type', 'application/json',
      -- public anon key: only lets the request through the API gateway
      'Authorization', 'Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImRta25kaXhwYmx4emthYXl0enl5Iiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTY3MzAwNzgsImV4cCI6MjExMjMwNjA3OH0.Olmdwyq7pArBcAg5CwhyyrHIgryI0l14tg23Zps7rFs',
      'x-collector-secret', (select decrypted_secret from vault.decrypted_secrets where name = 'collect_pm25_secret')
    ),
    timeout_milliseconds := 60000
  );
  $$
);

-- ============ 4. health check of PM2.5 collection ============
create table public.pm25_health (
  checked_at          timestamptz primary key default now(),
  latest_measured_at  timestamptz,
  readings_latest_hr  int not null,     -- stations that reported the newest hour
  stations_total      int not null,
  ok                  boolean not null,
  note                text
);
alter table public.pm25_health enable row level security;
create policy "public read" on public.pm25_health for select to anon, authenticated using (true);

-- ok = newest reading is at most 2 hours old and at least half the stations reported it
create function private.check_pm25_health() returns void
language plpgsql set search_path = '' as $$
declare v_latest timestamptz; v_n int; v_total int; v_ok boolean;
begin
  select max(measured_at) into v_latest from public.pm25_readings;
  select count(*) into v_n from public.pm25_readings where measured_at = v_latest;
  select count(*) into v_total from public.stations;
  v_ok := v_latest >= now() - interval '2 hours' and v_n >= v_total / 2;
  insert into public.pm25_health (latest_measured_at, readings_latest_hr, stations_total, ok, note)
  values (v_latest, v_n, v_total, coalesce(v_ok, false),
    case
      when v_latest is null then 'no readings at all'
      when v_latest < now() - interval '2 hours' then 'no new readings for ' ||
        to_char(now() - v_latest, 'HH24"h"MI"m"') || ' (collector or Air4Thai down?)'
      when v_n < v_total / 2 then 'only ' || v_n || ' of ' || v_total || ' stations reported'
    end);
end $$;
revoke execute on function private.check_pm25_health() from public, authenticated;

select cron.schedule('check-pm25-health', '50 * * * *', $$ select private.check_pm25_health() $$);

-- hours in the last 7 days where collection was missing or thin
create view public.pm25_missing_hours with (security_invoker = true) as
select h.hour, coalesce(c.n, 0) as readings
from generate_series(date_trunc('hour', now() - interval '7 days'), date_trunc('hour', now() - interval '1 hour'), interval '1 hour') h(hour)
left join (select measured_at, count(*) n from public.pm25_readings group by 1) c on c.measured_at = h.hour
where coalesce(c.n, 0) < (select count(*) / 2 from public.stations)
  and h.hour >= (select min(measured_at) from public.pm25_readings);

-- ============ 5. pruning ============
select cron.schedule('prune-walk-samples', '30 3 * * *', $$
  delete from public.walk_samples s using public.walks w
  where s.walk_id = w.id and w.status = 'done' and w.ended_at < now() - interval '7 days';
  delete from public.pm25_health where checked_at < now() - interval '90 days';
$$);
