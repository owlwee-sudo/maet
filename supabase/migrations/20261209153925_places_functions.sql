-- maet places search, moved from the old project on 2026-12-09 (consolidated final state of 19 earlier migrations).
-- Functions (final versions), triggers, permissions, prewarm job.

create or replace function public.places_norm(t text) returns text
language sql immutable parallel safe set search_path = '' as $$
  select lower(regexp_replace(coalesce(t, ''), '[[:space:].,()''"/_ฯ–-]+', '', 'g'))
$$;

create or replace function public.places_set_search() returns trigger
language plpgsql set search_path = '' as $$
begin
  new.search := coalesce('|' || (
    select string_agg(distinct public.places_norm(x), '|')
    from unnest(array[new.name, new.name_th, new.name_en] || new.alt_names || new.aliases) x
    where public.places_norm(x) <> '') || '|', '');
  new.updated_at := now();
  return new;
end $$;

create or replace function public.places_load_step() returns text
language plpgsql security definer set search_path = '' as $$
declare
  g record; r record; n int; busy int;
  eps text[] := array['https://z.overpass-api.de/api/interpreter', 'https://lz4.overpass-api.de/api/interpreter',
                      'https://overpass-api.de/api/interpreter'];
begin
  for g in select * from public.places_load where status = 'waiting' loop
    select status_code, content into r from net._http_response where id = g.request_id;
    if not found then
      if g.updated_at < now() - interval '5 minutes' then
        update public.places_load set status = 'todo', note = 'no answer in 5 min', updated_at = now() where grp = g.grp;
      end if;
      continue;
    end if;
    if r.status_code = 200 and left(ltrim(r.content), 1) = '{' then
      begin
        n := public.places_import(g.request_id);
        update public.places_load set status = 'done', rows = n, note = null, updated_at = now() where grp = g.grp;
      exception when others then
        update public.places_load set status = 'todo', note = left(sqlerrm, 200), updated_at = now() where grp = g.grp;
      end;
    else
      update public.places_load
        set status = case when tries >= 30 then 'failed' else 'todo' end,
            note = coalesce(r.status_code::text, '?') || ' ' || left(regexp_replace(coalesce(r.content, ''), '\s+', ' ', 'g'), 80),
            updated_at = now()
        where grp = g.grp;
    end if;
  end loop;

  select count(*) into busy from public.places_load where status = 'waiting';
  for g in select * from public.places_load where status = 'todo' order by tries, grp limit greatest(0, 2 - busy) loop
    update public.places_load
      set status = 'waiting', tries = tries + 1, updated_at = now(), request_id = public.places_fetch(g.grp, eps[1 + g.tries % 3])
      where grp = g.grp;
  end loop;

  if not exists (select 1 from public.places_load where status in ('todo', 'waiting'))
     and exists (select 1 from cron.job where jobname = 'places-load') then
    perform cron.unschedule('places-load');
  end if;
  return (select string_agg(grp || ':' || status || coalesce('(' || rows || ')', ''), ' ' order by grp) from public.places_load);
end $$;

create or replace function public.places_upsert(p_token text, p_rows jsonb) returns int
language plpgsql security definer set search_path = '' as $$
declare n int;
begin
  if p_token is null or p_token is distinct from
     (select decrypted_secret from vault.decrypted_secrets where name = 'places_import_token') then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if jsonb_typeof(p_rows) <> 'array' or jsonb_array_length(p_rows) > 2000 then
    raise exception 'p_rows must be an array of at most 2000 places';
  end if;
  insert into public.places as p (id, name, alt_names, kind, osm_val, lat, lon, info, rank, src)
  select r->>'id', r->>'name',
    coalesce(array(select jsonb_array_elements_text(r->'alt_names')), '{}'),
    r->>'kind', r->>'category', (r->>'lat')::float8, (r->>'lon')::float8,
    coalesce(r->'info', '{}'::jsonb),
    (public.places_rank(r->>'kind', coalesce(r->'info', '{}'::jsonb)) - greatest(0, 0.9 - coalesce((r->>'conf')::real, 0.9)) * 0.3)::real,
    'overture'
  from jsonb_array_elements(p_rows) r
  where r->>'id' like 'ov:%' and r->>'name' <> ''
  on conflict (id) do update set
    name = excluded.name, alt_names = excluded.alt_names, kind = excluded.kind, osm_val = excluded.osm_val,
    lat = excluded.lat, lon = excluded.lon, info = excluded.info, rank = excluded.rank
  where p.src = 'overture';
  get diagnostics n = row_count;
  return n;
end $$;

create or replace function public.places_images_fetch() returns bigint[]
language plpgsql security definer set search_path = '' as $$
declare r record; reqs bigint[] := '{}';
begin
  for r in
    select prop, string_agg('wd:' || w, ' ') as ids from (
      select prop, w, (row_number() over (partition by prop order by w) - 1) / 150 as grp from (
        select distinct 'P18' as prop, info->>'wikidata' as w from public.places
          where info->>'wikidata' ~ '^Q[0-9]+$' and not info ? 'img'
        union
        select distinct 'P154', info->>'brand_wikidata' from public.places
          where info->>'brand_wikidata' ~ '^Q[0-9]+$' and not info ? 'logo') d) s
    group by prop, grp
  loop
    reqs := reqs || net.http_get(
      url := 'https://query.wikidata.org/sparql',
      params := jsonb_build_object('format', 'json', 'query',
        format('SELECT ?item ?%s WHERE { VALUES ?item { %s } ?item wdt:%s ?%1$s . }',
               case r.prop when 'P18' then 'img' else 'logo' end, r.ids, r.prop)),
      headers := '{"User-Agent": "maet-places-images/1.0 (school hackathon project)", "Accept": "application/sparql-results+json"}'::jsonb,
      timeout_milliseconds := 60000);
  end loop;
  return reqs;
