-- Allow 'auto' warning level and store personal preferences (About you, voice, alert trip)
-- so owlwee account sign-in can sync settings across devices.
alter table public.profiles drop constraint if exists profiles_thr_mode_check;
alter table public.profiles add constraint profiles_thr_mode_check
  check (thr_mode in ('auto', 'general', 'sensitive', 'custom'));
alter table public.profiles add column if not exists prefs jsonb not null default '{}'::jsonb;
