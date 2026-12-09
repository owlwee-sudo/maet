-- Web Push: alerts that arrive while maet is closed.
-- The phone keeps the health info. The server only gets what it needs to decide WHEN to send:
-- the push address, a rounded location (~1 km), days and times, warning levels, which alerts are on.
-- The push message carries only the kind of alert and the dust numbers; the phone's service worker
-- turns that into the personal sentence.

create table public.push_subs (
  endpoint   text primary key check (endpoint ~ '^https://' and length(endpoint) < 1000),
  p256dh     text not null check (length(p256dh) < 200),
  auth       text not null check (length(auth) < 100),
  lat        double precision not null check (lat between 5 and 21),   -- Thailand
  lon        double precision not null check (lon between 97 and 106),
  days       smallint[] not null default '{1,2,3,4,5}',               -- 0 = Sunday
  morning    time,            -- null = off
  evening    time,            -- null = off
  only_high  boolean not null default false,
  spike      boolean not null default false,
  fire       boolean not null default false,
  leave_at   time not null default '07:00',                          -- spike window on work days
  back_at    time not null default '17:00',
  thr        real not null default 37.5 check (thr between 5 and 200), -- warning level
  eve_thr    real not null default 37.5 check (eve_thr between 5 and 200), -- evening alert level (lower with allergy)
  last       jsonb not null default '{}',                             -- {morning: 'YYYY-MM-DD', ..., fire_check: epoch}
  fails      int not null default 0,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
alter table public.push_subs enable row level security;   -- no policies: only the service role reads it

-- VAPID key pair, made by the push-send function on its first run (the private key never leaves the database).
create table private.push_vapid (
  id         int primary key default 1 check (id = 1),
  public_key text not null,
  keys       jsonb not null,
  created_at timestamptz not null default now()
);
revoke all on private.push_vapid from public, anon, authenticated;

create function public.push_vapid_get() returns jsonb
language sql security definer set search_path = '' as $$
  select jsonb_build_object('public_key', public_key, 'keys', keys) from private.push_vapid where id = 1
$$;
create function public.push_vapid_set(p_public text, p_keys jsonb) returns void
language sql security definer set search_path = '' as $$
  insert into private.push_vapid (id, public_key, keys) values (1, p_public, p_keys) on conflict (id) do nothing
$$;
revoke execute on function public.push_vapid_get() from public, anon, authenticated;
revoke execute on function public.push_vapid_set(text, jsonb) from public, anon, authenticated;
grant execute on function public.push_vapid_get() to service_role;
grant execute on function public.push_vapid_set(text, jsonb) to service_role;

-- Save or update this phone's alerts. The endpoint is a long secret URL from the browser, so knowing it is the key.
create function public.push_save(p jsonb) returns void
language plpgsql security definer set search_path = '' as $$
begin
  insert into public.push_subs (endpoint, p256dh, auth, lat, lon, days, morning, evening, only_high, spike, fire,
                                leave_at, back_at, thr, eve_thr, updated_at)
  values (p->>'endpoint', p->>'p256dh', p->>'auth',
          round((p->>'lat')::numeric, 2), round((p->>'lon')::numeric, 2),
          coalesce((select array_agg(x::smallint) from jsonb_array_elements_text(p->'days') x where x ~ '^[0-6]$'), '{}'),
          nullif(p->>'morning', '')::time, nullif(p->>'evening', '')::time,
          coalesce((p->>'only_high')::boolean, false), coalesce((p->>'spike')::boolean, false), coalesce((p->>'fire')::boolean, false),
          coalesce(nullif(p->>'leave_at', '')::time, '07:00'), coalesce(nullif(p->>'back_at', '')::time, '17:00'),
          coalesce((p->>'thr')::real, 37.5), coalesce((p->>'eve_thr')::real, 37.5), now())
  on conflict (endpoint) do update set
    p256dh = excluded.p256dh, auth = excluded.auth, lat = excluded.lat, lon = excluded.lon, days = excluded.days,
    morning = excluded.morning, evening = excluded.evening, only_high = excluded.only_high, spike = excluded.spike,
    fire = excluded.fire, leave_at = excluded.leave_at, back_at = excluded.back_at, thr = excluded.thr,
    eve_thr = excluded.eve_thr, fails = 0, updated_at = now();
end $$;
create function public.push_delete(p_endpoint text) returns void
language sql security definer set search_path = '' as $$
  delete from public.push_subs where endpoint = p_endpoint
$$;
grant execute on function public.push_save(jsonb) to anon, authenticated;
grant execute on function public.push_delete(text) to anon, authenticated;

-- Phones that have not opened maet for 60 days stop getting alerts.
select cron.schedule('prune-push-subs', '40 3 * * *', $$ delete from public.push_subs where updated_at < now() - interval '60 days' $$);