end $$;

create or replace function public.places_images_apply(p_requests bigint[]) returns int
language plpgsql security definer set search_path = '' as $$
declare n int; m int;
begin
  with wd as (
    select distinct on (q) q, url from (
      select regexp_replace(b->'item'->>'value', '^.*/', '') as q, replace(b->'img'->>'value', 'http://', 'https://') as url
      from net._http_response r, jsonb_array_elements(r.content::jsonb -> 'results' -> 'bindings') b
      where r.id = any(p_requests) and r.status_code = 200 and b ? 'img') s order by q, url)
  update public.places p set info = p.info || jsonb_build_object('img', wd.url)
  from wd where p.info->>'wikidata' = wd.q and not p.info ? 'img';
  get diagnostics n = row_count;
  with wd as (
    select distinct on (q) q, url from (
      select regexp_replace(b->'item'->>'value', '^.*/', '') as q, replace(b->'logo'->>'value', 'http://', 'https://') as url
      from net._http_response r, jsonb_array_elements(r.content::jsonb -> 'results' -> 'bindings') b
      where r.id = any(p_requests) and r.status_code = 200 and b ? 'logo') s order by q, url)
  update public.places p set info = p.info || jsonb_build_object('logo', wd.url)
  from wd where p.info->>'brand_wikidata' = wd.q and not p.info ? 'logo';
  get diagnostics m = row_count;
  return n + m;
end $$;

create or replace function public.places_kind(t jsonb) returns text
language sql immutable parallel safe set search_path = '' as $$
  select case
    when t->>'railway' in ('station', 'halt') or (t->>'public_transport' = 'station' and coalesce(t->>'bus', '') <> 'yes') then 'station'
    when t->>'amenity' = 'bus_station' then 'bus_station'
    when t->>'highway' = 'bus_stop' then 'bus_stop'
    when t->>'amenity' = 'ferry_terminal' or t->>'man_made' = 'pier' then 'pier'
    when t->>'amenity' in ('university', 'college') then 'university'
    when t->>'amenity' in ('school', 'kindergarten', 'childcare', 'language_school', 'music_school', 'driving_school', 'prep_school', 'training') then 'school'
    when t->>'amenity' = 'library' then 'library'
    when t->>'amenity' = 'hospital' then 'hospital'
    when t->>'amenity' in ('clinic', 'doctors', 'dentist', 'veterinary') or t ? 'healthcare' and not t ? 'amenity' then 'clinic'
    when t->>'amenity' = 'pharmacy' or t->>'shop' = 'chemist' then 'pharmacy'
    when t->>'amenity' = 'cafe' or t->>'shop' in ('coffee', 'tea') then 'cafe'
    when t->>'amenity' in ('restaurant', 'fast_food', 'food_court', 'bar', 'pub', 'ice_cream', 'biergarten') then 'restaurant'
    when t->>'shop' in ('mall', 'department_store') then 'mall'
    when t->>'shop' = 'supermarket' then 'supermarket'
    when t->>'shop' = 'convenience' then 'convenience'
    when t->>'amenity' = 'marketplace' then 'market'
    when t->>'leisure' in ('park', 'garden', 'playground', 'nature_reserve', 'recreation_ground') then 'park'
    when t->>'leisure' in ('sports_centre', 'stadium', 'fitness_centre', 'swimming_pool', 'pitch', 'track', 'sports_hall') then 'sports'
    when t->>'amenity' = 'place_of_worship' then 'temple'
    when t->>'tourism' in ('hotel', 'hostel', 'guest_house', 'motel') then 'hotel'
    when t->>'tourism' = 'apartment' then 'home'
    when t->>'tourism' in ('attraction', 'museum', 'viewpoint', 'gallery', 'zoo', 'theme_park', 'aquarium', 'artwork')
      or t->>'amenity' in ('theatre', 'arts_centre', 'events_venue', 'conference_centre', 'exhibition_centre', 'planetarium')
      or t ? 'historic' then 'attraction'
    when t->>'amenity' = 'police' then 'police'
    when t->>'amenity' = 'post_office' then 'post'
    when t->>'amenity' in ('bank', 'atm', 'bureau_de_change') then 'bank'
    when t->>'amenity' = 'fuel' then 'fuel'
    when t->>'amenity' = 'cinema' then 'cinema'
    when t->>'amenity' in ('townhall', 'community_centre', 'embassy', 'courthouse', 'fire_station', 'social_facility', 'public_building') then 'civic'
    when t ? 'place' then 'area'
    when t ? 'shop' then 'shop'
    when t ? 'office' then 'office'
    when t ? 'craft' then 'service'
    when t->>'landuse' = 'residential' or t->>'building' in ('apartments', 'residential', 'dormitory', 'condominium', 'house', 'terrace') then 'home'
    when t ? 'leisure' then 'sports'
    when t ? 'tourism' then 'attraction'
    when t ? 'building' or t->>'landuse' in ('commercial', 'retail') then 'building'
    else 'other'
  end
$$;

