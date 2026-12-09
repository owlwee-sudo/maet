-- Every 5 minutes: push-send checks saved phones and sends the alerts that are due (morning, evening, dust spike, fire smoke).
-- Same secret as the PM2.5 collector (Vault); push-send has verify_jwt off and checks this header itself.
select cron.schedule(
  'push-send-5min',
  '*/5 * * * *',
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
