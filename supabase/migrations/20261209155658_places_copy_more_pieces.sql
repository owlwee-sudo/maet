-- 250-row pieces no longer time out on the old project: ask 12 pieces at a time instead of 6.
do $$
declare d text;
begin
  d := pg_get_functiondef('public.places_copy_step()'::regprocedure);
  if position('greatest(0, 6 - busy)' in d) = 0 then raise exception 'places_copy_step is not the expected version'; end if;
  d := replace(replace(d, 'greatest(0, 6 - busy)', 'greatest(0, 12 - busy)'), '(6 at a time)', '(12 at a time)');
  execute d;
end $$;
