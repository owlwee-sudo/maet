-- Run the collect-pm25 Edge Function every hour at :25 (Air4Thai posts the hour by then).
-- The anon key is public (it ships in the web page), so it is fine to keep here.
create extension if not exists pg_cron;
create extension if not exists pg_net;

select cron.schedule(
  'collect-pm25-hourly',
  '25 * * * *',
  $$
  select net.http_post(
    url     := 'https://dmkndixpblxzkaaytzyy.supabase.co/functions/v1/collect-pm25',
    headers := jsonb_build_object(
      'Content-Type', 'application/json',
      'Authorization', 'Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImRta25kaXhwYmx4emthYXl0enl5Iiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTY3MzAwNzgsImV4cCI6MjExMjMwNjA3OH0.Olmdwyq7pArBcAg5CwhyyrHIgryI0l14tg23Zps7rFs'
    ),
    timeout_milliseconds := 60000
  );
  $$
);

-- keep 1 year of hourly readings
select cron.schedule('prune-pm25', '0 3 * * *',
  $$ delete from public.pm25_readings where measured_at < now() - interval '1 year' $$);
