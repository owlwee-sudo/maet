-- The public Overpass servers are often "at capacity" (502). Add a 4th server (maps.mail.ru) to the loader's rotation.
do $do$
declare d text;
begin
  d := pg_get_functiondef('public.places_load_step()'::regprocedure);
  if position($r$'https://overpass-api.de/api/interpreter'];$r$ in d) = 0 or position($r$eps[1 + g.tries % 3]$r$ in d) = 0 then
    raise exception 'places_load_step is not the expected version'; end if;
  d := replace(d, $r$'https://overpass-api.de/api/interpreter'];$r$, $r$'https://overpass-api.de/api/interpreter',
                      'https://maps.mail.ru/osm/tools/overpass/api/interpreter'];$r$);
  d := replace(d, $r$eps[1 + g.tries % 3]$r$, $r$eps[1 + g.tries % cardinality(eps)]$r$);
  execute d;
end $do$;
