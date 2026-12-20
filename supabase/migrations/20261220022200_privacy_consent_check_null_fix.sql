-- Follow-up to 20261219140000_privacy_consent_retention.sql (applied 20 Dec 2026, 02:21 UTC, on Trin's yes).
-- A consent record with "at" and "v" but no "age" made the check return NULL, which Postgres treats as a pass.
-- coalesce(..., false) makes a missing or unknown age a fail. Still NOT VALID: existing rows are left as they are.
alter table public.profiles drop constraint profiles_health_needs_consent;
alter table public.profiles add constraint profiles_health_needs_consent check (
  case when coalesce(prefs->>'share', 'false') = 'true'
       then coalesce(prefs #>> '{consent,health,age}' in ('adult', 'guardian'), false)
            and nullif(prefs #>> '{consent,health,at}', '') is not null
            and nullif(prefs #>> '{consent,health,v}', '') is not null
       else not (prefs ? 'profile' or prefs ? 'trip')
  end
) not valid;
