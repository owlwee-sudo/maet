-- Feedback now carries a technical log (every message) and, only when the person switches it on, their app settings.
-- Still add-only for the app: nobody can read the table with the publishable key.

alter table public.feedback
  add column diagnostics jsonb check (octet_length(diagnostics::text) <= 40000),
  add column about_user  jsonb check (octet_length(about_user::text) <= 4000);

-- One function with defaults, so apps that still send only the first three values keep working.
drop function public.send_feedback(text, text, text);
create function public.send_feedback(p_message text, p_contact text default null, p_lang text default null,
                                     p_diagnostics jsonb default null, p_about jsonb default null) returns void
language plpgsql security definer set search_path = '' as $$
begin
  -- flood guard: at most 100 messages an hour from everyone together
  if (select count(*) from public.feedback where created_at > now() - interval '1 hour') >= 100 then
    raise exception 'too many messages, try again later';
  end if;
  insert into public.feedback (message, contact, lang, diagnostics, about_user)
  values (btrim(p_message), nullif(btrim(p_contact), ''), case when p_lang in ('th', 'en') then p_lang end,
          p_diagnostics, p_about);
end $$;
revoke execute on function public.send_feedback(text, text, text, jsonb, jsonb) from public;
grant execute on function public.send_feedback(text, text, text, jsonb, jsonb) to anon, authenticated;

notify pgrst, 'reload schema';
