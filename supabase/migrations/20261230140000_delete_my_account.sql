-- Lets a signed-in person delete their own maet account from Settings. Their profile, saved trips, walks, sessions and
-- the link to places they added go with it (ON DELETE CASCADE). The places stay on the map, linked to nobody.
-- Their owlwee account is not touched.
create function public.delete_my_account() returns void
language plpgsql security definer set search_path = '' as $$
begin
  if auth.uid() is null then
    raise exception 'not signed in' using errcode = '28000';
  end if;
  delete from auth.users where id = auth.uid();
end $$;
revoke execute on function public.delete_my_account() from public, anon;
grant execute on function public.delete_my_account() to authenticated;
