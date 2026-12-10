-- Feedback from the app, no sign-in needed. The app can only add a message through send_feedback().
-- Nobody can read the table with the publishable key; read it in the Supabase dashboard.

create table public.feedback (
  id         bigint generated always as identity primary key,
  message    text not null check (length(message) between 3 and 2000),
  contact    text check (length(contact) <= 200),
  lang       text check (lang in ('th', 'en')),
  created_at timestamptz not null default now()
);
alter table public.feedback enable row level security;   -- no policies: only the dashboard / service role reads it
revoke all on public.feedback from anon, authenticated;

create function public.send_feedback(p_message text, p_contact text default null, p_lang text default null) returns void
language plpgsql security definer set search_path = '' as $$
begin
  -- flood guard: at most 100 messages an hour from everyone together
  if (select count(*) from public.feedback where created_at > now() - interval '1 hour') >= 100 then
    raise exception 'too many messages, try again later';
  end if;
  insert into public.feedback (message, contact, lang)
  values (btrim(p_message), nullif(btrim(p_contact), ''), case when p_lang in ('th', 'en') then p_lang end);
end $$;
revoke execute on function public.send_feedback(text, text, text) from public;
grant execute on function public.send_feedback(text, text, text) to anon, authenticated;