create or replace function public.places_rank(kind text, info jsonb) returns real
language sql immutable parallel safe set search_path = '' as $$
  select (case kind
    when 'station' then 0.7 when 'university' then 0.6 when 'mall' then 0.6 when 'hospital' then 0.6
    when 'attraction' then 0.5 when 'park' then 0.5 when 'market' then 0.5 when 'bus_station' then 0.5
    when 'school' then 0.45 when 'pier' then 0.4 when 'temple' then 0.35
    when 'area' then 0.3 when 'supermarket' then 0.3 when 'cinema' then 0.3 when 'library' then 0.3 when 'civic' then 0.3
    when 'police' then 0.25 when 'sports' then 0.25 when 'hotel' then 0.2
    when 'convenience' then 0.15 when 'clinic' then 0.15 when 'post' then 0.15 when 'building' then 0.15
    when 'pharmacy' then 0.1 when 'bank' then 0.1 when 'fuel' then 0.1 when 'cafe' then 0.1 when 'restaurant' then 0.1 when 'home' then 0.1
    when 'shop' then 0.05 when 'bus_stop' then 0.05 when 'service' then 0.05 when 'office' then 0.02 else 0 end
    + case when info ? 'wikidata' then 0.2 else 0 end)::real
$$;

create or replace function public.places_fetch(p_group text,
  p_endpoint text default 'https://overpass-api.de/api/interpreter') returns bigint
language plpgsql security definer set search_path = '' as $$
declare
  sel text := case p_group
    when 'transit' then 'nwr["railway"~"^(station|halt)$"]["name"];nwr["public_transport"="station"]["name"];'
      || 'nwr["amenity"~"^(bus_station|ferry_terminal)$"]["name"];nwr["man_made"="pier"]["name"];node["highway"="bus_stop"]["name"];'
    when 'education' then 'nwr["amenity"~"^(school|university|college|kindergarten|library)$"]["name"];'
    when 'health' then 'nwr["amenity"~"^(hospital|clinic|doctors|dentist|pharmacy)$"]["name"];'
    when 'food' then 'nwr["amenity"~"^(cafe|restaurant|fast_food|food_court)$"]["name"];'
    when 'shops' then 'nwr["shop"]["name"];'
    when 'leisure' then 'nwr["leisure"~"^(park|garden|sports_centre|stadium|fitness_centre|swimming_pool)$"]["name"];'
      || 'nwr["tourism"~"^(attraction|museum|hotel|hostel|guest_house|viewpoint|gallery|zoo|theme_park)$"]["name"];'
    when 'civic' then 'nwr["amenity"~"^(place_of_worship|marketplace|police|post_office|bank|fuel|townhall|community_centre|cinema)$"]["name"];'
      || 'node["place"~"^(suburb|neighbourhood|quarter|village)$"]["name"];'
    when 'inner' then 'nwr["name"]["building"];nwr["name"]["office"];nwr["name"]["craft"];nwr["name"]["historic"];nwr["name"]["tourism"];'
      || 'nwr["name"]["amenity"]["amenity"!~"^(parking|parking_entrance|parking_space|bicycle_parking|motorcycle_parking|toilets|bench|waste_basket|waste_disposal|recycling|vending_machine|drinking_water|telephone|post_box|shelter|charging_station|clock|fountain|grave_yard)$"];'
      || 'nwr["name"]["healthcare"];nwr["name"]["leisure"];nwr["name"]["landuse"~"^(residential|commercial|retail)$"];nwr["name"]["place"];'
  end;
  box text := case p_group when 'inner' then '13.69,100.47,13.84,100.62' else '13.49,100.26,14.08,100.95' end;
begin
  if sel is null then raise exception 'unknown group: % (use transit, education, health, food, shops, leisure, civic, inner)', p_group; end if;
  return net.http_get(
    url := p_endpoint,
    params := jsonb_build_object('data', format('[out:json][timeout:170][bbox:%s];(%s);out center tags;', box, sel)),
    headers := '{"User-Agent": "maet-places-loader/1.0"}'::jsonb,
    timeout_milliseconds := 180000);
end $$;

create or replace function public.places_reload(
  p_groups text[] default array['transit', 'education', 'health', 'food', 'shops', 'leisure', 'civic', 'inner']) returns text
language plpgsql security definer set search_path = '' as $$
begin
  insert into public.places_load (grp) select unnest(p_groups)
  on conflict (grp) do update set status = 'todo', request_id = null, tries = 0, rows = null, note = null, updated_at = now();
  perform cron.schedule('places-load', '* * * * *', 'select public.places_load_step()');
  return public.places_load_step();
end $$;

