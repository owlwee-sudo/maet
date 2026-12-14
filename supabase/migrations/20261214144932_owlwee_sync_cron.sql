-- Every 15 minutes: owlwee-sync asks owlwee.co who was suspended, blocked, given a role or deleted.
-- Same secret as the PM2.5 collector (Vault); owlwee-sync has verify_jwt off and checks this header itself.
-- Run this after owlwee-sync is deployed.
select cron.schedule(
  'owlwee-sync-15min',
  '8-59/15 * * * *',
  $$
  select net.http_post(
    url     := 'https://etjrrshffpkjsxppbhpj.supabase.co/functions/v1/owlwee-sync',
    headers := jsonb_build_object(
      'Content-Type', 'application/json',
      'x-collector-secret', (select decrypted_secret from vault.decrypted_secrets where name = 'collect_pm25_secret')
    ),
    body := '{}'::jsonb,
    timeout_milliseconds := 60000
  );
  $$
);
