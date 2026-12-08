-- Count from the first hour that most stations reported (when collection began),
-- not from the oldest reading of a station that stopped reporting long ago.
create or replace view public.pm25_missing_hours with (security_invoker = true) as
with per_hour as (
  select measured_at, count(*) n from public.pm25_readings group by 1
), half as (
  select count(*) / 2 as n from public.stations
), first_good as (
  select min(measured_at) as t from per_hour, half where per_hour.n >= half.n
)
select h.hour, coalesce(p.n, 0) as readings
from first_good,
     generate_series(greatest(first_good.t, date_trunc('hour', now() - interval '7 days')),
                     date_trunc('hour', now() - interval '1 hour'), interval '1 hour') h(hour)
left join per_hour p on p.measured_at = h.hour
where coalesce(p.n, 0) < (select n from half);
