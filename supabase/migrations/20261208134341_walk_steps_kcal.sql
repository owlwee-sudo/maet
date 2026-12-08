-- Step counting + calories for each walk
alter table public.walks
  add column ended_at    timestamptz,
  add column steps       int  check (steps >= 0),
  add column step_source text check (step_source in ('sensor','gps')),
  add column kcal        real check (kcal >= 0);

-- monthly totals now include steps, distance and calories
create or replace view public.my_dose_by_month with (security_invoker = true) as
select user_id, date_trunc('month', started_at at time zone 'Asia/Bangkok')::date as month,
       count(*) as walks, sum(duration_s)/60 as minutes, sum(dose) as dose,
       count(*) filter (where max_pm25 > threshold) as walks_over_threshold,
       sum(steps) as steps, sum(distance_m) as distance_m, sum(kcal) as kcal
from public.walks group by user_id, 2;

-- daily totals (Bangkok days) for the step chart
create view public.my_steps_by_day with (security_invoker = true) as
select user_id, (started_at at time zone 'Asia/Bangkok')::date as day,
       count(*) as walks, sum(steps) as steps, sum(distance_m) as distance_m,
       sum(kcal) as kcal, sum(duration_s)/60 as minutes
from public.walks group by user_id, 2;