create or replace function public.places_import(p_request_id bigint) returns int
language plpgsql security definer set search_path = '' as $$
declare r record; n int;
begin
  select status_code, timed_out, error_msg, content into r from net._http_response where id = p_request_id;
  if not found then raise exception 'no answer yet for request % — wait a bit and run again', p_request_id; end if;
  if r.timed_out or r.status_code is distinct from 200 or left(ltrim(r.content), 1) <> '{' then
    raise exception 'request % failed: % %', p_request_id, r.status_code, left(coalesce(r.error_msg, r.content, ''), 300);
  end if;
  with e as (
    select x, x->'tags' as t from jsonb_array_elements(r.content::jsonb -> 'elements') x where x->'tags' ? 'name'
  ), rows as (
    select left(x->>'type', 1) || (x->>'id') as id, t,
      t->>'name' as name, t->>'name:th' as name_th, t->>'name:en' as name_en,
      public.places_kind(t) as kind,
      (select k from unnest(array['railway', 'public_transport', 'amenity', 'shop', 'leisure', 'tourism', 'highway', 'man_made', 'place',
                                    'office', 'craft', 'historic', 'healthcare', 'landuse', 'building']) k
        where t ? k limit 1) as osm_key,
      coalesce((x->>'lat')::float8, (x->'center'->>'lat')::float8) as lat,
      coalesce((x->>'lon')::float8, (x->'center'->>'lon')::float8) as lon,
      jsonb_strip_nulls(jsonb_build_object(
        'opening_hours', t->>'opening_hours', 'phone', coalesce(t->>'phone', t->>'contact:phone'),
        'website', coalesce(t->>'website', t->>'contact:website'), 'street', t->>'addr:street',
        'network', t->>'network', 'religion', t->>'religion', 'cuisine', t->>'cuisine',
        'brand', t->>'brand', 'brand_wikidata', t->>'brand:wikidata', 'wikidata', t->>'wikidata')) as info
    from e
  )
  insert into public.places as p (id, name, name_th, name_en, alt_names, kind, osm_key, osm_val, lat, lon, info, rank)
  select id, name, name_th, name_en,
    array_remove(array[t->>'alt_name', t->>'old_name', t->>'short_name', t->>'official_name', t->>'brand', t->>'brand:th', t->>'brand:en', t->>'int_name']
      || case when kind = 'station' then array['สถานี' || name, 'สถานีรถไฟฟ้า' || name,
           case when coalesce(t->>'network', '') || coalesce(t->>'operator', '') ~* 'bts' then 'bts' || name end,
           case when coalesce(t->>'network', '') || coalesce(t->>'operator', '') ~* 'mrt|metro' then 'mrt' || name end,
           case when coalesce(t->>'network', '') || coalesce(t->>'operator', '') ~* 'airport' then 'arl' || name end]
         else '{}'::text[] end, null),
    kind, osm_key, t->>osm_key, lat, lon, info, public.places_rank(kind, info)
  from rows where lat is not null
  on conflict (id) do update set
    name = excluded.name, name_th = excluded.name_th, name_en = excluded.name_en, alt_names = excluded.alt_names,
    kind = excluded.kind, osm_key = excluded.osm_key, osm_val = excluded.osm_val, lat = excluded.lat, lon = excluded.lon,
    info = excluded.info || jsonb_strip_nulls(jsonb_build_object('img', p.info->'img', 'logo', p.info->'logo')), rank = excluded.rank
  where p.src = 'osm';
  get diagnostics n = row_count;
  return n;
end $$;

create or replace function public.places_wikidata_fetch() returns bigint
language plpgsql security definer set search_path = '' as $$
begin
  return net.http_get(
    url := 'https://query.wikidata.org/sparql',
    params := jsonb_build_object('format', 'json', 'query',
      'SELECT ?item ?th ?en ?loc ?img ?cls WHERE { SERVICE wikibase:box { ?item wdt:P625 ?loc . '
      || 'bd:serviceParam wikibase:cornerSouthWest "Point(100.26 13.49)"^^geo:wktLiteral . '
      || 'bd:serviceParam wikibase:cornerNorthEast "Point(100.95 14.08)"^^geo:wktLiteral . } '
      || '?item rdfs:label ?th . FILTER(LANG(?th) = "th") '
      || 'OPTIONAL { ?item rdfs:label ?en . FILTER(LANG(?en) = "en") } OPTIONAL { ?item wdt:P18 ?img } OPTIONAL { ?item wdt:P31 ?cls } }'),
    headers := '{"User-Agent": "maet-places-loader/1.0 (school hackathon project)", "Accept": "application/sparql-results+json"}'::jsonb,
    timeout_milliseconds := 120000);
end $$;

