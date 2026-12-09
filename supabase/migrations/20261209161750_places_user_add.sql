-- Signed-in users can add places (and delete their own). Everything is checked in the database, not in the app:
--  * only a real signed-in account (not an anonymous session) may add;
--  * name 2-100 characters, a kind from a fixed list, a spot inside Thailand, optional hours / phone / website / street;
--  * at most 20 new places per user per 24 hours;
--  * a place with the same name within ~50 m is not added twice (the existing one is returned instead).
-- Added places go in `places` (src = 'user', id 'u:<uuid>') so the normal search finds them at once. Who added a place is kept
-- in `place_owners`, which only that user can read, so it is not public. Nobody can insert, update or delete `places` directly.
create table public.place_owners (
  place_id   text primary key references public.places (id) on delete cascade,
  user_id    uuid not null references auth.users (id) on delete cascade,
  created_at timestamptz not null default now());
create index place_owners_user on public.place_owners (user_id, created_at desc);
alter table public.place_owners enable row level security;
create policy "owners see their own places" on public.place_owners for select to authenticated using (user_id = (select auth.uid()));
revoke all on public.place_owners from anon;

create or replace function public.add_place(p_name text, p_kind text, p_lat double precision, p_lon double precision,
  p_info jsonb default '{}'::jsonb, p_name_en text default null) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  uid uuid := auth.uid();
  nm text := btrim(regexp_replace(coalesce(p_name, ''), '\s+', ' ', 'g'));
  ne text := nullif(btrim(regexp_replace(coalesce(p_name_en, ''), '\s+', ' ', 'g')), '');
  kinds text[] := array['restaurant', 'cafe', 'shop', 'convenience', 'supermarket', 'mall', 'market', 'school', 'university', 'library',
    'hospital', 'clinic', 'pharmacy', 'park', 'sports', 'temple', 'hotel', 'attraction', 'police', 'post', 'bank', 'fuel', 'cinema',
    'civic', 'building', 'office', 'service', 'home', 'area'];
  inf jsonb := '{"user": true}'::jsonb;
  v text; r public.places; nr jsonb; pid text;
begin
  if uid is null or coalesce((auth.jwt() ->> 'is_anonymous')::boolean, false) then
    raise exception 'sign in required' using errcode = '28000';
  end if;
  if length(nm) < 2 or length(nm) > 100 or nm !~ '[A-Za-z0-9ก-๙]' or nm ~ '[[:cntrl:]]' then
    raise exception 'bad name' using hint = 'name: 2-100 characters';
  end if;
  if ne is not null and (length(ne) > 100 or ne ~ '[[:cntrl:]]') then raise exception 'bad name'; end if;
  if p_kind is null or not p_kind = any (kinds) then raise exception 'bad kind'; end if;
  if p_lat is null or p_lon is null or p_lat not between 5.5 and 20.6 or p_lon not between 97.3 and 105.7 then
    raise exception 'bad position';
  end if;
  if p_info is not null and jsonb_typeof(p_info) = 'object' then
    v := btrim(p_info ->> 'opening_hours');
    if v <> '' then
      if length(v) > 120 or v ~ '[[:cntrl:]]' then raise exception 'bad hours'; end if;
      inf := inf || jsonb_build_object('opening_hours', v);
    end if;
    v := btrim(p_info ->> 'phone');
    if v <> '' then
      if v !~ '^[0-9+() .,#-]{5,30}$' then raise exception 'bad phone'; end if;
      inf := inf || jsonb_build_object('phone', v);
    end if;
    v := btrim(p_info ->> 'website');
    if v <> '' then
      if v !~ '^https?://[^[:space:]"<>]{3,200}$' then raise exception 'bad website'; end if;
      inf := inf || jsonb_build_object('website', v);
    end if;
    v := btrim(p_info ->> 'street');
    if v <> '' then
      if length(v) > 80 or v ~ '[[:cntrl:]]' then raise exception 'bad street'; end if;
      inf := inf || jsonb_build_object('street', v);
    end if;
  end if;

  -- the same place is already there (same name within ~50 m): give that one back
  select * into r from public.places p
  where p.lat between p_lat - 0.0005 and p_lat + 0.0005 and p.lon between p_lon - 0.0005 and p_lon + 0.0005
    and p.search like '%|' || public.places_norm(nm) || '|%' limit 1;
  if not found then
    if (select count(*) from public.place_owners o where o.user_id = uid and o.created_at > now() - interval '24 hours') >= 20 then
      raise exception 'too many places today' using errcode = '54000';
    end if;
    pid := 'u:' || gen_random_uuid()::text;
    insert into public.places (id, name, name_en, kind, osm_key, osm_val, lat, lon, info, rank, src)
    values (pid, nm, ne, p_kind, 'user', p_kind, p_lat, p_lon, inf, public.places_rank(p_kind, inf), 'user')
    returning * into r;
    insert into public.place_owners (place_id, user_id) values (pid, uid);
  end if;
  nr := public.places_near(r.id, r.lat, r.lon);
  return jsonb_build_object('dup', pid is null, 'place', jsonb_build_object('id', r.id, 'name', r.name, 'name_th', r.name_th,
    'name_en', r.name_en, 'kind', r.kind, 'osm_key', r.osm_key, 'osm_val', r.osm_val, 'lat', r.lat, 'lon', r.lon, 'info', r.info,
    'area', nr ->> 'local', 'near', nr, 'dist_m', null, 'match', 1));
end $$;

create or replace function public.delete_my_place(p_id text) returns boolean
language plpgsql security definer set search_path = '' as $$
declare uid uuid := auth.uid(); n int;
begin
  if uid is null or coalesce((auth.jwt() ->> 'is_anonymous')::boolean, false) then
    raise exception 'sign in required' using errcode = '28000';
  end if;
  delete from public.places p using public.place_owners o
  where p.id = p_id and o.place_id = p.id and o.user_id = uid and p.src = 'user';
  get diagnostics n = row_count;
  return n > 0;
end $$;

revoke execute on function public.add_place(text, text, double precision, double precision, jsonb, text) from public, anon;
revoke execute on function public.delete_my_place(text) from public, anon;
grant execute on function public.add_place(text, text, double precision, double precision, jsonb, text) to authenticated;
grant execute on function public.delete_my_place(text) to authenticated;
