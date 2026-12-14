-- owlwee.co decides who may use maet and with which role. The Edge Function owlwee-sync asks it what has changed and
-- hands each change to owlwee_apply_change(), which does the work and moves the bookmark in one transaction: both happen
-- or neither does. That matters because asking owlwee.co for what comes after change 12 makes it forget 1 to 12.

create table public.owlwee_sync (
  id         int primary key default 1 check (id = 1),
  last_id    bigint not null default 0,   -- owlwee.co's number for the last change dealt with
  checked_at timestamptz,                 -- last run that dealt with everything
  error      text                         -- why the last run stopped (null = it did not)
);
insert into public.owlwee_sync (id) values (1);
alter table public.owlwee_sync enable row level security;   -- no policies: only the service role uses it
revoke all on public.owlwee_sync from anon, authenticated;
grant select, update on public.owlwee_sync to service_role;

-- People are matched only by their permanent owlwee ID, never by their real email (see auth-owlwee).
create function public.owlwee_apply_change(p_id bigint, p_sub uuid, p_change text, p_active boolean, p_role text) returns text
language plpgsql security definer set search_path = '' as $$
declare
  v_last bigint;
  v_user uuid;
  v_done text;
begin
  select last_id into strict v_last from public.owlwee_sync where id = 1 for update;   -- two runs at once take turns
  if p_id <= v_last then return 'already done'; end if;
  select id into v_user from auth.users where email = p_sub::text || '@users.owlwee.co' and not is_sso_user;

  if p_change not in ('access', 'deleted') then
    v_done := 'skipped';      -- news of a kind maet does not know must not hold up the suspensions behind it
  elsif v_user is null then
    v_done := 'no account';   -- already deleted, or never finished signing in here
  elsif p_change = 'deleted' then
    delete from auth.users where id = v_user;   -- takes their profile, trips, walks and sessions with it
    v_done := 'deleted';
  elsif not p_active then
    -- suspended, blocked or not on the list: nothing is deleted, so it can all come back
    update auth.users set banned_until = now() + interval '100 years', updated_at = now() where id = v_user;
    delete from auth.sessions where user_id = v_user;   -- takes the refresh tokens with it
    v_done := 'banned';
  elsif p_active and p_role in ('user', 'tester', 'admin') then
    update auth.users set banned_until = null, updated_at = now(),
      raw_app_meta_data = coalesce(raw_app_meta_data, '{}'::jsonb) || jsonb_build_object('role', p_role)
    where id = v_user;
    v_done := 'allowed';
  else
    raise exception 'change % makes no sense: %, active %, role %', p_id, p_change, p_active, p_role;
  end if;

  update public.owlwee_sync set last_id = p_id where id = 1;
  return v_done;
end $$;
revoke execute on function public.owlwee_apply_change(bigint, uuid, text, boolean, text) from public, anon, authenticated;
grant execute on function public.owlwee_apply_change(bigint, uuid, text, boolean, text) to service_role;

-- The app asks this when its session has ended, to tell the person why. The user id is a long random number that only
-- their own browser holds, and the answer says nothing else about them.
create function public.why_signed_out(p_user uuid) returns text
language sql stable security definer set search_path = '' as $$
  select case
    when not exists (select 1 from auth.users where id = p_user) then 'deleted'
    when exists (select 1 from auth.users where id = p_user and banned_until > now()) then 'blocked'
  end
$$;
revoke execute on function public.why_signed_out(uuid) from public;
grant execute on function public.why_signed_out(uuid) to anon, authenticated;

notify pgrst, 'reload schema';