create or replace function public.places_wikidata_import(p_request_id bigint) returns int
language plpgsql security definer set search_path = '' as $$
declare r record; n int;
begin
  select status_code, content into r from net._http_response where id = p_request_id;
  if not found then raise exception 'no answer yet for request %', p_request_id; end if;
  if r.status_code is distinct from 200 then raise exception 'request % failed: % %', p_request_id, r.status_code, left(r.content, 200); end if;
  with b as (
    select regexp_replace(x->'item'->>'value', '^.*/', '') as q, x->'th'->>'value' as th, x->'en'->>'value' as en,
      x->'loc'->>'value' as loc, replace(x->'img'->>'value', 'http://', 'https://') as img,
      regexp_replace(x->'cls'->>'value', '^.*/', '') as cls
    from jsonb_array_elements(r.content::jsonb -> 'results' -> 'bindings') x
  ), items as (
    select q, min(th) as th, min(en) as en, min(loc) as loc, min(img) as img, array_agg(distinct cls) filter (where cls is not null) as cls
    from b group by q
  ), pts as (
    select i.*, (regexp_match(loc, 'Point\(([-0-9.]+) ([-0-9.]+)\)'))[2]::float8 as lat,
                (regexp_match(loc, 'Point\(([-0-9.]+) ([-0-9.]+)\)'))[1]::float8 as lon
    from items i where loc like 'Point(%'
  ), kinds as (
    select p.*, case
      when th ~ '^(วัด|โบสถ์|มัสยิด|ศาลเจ้า|ศาสนสถาน)' or cls && array['Q5393308','Q44539','Q16970','Q32815','Q1370598','Q842402'] then 'temple'
      when th ~ '^(มหาวิทยาลัย|วิทยาลัย|สถาบัน|คณะ)' or cls && array['Q3918','Q902104','Q875538','Q189004','Q1371037'] then 'university'
      when th ~ '^(โรงเรียน|สาธิต)' or cls && array['Q3914','Q9842','Q159334','Q9826'] then 'school'
      when th ~ '^(โรงพยาบาล|ศูนย์การแพทย์)' or cls && array['Q16917'] then 'hospital'
      when th ~ '^สถานีตำรวจ' then 'police'
      when th ~ '^สถานี' or cls && array['Q55488','Q928830','Q1793804'] then 'station'
      when th ~ '^(สวน|อุทยาน)' or cls && array['Q22698','Q1107656'] then 'park'
      when th ~ '^ตลาด' or cls && array['Q330284'] then 'market'
      when cls && array['Q11315','Q216107'] then 'mall'
      when th ~ '^(พิพิธภัณฑ์|อนุสาวรีย์|พระราชวัง|วัง|หอศิลป์|ป้อม|พระบรมรูป)' or cls && array['Q33506','Q207694','Q570116','Q4989906','Q16560','Q23413','Q839954'] then 'attraction'
      when th ~ '^(สถานทูต|สถานเอกอัครราชทูต|กระทรวง|กรม|ศาล|สำนักงานเขต)' or cls && array['Q3917681'] then 'civic'
      when th ~ '^(แขวง|เขต|ย่าน|ตำบล)' then 'area'
      when th ~ '^(ถนน|ซอย)' or cls && array['Q34442','Q79007'] then 'road'
      when th ~ '^(อาคาร|ตึก|คอนโด)' or cls && array['Q41176','Q11303','Q1021645','Q13402009'] then 'building'
      when th ~ '^(โรงแรม)' or cls && array['Q27686'] then 'hotel'
      else 'other' end as kind
    from pts p
  ), linked as (
    select distinct info->>'wikidata' as q from public.places where info ? 'wikidata' and src <> 'wikidata'
  )
  insert into public.places as pl (id, name, name_th, name_en, kind, lat, lon, info, rank, src)
  select 'wd:' || k.q, k.th, k.th, k.en, k.kind, k.lat, k.lon,
    jsonb_strip_nulls(jsonb_build_object('wikidata', k.q, 'img', case when k.img like 'https://commons.wikimedia.org/wiki/Special:FilePath/%' then k.img end)),
    public.places_rank(k.kind, '{"wikidata": 1}'::jsonb), 'wikidata'
  from kinds k left join linked l on l.q = k.q
  where l.q is null                                                                -- OSM already links it
    and k.lat between 13.49 and 14.08 and k.lon between 100.26 and 100.95
    and not exists (select 1 from public.places o where o.src = 'osm'                  -- same name close by in OSM
                      and o.lat between k.lat - 0.002 and k.lat + 0.002 and o.lon between k.lon - 0.002 and k.lon + 0.002
                      and o.search like '%|' || public.places_norm(k.th) || '|%')
  on conflict (id) do update set name = excluded.name, name_th = excluded.name_th, name_en = excluded.name_en,
    kind = excluded.kind, lat = excluded.lat, lon = excluded.lon,
    info = excluded.info || jsonb_strip_nulls(jsonb_build_object('logo', pl.info->'logo')), rank = excluded.rank
  where pl.src = 'wikidata';
  get diagnostics n = row_count;
  return n;
end $$;

create or replace function public.places_is_event(name text, name_en text) returns boolean
language sql immutable parallel safe set search_path = '' as $$
  select coalesce(name ~ '^(เหตุ|เหตุการณ์|ยุทธ|กบฏ|วิกฤต|คดี|อุบัติเหตุ|รัฐประหาร|การลอบ|การสังหาร|การประท้วง|การชุมนุม|การล้อม|การรบ|การโจมตี|การเผา|ไฟไหม้|เพลิงไหม้|อุทกภัย|น้ำท่วม|การสลาย|การจลาจล|การวางระเบิด|ระเบิด|การยึด|การปิดล้อม)', false)
      or coalesce(name_en ~* '(bombing|massacre|protest|attack|crisis|riot|coup|fire\M|flood|incident|shooting|crash|uprising|siege|battle|explosion|rally|demonstration|killing|murder|disaster)', false)
$$;

create or replace function public.places_skip_events() returns trigger
language plpgsql set search_path = '' as $$
begin
  if new.src = 'wikidata' and new.kind <> 'hotel' and public.places_is_event(new.name, new.name_en) then
    return null;  -- skip this row
  end if;
  return new;
end $$;

create or replace function public.places_load_done() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if new.status = 'done' and not exists (select 1 from public.places_load where status in ('todo', 'waiting') and grp <> new.grp) then
    perform public.places_set_lines();
  end if;
  return new;
end $$;

