-- The old project still times out on many 1000-row pages (its rows are stored in map order, so an id range reads
-- pages from all over the disk). Fetch each page in pieces of 250 rows: after a full piece, the page continues from
-- the last id it got (that one row comes again and is skipped by "on conflict do nothing").
create or replace function public.places_copy_step() returns text
language plpgsql security definer set search_path = '' as $$
declare s record; r record; g record; b text[]; n int; got int; last_id text; busy int;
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
  for g in select * from public.places_copy where status = 'waiting' order by page loop  -- 2. import arrived pieces
    select status_code, content into r from net._http_response where id = g.request_id;
    if not found then
      if g.updated_at < now() - interval '2 minutes' then
        update public.places_copy set status = 'todo', note = 'no answer in 2 min', updated_at = now() where page = g.page;
      end if;
      continue;
    end if;
    if r.status_code = 200 and left(ltrim(r.content), 1) = '[' then
      got := jsonb_array_length(r.content::jsonb);
      last_id := r.content::jsonb -> (got - 1) ->> 'id';
      insert into public.places (id, name, name_th, name_en, alt_names, aliases, kind, osm_key, osm_val, lat, lon, info, rank, src)
      select x.id, x.name, x.name_th, x.name_en, coalesce(x.alt_names, '{}'), coalesce(x.aliases, '{}'), x.kind, x.osm_key, x.osm_val,
             x.lat, x.lon, coalesce(x.info, '{}'), coalesce(x.rank, 0), coalesce(x.src, 'osm')
      from jsonb_to_recordset(r.content::jsonb) as x(id text, name text, name_th text, name_en text, alt_names text[], aliases text[],
        kind text, osm_key text, osm_val text, lat double precision, lon double precision, info jsonb, rank real, src text)
      on conflict (id) do nothing;
      get diagnostics n = row_count;
      if got >= 250 and last_id is not null then  -- more in this page: go on from the last id
        update public.places_copy set status = 'todo', from_id = last_id, tries = 0, rows = coalesce(rows, 0) + n, note = null, updated_at = now()
        where page = g.page;
      else
        update public.places_copy set status = 'done', rows = coalesce(rows, 0) + n, note = null, updated_at = now() where page = g.page;
      end if;
    else
      update public.places_copy set status = case when tries >= 30 then 'failed' else 'todo' end,
        note = coalesce(r.status_code::text, '?') || ' ' || left(coalesce(r.content, ''), 80), updated_at = now() where page = g.page;
    end if;
  end loop;
  select count(*) into busy from public.places_copy where status = 'waiting';  -- 3. ask for more pieces (6 at a time)
  for g in select * from public.places_copy where status = 'todo' order by tries, page limit greatest(0, 6 - busy) loop
    update public.places_copy set status = 'waiting', tries = tries + 1, updated_at = now(),
      request_id = net.http_get(url := s.url || '/rest/v1/places',
        params := jsonb_build_object('select', 'id,name,name_th,name_en,alt_names,aliases,kind,osm_key,osm_val,lat,lon,info,rank,src',
          'order', 'id', 'limit', '250',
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
revoke execute on function public.places_copy_step() from public, anon, authenticated;
