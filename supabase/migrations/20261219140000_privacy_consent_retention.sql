-- Privacy: health consent guard and time limits (legalhandoff.md items 1, 3 and 10). Written 19 Dec 2026.
-- NOT applied yet: run it only after Trin says yes, because it deletes real people's data on a schedule.
--
-- What it does:
-- 1. profiles.prefs may hold health info and a saved trip only together with a consent record
--    {"share": true, "consent": {"health": {"v": ..., "at": ..., "age": "adult" | "guardian"}}}.
--    NOT VALID: the rows already there are left as they are (the app asks those people again), every new write is checked.
-- 2. profiles.updated_at now moves on every change, so "last used" can be measured.
-- 3. A daily job (04:20 UTC):
--    - feedback: technical log and personal settings removed after 90 days, the whole message deleted after 12 months;
--    - maet accounts (owlwee sign-ins only) with no sign-in, no session refresh and no settings change for 12 months
--      are deleted, which takes their profile, saved trips, walks and place-owner links with them (ON DELETE CASCADE).
--      Their owlwee.co account is not touched; signing in to maet again starts a fresh maet account.

-- 1. Health info only with a consent record ------------------------------------------------------
alter table public.profiles add constraint profiles_health_needs_consent check (
  case when coalesce(prefs->>'share', 'false') = 'true'
       then prefs #>> '{consent,health,age}' in ('adult', 'guardian')
            and nullif(prefs #>> '{consent,health,at}', '') is not null
            and nullif(prefs #>> '{consent,health,v}', '') is not null
       else not (prefs ? 'profile' or prefs ? 'trip')
  end
) not valid;

-- 2. updated_at follows every change -------------------------------------------------------------
create or replace function private.touch_updated_at() returns trigger
language plpgsql set search_path = '' as $$
begin
  new.updated_at := now();
  return new;
end $$;
revoke execute on function private.touch_updated_at() from public, anon, authenticated;

drop trigger if exists profiles_touch_updated_at on public.profiles;
create trigger profiles_touch_updated_at before update on public.profiles
  for each row execute function private.touch_updated_at();

-- 3. Time limits -----------------------------------------------------------------------------------
create or replace function private.prune_personal_data() returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  v_logs int; v_feedback int; v_accounts int;
begin
  update public.feedback set diagnostics = null, about_user = null
  where created_at < now() - interval '90 days' and (diagnostics is not null or about_user is not null);
  get diagnostics v_logs = row_count;

  delete from public.feedback where created_at < now() - interval '12 months';
  get diagnostics v_feedback = row_count;

  delete from auth.users u
  where u.email like '%@users.owlwee.co'          -- only people who signed in to maet with owlwee
    and u.created_at < now() - interval '12 months'
    and greatest(
          coalesce(u.last_sign_in_at, u.created_at),
          coalesce((select max(greatest(s.updated_at, s.refreshed_at at time zone 'UTC'))
                    from auth.sessions s where s.user_id = u.id), '-infinity'::timestamptz),
          coalesce((select p.updated_at from public.profiles p where p.id = u.id), '-infinity'::timestamptz)
        ) < now() - interval '12 months';
  get diagnostics v_accounts = row_count;

  return jsonb_build_object('feedback_logs_cleared', v_logs, 'feedback_deleted', v_feedback, 'accounts_deleted', v_accounts);
end $$;
revoke execute on function private.prune_personal_data() from public, anon, authenticated;

select cron.schedule('prune-personal-data', '20 4 * * *', $$ select private.prune_personal_data() $$);