create or replace function public.places_set_lines() returns int
language plpgsql security definer set search_path = '' as $$
declare n int;
begin
  update public.places set kind = 'pier' where kind = 'station' and name ~* '(pier|ท่าเรือ)';
  update public.places set info = info - 'lines' - 'sys' where kind = 'station' and (info ? 'lines' or info ? 'sys');
  with m as (  -- a station matches a line stop with the same name within ~1 km, or any line stop within ~60 m
    select p.id, s.line, l.sys, l.name_th, l.name_en, l.colour,
           power(p.lat - s.lat, 2) + power(p.lon - s.lon, 2) as d2
    from public.places p
    join public.transit_stations s on s.lat between p.lat - 0.01 and p.lat + 0.01 and s.lon between p.lon - 0.01 and p.lon + 0.01
    join public.transit_lines l on l.code = s.line
    where p.kind = 'station' and p.src = 'osm'
      and (p.search like '%|' || public.places_norm(s.name) || '|%'
           or (abs(p.lat - s.lat) < 0.0006 and abs(p.lon - s.lon) < 0.0006))
  ), best as (  -- two systems at one stop (BTS + ARL พญาไท): the nearer one names this station
    select distinct on (id) id, sys from m order by id, d2
  ), agg as (
    select m.id, b.sys, jsonb_agg(distinct jsonb_build_object('code', m.line, 'th', m.name_th, 'en', m.name_en, 'colour', m.colour)) as lines
    from m join best b on b.id = m.id and b.sys = m.sys group by m.id, b.sys
  )
  update public.places p set info = p.info || jsonb_build_object('sys', a.sys, 'lines', a.lines)
  from agg a where p.id = a.id;
  get diagnostics n = row_count;
  update public.places set info = info || '{"sys": "รถไฟ"}'
  where kind = 'station' and src = 'osm' and not info ? 'sys'
    and (coalesce(info->>'network', '') ~ '(การรถไฟ|SRT|State Railway)' or (osm_key = 'railway' and osm_val in ('station', 'halt')));
  delete from public.places o using public.places s
  where o.src = 'overture' and o.kind = 'station' and s.src = 'osm' and s.info ? 'lines'
    and o.lat between s.lat - 0.0025 and s.lat + 0.0025 and o.lon between s.lon - 0.0025 and s.lon + 0.0025;
  return n;
end $$;

create or replace function public.nearby_places(p_kinds text[], p_lat double precision, p_lon double precision,
  p_lim int default 20, p_radius_m int default 3000, p_q text[] default null)
returns table (id text, name text, name_th text, name_en text, kind text, osm_key text, osm_val text,
  lat double precision, lon double precision, info jsonb, area text, near jsonb, dist_m double precision, match real)
language sql stable security definer set search_path = public, extensions as $$
  with c as (
    select least(greatest(coalesce(p_radius_m, 3000), 100), 20000) as r
  ), close_by as (
    select p.*, 6371000 * sqrt(power(radians(p.lat - p_lat), 2) + power(radians(p.lon - p_lon) * cos(radians(p_lat)), 2)) as dist_m
    from places p, c
    where p.kind = any(p_kinds)
      and p.lat between p_lat - c.r / 111320.0 and p_lat + c.r / 111320.0
      and p.lon between p_lon - c.r / (111320.0 * cos(radians(p_lat))) and p_lon + c.r / (111320.0 * cos(radians(p_lat)))
      and (p_q is null or exists (select 1 from unnest(p_q) x where p.search like '%' || places_norm(x) || '%'))
  ), top as (
    select b.* from close_by b, c where b.dist_m <= c.r order by b.dist_m limit least(greatest(coalesce(p_lim, 20), 1), 50)
  )
  select t.id, t.name, t.name_th, t.name_en, t.kind, t.osm_key, t.osm_val, t.lat, t.lon, t.info,
    n.nr->>'local', n.nr, t.dist_m, 0::real
  from top t cross join lateral (select places_near(t.id, t.lat, t.lon) as nr) n
  order by t.dist_m
$$;

create or replace function public.places_near(p_id text, p_lat double precision, p_lon double precision) returns jsonb
language sql stable security definer set search_path = '' as $$
  select jsonb_strip_nulls(jsonb_build_object(
    'mall', (select m.name from public.places m   -- real malls only (OSM shop=mall): Overture calls many single shops "malls"
             where m.kind = 'mall' and m.src = 'osm' and m.osm_val = 'mall' and m.id <> p_id
               and m.lat between p_lat - 0.0025 and p_lat + 0.0025 and m.lon between p_lon - 0.0025 and p_lon + 0.0025
             order by (m.info ? 'wikidata') desc, power(m.lat - p_lat, 2) + power(m.lon - p_lon, 2) limit 1),
    'station', (select jsonb_build_object('name', s.name, 'sys', s.info->>'sys', 'lines', s.info->'lines',
                  'm', round(6371000 * sqrt(power(radians(s.lat - p_lat), 2) + power(radians(s.lon - p_lon) * cos(radians(p_lat)), 2))))
                from public.places s
                where s.kind = 'station' and s.info->>'sys' in ('BTS', 'MRT', 'ARL', 'SRT') and s.id <> p_id
                  and s.lat between p_lat - 0.012 and p_lat + 0.012 and s.lon between p_lon - 0.012 and p_lon + 0.012
                order by power(s.lat - p_lat, 2) + power(s.lon - p_lon, 2) limit 1),
    'local', (select a.name from public.places a
              where a.kind = 'area' and a.osm_val in ('neighbourhood', 'quarter', 'village') and a.id <> p_id
                and a.lat between p_lat - 0.012 and p_lat + 0.012 and a.lon between p_lon - 0.012 and p_lon + 0.012
              order by power(a.lat - p_lat, 2) + power(a.lon - p_lon, 2) limit 1),
    'district', (select a.name from public.places a
                 where a.kind = 'area' and a.osm_val = 'suburb'
                   and a.lat between p_lat - 0.06 and p_lat + 0.06 and a.lon between p_lon - 0.06 and p_lon + 0.06
                 order by power(a.lat - p_lat, 2) + power(a.lon - p_lon, 2) limit 1)))
$$;

create or replace function public.places_prewarm() returns bigint
language sql security definer set search_path = '' as $$
  select extensions.pg_prewarm('public.places_search_trgm_major'::regclass) + extensions.pg_prewarm('public.places_search_trgm'::regclass)
       + extensions.pg_prewarm('public.places'::regclass)
$$;

