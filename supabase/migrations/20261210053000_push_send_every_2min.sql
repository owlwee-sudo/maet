-- "Fire near you" alerts: run push-send every 2 minutes instead of 5 (with the fires function cache at 5 min,
-- our part of the delay after NASA publishes a satellite pass drops from about 20 min to about 7 min).
-- Other alerts are unchanged: each one is guarded by its own window and "last sent" field in push_subs.last.
select cron.unschedule('push-send-5min');
select cron.schedule(
  'push-send-2min',
  '*/2 * * * *',
  $$
  select net.http_post(
    url     := 'https://etjrrshffpkjsxppbhpj.supabase.co/functions/v1/push-send',
    headers := jsonb_build_object(
      'Content-Type', 'application/json',
      'x-collector-secret', (select decrypted_secret from vault.decrypted_secrets where name = 'collect_pm25_secret')
    ),
    body := '{}'::jsonb,
    timeout_milliseconds := 60000
  );
  $$
);
