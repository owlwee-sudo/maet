-- More OpenStreetMap places. The first load missed about a third of the named places in inner Bangkok (for example
-- อาคารวรรณสรณ์, a 16-floor office building), so this adds loader groups that take EVERY named place (not roads, routes,
-- borders, power lines, barriers, railway lines) in the Bangkok area, in 4 tiles, plus places that have only a Thai or English
-- name (name:th / name:en) and no plain `name`. Run:  select places_reload(array['named1','named2','named3','named4','named_alt']);
do $do$
declare d text;
begin
  -- places_fetch: new groups and tile boxes
  d := pg_get_functiondef('public.places_fetch(text, text)'::regprocedure);
  if position($r$  end;
  box text := case p_group when 'inner' then '13.69,100.47,13.84,100.62' else '13.49,100.26,14.08,100.95' end;$r$ in d) = 0
     or position($r$declare
  sel text := case p_group$r$ in d) = 0 then raise exception 'places_fetch is not the expected version'; end if;
  d := replace(d, $r$declare
  sel text := case p_group$r$, $r$declare
  nsel text := 'nwr["name"][!"highway"][!"waterway"][!"route"][!"boundary"][!"railway"][!"power"][!"barrier"];';
  asel text := 'nwr[~"^name:(th|en)$"~"."][!"name"][!"highway"][!"waterway"][!"route"][!"boundary"][!"railway"][!"power"][!"barrier"];';
  sel text := case p_group$r$);
  d := replace(d, $r$  end;
  box text := case p_group when 'inner' then '13.69,100.47,13.84,100.62' else '13.49,100.26,14.08,100.95' end;$r$, $r$    when 'named1' then nsel
    when 'named2' then nsel
    when 'named3' then nsel
    when 'named4' then nsel
    when 'named_alt' then asel
  end;
  box text := case p_group
    when 'inner' then '13.69,100.47,13.84,100.62'
    when 'named1' then '13.49,100.26,13.785,100.605'
    when 'named2' then '13.49,100.605,13.785,100.95'
    when 'named3' then '13.785,100.26,14.08,100.605'
    when 'named4' then '13.785,100.605,14.08,100.95'
    else '13.49,100.26,14.08,100.95' end;$r$);
  execute d;

  -- places_import: a place may have only name:th or name:en
  d := pg_get_functiondef('public.places_import(bigint)'::regprocedure);
  if position($r$where x->'tags' ? 'name'$r$ in d) = 0 or position($r$t->>'name' as name,$r$ in d) = 0 then
    raise exception 'places_import is not the expected version'; end if;
  d := replace(d, $r$where x->'tags' ? 'name'$r$, $r$where x->'tags' ?| array['name', 'name:th', 'name:en']$r$);
  d := replace(d, $r$t->>'name' as name,$r$, $r$coalesce(t->>'name', t->>'name:th', t->>'name:en') as name,$r$);
  execute d;
end $do$;