create or replace function public.search_places(p_q text, p_q2 text default null,
  p_lat double precision default null, p_lon double precision default null, p_lim int default 8, p_more text[] default null)
returns table (id text, name text, name_th text, name_en text, kind text, osm_key text, osm_val text,
  lat double precision, lon double precision, info jsonb, area text, near jsonb, dist_m double precision, match real)
language plpgsql stable security definer set search_path = public, extensions set enable_seqscan = off as $fn$
declare
  terms text[] := array(select distinct x from unnest(array[places_norm(p_q), places_norm(p_q2)]
                    || coalesce(array(select places_norm(m) from unnest(p_more) m), '{}')) x where length(x) >= 2);
  toks text[] := array(select distinct places_norm(w) from regexp_split_to_table(coalesce(p_q, ''), '\s+') w
                   where length(places_norm(w)) >= 2);
  t text; e text; w text := ''; ex text := ''; pre text := ''; fz text := ''; tk text := ''; n int; src text;
begin
  if cardinality(terms) = 0 then return; end if;
  foreach t in array terms loop
    e := replace(replace(t, '\', '\\'), '%', '\%');
    w := w || case when w = '' then '' else ' or ' end
      || format('p.search like %L', case when length(t) >= 3 then '%' || e || '%' else '%|' || e || '|%' end);
    ex := ex || case when ex = '' then '' else ' or ' end || format('p.search like %L', '%|' || e || '|%');
    pre := pre || case when pre = '' then '' else ' or ' end || format('p.search like %L', '%|' || e || '%');
    if length(t) >= 4 then fz := fz || case when fz = '' then '' else ' or ' end || format('p.search %%> %L', t); end if;
  end loop;
  if cardinality(toks) >= 2 then
    foreach t in array toks loop
      e := replace(replace(t, '\', '\\'), '%', '\%');
      tk := tk || case when tk = '' then '' else ' and ' end || format('p.search like %L', '%' || e || '%');
    end loop;
    w := w || ' or (' || tk || ')';
  end if;
  src := format('select p.* from places p where $1 is not null and p.lat between $1 - 0.015 and $1 + 0.015'
             || ' and p.lon between $2 - 0.015 and $2 + 0.015 and (%s)'
             || ' union all select p.* from places p where p.rank >= 0.3::real and (%s)', w, w);
  execute format('select count(*) from (%s) z', src) into n using p_lat, p_lon;  -- no LIMIT: with one the planner reads the whole table
  if n < 5 then src := src || format(' union all select p.* from places p where (%s)', w); end if;
  if n >= 3 or fz = '' then fz := 'false'; end if;
  return query execute format($q$
    with hit as (
      select distinct on (u.id) u.id, u.name, u.name_th, u.name_en, u.kind, u.osm_key, u.osm_val, u.lat, u.lon, u.info, u.rank,
        (case when %2$s then 3 when %3$s then 2 when %5$s then 1.5 else 1 end)::real as m
      from (%6$s) u
      cross join lateral (select u.search) p(search)
      order by u.id
    ), fuzzy as (
      select p.id, p.name, p.name_th, p.name_en, p.kind, p.osm_key, p.osm_val, p.lat, p.lon, p.info, p.rank, 0.5::real as m
      from places p where (%4$s) and not (%1$s)
    ), scored as (
      select h.*, case when $1 is null or $2 is null then null else
        6371000 * sqrt(power(radians(h.lat - $1), 2) + power(radians(h.lon - $2) * cos(radians($1)), 2)) end as dist_m
      from (select * from hit union all select * from fuzzy) h
    ), top as (
      select s.*, s.m + s.rank * 0.6 - coalesce(0.35 * ln(1 + s.dist_m / 1000), 0) as score
      from scored s order by score desc limit $3
    )
    select t.id, t.name, t.name_th, t.name_en, t.kind, t.osm_key, t.osm_val, t.lat, t.lon, t.info,
      n.nr->>'local', n.nr, t.dist_m, t.m
    from top t cross join lateral (select places_near(t.id, t.lat, t.lon) as nr) n
    order by t.score desc
  $q$, w, ex, pre, fz, case when tk = '' then 'false' else '(' || tk || ')' end, src)
  using p_lat, p_lon, least(greatest(coalesce(p_lim, 8), 1), 20);
end $fn$;

create or replace function public.places_copy_start(p_url text, p_key text) returns text
language plpgsql security definer set search_path = '' as $$
begin
  delete from public.places_copy;
  delete from public.places_copy_src;
  insert into public.places_copy_src (url, key, bounds_request) values (p_url, p_key,
    net.http_post(url := p_url || '/rest/v1/rpc/places_export_bounds', body := '{}'::jsonb,
      headers := jsonb_build_object('apikey', p_key, 'Content-Type', 'application/json'), timeout_milliseconds := 30000));
  perform cron.schedule('places-copy', '* * * * *', 'select public.places_copy_step()');
  return 'started: watch with  select status, count(*), sum(rows) from places_copy group by 1;';
end $$;

create or replace function public.places_copy_step() returns text
language plpgsql security definer set search_path = '' as $$
declare s record; r record; g record; b text[]; n int; busy int;
begin
  if not pg_try_advisory_xact_lock(424242) then return 'another run is busy'; end if;
  select * into s from public.places_copy_src;
  if not found then return 'not started'; end if;
  if not exists (select 1 from public.places_copy) then  -- 1. the page list from the old project
    select status_code, content into r from net._http_response where id = s.bounds_request;
    if not found then return 'waiting for the page list'; end if;
    if r.status_code is distinct from 200 then
      update public.places_copy_src set bounds_request = net.http_post(url := s.url || '/rest/v1/rpc/places_export_bounds',
        body := '{}'::jsonb, headers := jsonb_build_object('apikey', s.key, 'Content-Type', 'application/json'), timeout_milliseconds := 30000);
      return 'page list failed (' || coalesce(r.status_code::text, '?') || '), asked again';
    end if;
    b := array(select jsonb_array_elements_text(r.content::jsonb));
    insert into public.places_copy (page, from_id, to_id) select i, b[i], b[i + 1] from generate_series(1, cardinality(b)) i;
  end if;
  for g in select * from public.places_copy where status = 'waiting' order by page limit 40 loop  -- 2. import arrived pages
    select status_code, content into r from net._http_response where id = g.request_id;
    if not found then
      if g.updated_at < now() - interval '5 minutes' then
        update public.places_copy set status = 'todo', note = 'no answer in 5 min', updated_at = now() where page = g.page;
      end if;
      continue;
    end if;
    if r.status_code = 200 and left(ltrim(r.content), 1) = '[' then
      insert into public.places (id, name, name_th, name_en, alt_names, aliases, kind, osm_key, osm_val, lat, lon, info, rank, src)
      select x.id, x.name, x.name_th, x.name_en, coalesce(x.alt_names, '{}'), coalesce(x.aliases, '{}'), x.kind, x.osm_key, x.osm_val,
             x.lat, x.lon, coalesce(x.info, '{}'), coalesce(x.rank, 0), coalesce(x.src, 'osm')
      from jsonb_to_recordset(r.content::jsonb) as x(id text, name text, name_th text, name_en text, alt_names text[], aliases text[],
        kind text, osm_key text, osm_val text, lat double precision, lon double precision, info jsonb, rank real, src text)
      on conflict (id) do nothing;
      get diagnostics n = row_count;
      update public.places_copy set status = 'done', rows = n, note = null, updated_at = now() where page = g.page;
    else
      update public.places_copy set status = case when tries >= 10 then 'failed' else 'todo' end,
        note = coalesce(r.status_code::text, '?') || ' ' || left(coalesce(r.content, ''), 80), updated_at = now() where page = g.page;
    end if;
  end loop;
  select count(*) into busy from public.places_copy where status = 'waiting';  -- 3. ask for more pages (60 at a time)
  for g in select * from public.places_copy where status = 'todo' order by page limit greatest(0, 60 - busy) loop
    update public.places_copy set status = 'waiting', tries = tries + 1, updated_at = now(),
      request_id = net.http_get(url := s.url || '/rest/v1/places',
        params := jsonb_build_object('select', 'id,name,name_th,name_en,alt_names,aliases,kind,osm_key,osm_val,lat,lon,info,rank,src',
          'order', 'id', 'limit', '1000',
          'and', '(id.gte."' || g.from_id || '"' || coalesce(',id.lt."' || g.to_id || '"', '') || ')'),
        headers := jsonb_build_object('apikey', s.key), timeout_milliseconds := 60000)
    where page = g.page;
  end loop;
  if not exists (select 1 from public.places_copy where status in ('todo', 'waiting')) then  -- 4. all done
    perform cron.unschedule('places-copy');
    analyze public.places;
    perform public.places_prewarm();
    return 'done: ' || (select count(*) from public.places) || ' places';
  end if;
  return (select string_agg(status || ' ' || c, ', ' order by status) from (select status, count(*) c from public.places_copy group by 1) z);
end $$;

create trigger places_search before insert or update on public.places
  for each row execute function public.places_set_search();

create trigger places_skip_events before insert on public.places
  for each row execute function public.places_skip_events();

create trigger places_load_done after update of status on public.places_load
  for each row when (new.status = 'done') execute function public.places_load_done();

-- Who may call what: search is public; loaders, copy and prewarm are for the database only.
revoke execute on function public.search_places(text, text, double precision, double precision, int, text[]) from public;
revoke execute on function public.nearby_places(text[], double precision, double precision, int, int, text[]) from public;
revoke execute on function public.places_near(text, double precision, double precision) from public;
grant execute on function public.search_places(text, text, double precision, double precision, int, text[]) to anon, authenticated;
grant execute on function public.nearby_places(text[], double precision, double precision, int, int, text[]) to anon, authenticated;
grant execute on function public.places_near(text, double precision, double precision) to anon, authenticated;
revoke execute on function public.places_upsert(text, jsonb) from public, anon, authenticated;
revoke execute on function public.places_images_fetch() from public, anon, authenticated;
revoke execute on function public.places_images_apply(bigint[]) from public, anon, authenticated;
revoke execute on function public.places_fetch(text, text) from public, anon, authenticated;
revoke execute on function public.places_import(bigint) from public, anon, authenticated;
revoke execute on function public.places_load_step() from public, anon, authenticated;
revoke execute on function public.places_reload(text[]) from public, anon, authenticated;
revoke execute on function public.places_wikidata_fetch() from public, anon, authenticated;
revoke execute on function public.places_wikidata_import(bigint) from public, anon, authenticated;
revoke execute on function public.places_set_lines() from public, anon, authenticated;
revoke execute on function public.places_load_done() from public, anon, authenticated;
revoke execute on function public.places_prewarm() from public, anon, authenticated;
revoke execute on function public.places_copy_start(text, text) from public, anon, authenticated;
revoke execute on function public.places_copy_step() from public, anon, authenticated;

select cron.schedule('places-prewarm', '*/10 * * * *', 'select public.places_prewarm()');
