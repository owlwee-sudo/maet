# maet database (Supabase)

Project `maet` · ref `etjrrshffpkjsxppbhpj` · region ap-northeast-1
URL: https://etjrrshffpkjsxppbhpj.supabase.co · publishable key: `sb_publishable_aUZZESVRasOTkjpwGG02kw_vdnf-E2Q`

| Table / view | What | Who can read / write |
|---|---|---|
| `stations`, `pm25_readings` | Air4Thai stations + hourly PM2.5 (kept 1 year) | everyone reads; only `collect-pm25` writes |
| `latest_pm25` (view) | newest reading per station | everyone |
| `profiles` | per-user settings (lang, warning level, notification, weight, height, daily step goal); made on sign-up | owner only |
| `saved_trips` | saved from → to trips | owner only |
| `walks` | each walk: status (active / paused / done), time, distance, steps, kcal, avg/max PM2.5, `dose` = avg × minutes | owner only |
| `walk_samples` | GPS + step-counter points recorded while walking | owner only; can add only to your own active walk |
| `my_steps_by_day` (view) | steps, km, kcal per Bangkok day + whether the step goal was met | owner only |
| `my_totals` (view) | all-time steps, km, kcal, walks | owner only |
| `pm25_health` | hourly check (at :50) that PM2.5 collection is working: `ok`, `note` says what is wrong | everyone reads |
| `pm25_missing_hours` (view) | hours in the last 7 days when fewer than half the stations were collected | everyone reads |
| `my_dose_by_month` (view) | long-term dust counter per month | owner only |
| `kg_sources`, `kg_nodes`, `kg_edges`, `kg_evidence`, `kg_season_calendar`, `kg_facts` | Anemo knowledge graph | everyone reads |
| `places` | ~384,000 named places for search (OpenStreetMap, Overture Maps, Wikidata; Bangkok area) + team nicknames in `aliases` | everyone reads; loaders write |
| `transit_lines`, `transit_stations` | 10 rail lines (BTS, MRT, ARL, SRT red lines) with colours and their stations; gives stations their "BTS / MRT" label | everyone reads |
| `place_owners` | who added each user-added place (`places.src = 'user'`, id `u:...`) | each user reads only their own; written only by `add_place` |
| `feedback` | messages from Settings → Send feedback: text, optional contact, language, a technical log (`diagnostics`, every message) and app settings (`about_user`, only if the person switched it on; can include health information) | nobody with the publishable key; the app adds rows with `send_feedback()`; read in the dashboard |
| `owlwee_sync` | one row: the last owlwee.co change dealt with, when the last full run was, and why the last run stopped (`error`) | nobody; only `owlwee-sync` |
| `places_load`, `places_copy`, `places_copy_src` | bookkeeping for the OpenStreetMap loader and the one-time copy from the old project | nobody (database only) |

## Walking: start, count steps, calories

Call these with `supabase.rpc(...)` as a signed-in user (anonymous sign-in is enough once it is turned on):

| Function | What it does |
|---|---|
| `start_walk(p_trip_id?, p_threshold?)` → walk id | starts a walk (only one open walk per user) |
| `add_walk_sample(p_walk_id, p_lat, p_lon, p_steps?, p_accuracy_m?, p_pm25?)` | records a point every ~5–10 s; `p_steps` = phone step counter since start (leave out if no sensor) |
| `pause_walk(id)` / `resume_walk(id)` | paused time is not counted; samples are refused while paused |
| `walk_summary(id)` | live numbers: elapsed time, distance, steps, kcal, PM2.5, steps today vs goal |
| `finish_walk(id)` → walk row | saves the totals |

How the numbers are worked out:
- **Distance**: sum of GPS segments; points less accurate than 40 m, moves under 3 m (jitter) and jumps faster than 4 m/s are skipped.
- **Steps**: the phone sensor's count if sent, otherwise distance ÷ step length (height × 0.415).
- **Calories** (estimate, ACSM walking equation): kcal = (3.5 × minutes + 0.1 × metres) × weight kg ÷ 200.
  A walk inserted directly with `status = 'done'` gets steps and kcal filled in by a trigger too.

Edge Functions (`functions/`):
- `collect-pm25` — saves the latest PM2.5 from every Air4Thai station. pg_cron runs it every hour at :25.
  Only pg_cron can run it: the job sends `x-collector-secret` (a random secret kept in Vault as
  `collect_pm25_secret`), and the function checks it with `check_collector_secret()` (service role only). Other callers get 401.
  Air4Thai's server sends the wrong intermediate certificate, so the function carries the right Let's Encrypt chain.
- `fires` — passes NASA FIRMS satellite fire spots (VIIRS, last 24 h, Thailand and neighbours) to the app, because NASA's files
  block browser requests from other sites. Public data, no secret. Deploy (JWT check off, so the browser can call it):
  `npx supabase functions deploy fires --no-verify-jwt --project-ref etjrrshffpkjsxppbhpj`.
  Until it is deployed the app uses the saved copy `fires.json` (refresh it with `python3 tools/fires_snapshot.py`).
- `auth-owlwee` — exchanges a one-time "Sign in with owlwee" code (`https://owlwee.co/account/token`) for a Supabase Auth session using `OWLWEE_CLIENT_SECRET` (kept in Supabase secrets). Deploy (JWT check off, so the browser can call it):
  `npx supabase functions deploy auth-owlwee --no-verify-jwt --project-ref etjrrshffpkjsxppbhpj`.
- `owlwee-sync` — asks owlwee.co who was suspended, blocked, given a role or deleted, and applies it (see below). pg_cron runs it every 15 min
  with the same secret as the collector; it uses the same `OWLWEE_CLIENT_SECRET` as `auth-owlwee`. Deploy:
  `npx supabase functions deploy owlwee-sync --no-verify-jwt --project-ref etjrrshffpkjsxppbhpj`.
- `load-kg` — reloads the knowledge graph from the `knowledge-map` branch (pinned commit). Run again after the graph changes (update `SHA`).

## Who may use maet (decided on owlwee.co)

owlwee.co's door list says who gets in and with which role (`user`, `tester`, `admin`); maet decides what a role can do. People are matched only by
their owlwee ID (`<sub>@users.owlwee.co`), never by their real email.

| On owlwee.co | In maet |
|---|---|
| account deleted | the Auth user is deleted, and with it `profiles`, `saved_trips`, `walks`, `walk_samples`, `place_owners` |
| suspended, blocked, or not on the list | banned and signed out; nothing is deleted |
| let in again, or a new role | ban lifted, role saved |

- The role is in `app_metadata.role` (in SQL: `auth.jwt() -> 'app_metadata' ->> 'role'`). No role yet = `user`. Never trust `user_metadata`: people can edit it.
- It takes up to 15 min, plus up to 1 h until an access token that was already handed out runs out.
- `owlwee_apply_change()` applies one change and moves the bookmark in one transaction, so a failed run goes on at the same change.
- owlwee.co keeps news for 30 days. To check that it runs: `select * from owlwee_sync;` (`checked_at` recent, `error` empty).
- Block people on owlwee.co, not in the Supabase dashboard: a ban made there is lifted at their next sign-in.
- Not linked to an account, so not deleted with it: `push_subs` (goes when alerts are turned off, or after 60 days), `feedback`, and the public places someone added.
- The app calls `why_signed_out(user id)` when its session has ended, to show the reason.

## Place search

The app calls these with the publishable key (`/rest/v1/rpc/...`):

| Function | What it does |
|---|---|
| `search_places(p_q, p_q2?, p_lat?, p_lon?, p_lim?, p_more?)` | name search: exact > starts with > contains > all words in any order > close spelling (trigram), plus how well known the place is and how close. `p_q2` / `p_more` = other spellings the app tries (expanded abbreviation, the other keyboard layout). Each row has `near`: mall, nearest BTS/MRT/ARL/SRT with distance, neighbourhood, district |
| `nearby_places(p_kinds, p_lat, p_lon, p_lim?, p_radius_m?, p_q?)` | "near me": places of these kinds around a point, nearest first |
| `places_near(p_id, p_lat, p_lon)` | the `near` info for one place |
| `add_place(p_name, p_kind, p_lat, p_lon, p_info?, p_name_en?)` → `{dup, place}` | **signed-in users only** (the JWT must be a real account, not anonymous). Checks name 2–100 characters, `p_kind` from a fixed list, a spot in Thailand, optional hours / phone / website (http or https) / street, at most 20 new places per user per 24 h. If a place with the same name is within ~50 m it returns that one (`dup: true`) instead of adding |
| `delete_my_place(p_id)` → boolean | deletes a place the caller added (and only that) |

Nobody can insert, update or delete in `places` directly (row-level security has no write policy); user places go in only through `add_place`. To remove an inappropriate place: `delete from places where id = 'u:...' and src = 'user';`.

How the data got here: OpenStreetMap through Overpass (`places_reload()` queues 8 groups; a pg_cron job loads them and retries busy servers),
a second pass `places_reload(array['named1','named2','named3','named4','named_alt'])` that takes every named place in the Bangkok area (not roads, routes, borders) in 4 tiles plus places with only a `name:th` / `name:en` (the first pass had missed about a third of inner Bangkok, for example อาคารวรรณสรณ์),
Wikidata (`places_wikidata_fetch()` / `places_wikidata_import()`), photos and logos (`places_images_fetch()` / `places_images_apply()`),
and Overture Maps places (uploaded once with a temporary Vault secret through `places_upsert`, which is now closed to everyone).
After loading, `places_set_lines()` gives stations their lines. On 9 Dec 2026 everything was copied from the first project
(`dmkndixpblxzkaaytzyy`) with `places_copy_start(url, publishable key)`, which pages through that project's public `places` table.

Speed: the search functions run as `security definer` (under row-level security Postgres will not use the trigram index for `LIKE`),
and `places_prewarm()` keeps the table and its two trigram indexes in memory. After a big load or copy, also run
`cluster public.places using places_lat; analyze public.places; select places_prewarm();` so places that are close on the map sit
together on disk (done on 9 Dec after the copy: searches take about 0.2–0.3 s, the first one after a restart up to ~4 s).

## Web Push alerts (alerts while maet is closed)

- Table `push_subs` (RLS on, no policies; only the service role reads it): one row per phone. It holds the push address, location rounded to 2 decimals (~1 km), days, morning and evening times, leave/back times, warning level, evening level and which alerts are on. **No health info**: the phone keeps that.
- RPCs `push_save(p jsonb)` / `push_delete(endpoint)` (anon): the app saves or removes its own row. The endpoint is a long secret URL from the browser and acts as the key.
- Function `push-send` (verify_jwt off):
  - `GET ?key` returns the public VAPID key.
  - `POST {test: endpoint}` sends one test alert (at most once a minute).
  - `POST` with `x-collector-secret` (pg_cron, every 2 min) checks every row and sends what is due: morning, evening (dusty days), dust spike, fire smoke (F22, hourly 06:00–21:00) and a fire within 10 km (F29, any hour). `fires` caches NASA's files for 5 min. It uses `latest_pm25` and the `fires` function.
- VAPID keys are made by `push-send` on its first run and kept in `private.push_vapid` (`push_vapid_get/set`, service role only).
- The push carries only `{k: kind, pm, f: fire}`. `sw.js` writes the personal sentence from `push-texts.json`, which the page builds from the profile and keeps in Cache Storage.
- iPhone: Web Push works only after "Add to Home Screen" (`manifest.webmanifest`).

## Scheduled jobs (pg_cron)

| Job | When | What |
|---|---|---|
| `collect-pm25-hourly` | every hour at :25 | runs `collect-pm25` |
| `check-pm25-health` | every hour at :50 | writes a row to `pm25_health` |
| `finish-stale-walks` | every 15 min | closes walks with no GPS point or pause for 2 h, at their last activity (idle time not counted) |
| `prune-pm25` | 03:00 UTC daily | deletes readings older than 1 year |
| `places-prewarm` | every 10 min | keeps the places table and search indexes in memory so the first search is fast |
| `prune-walk-samples` | 03:30 UTC daily | deletes raw GPS samples of walks finished over 7 days ago (the route stays in `walks.route`); `pm25_health` rows over 90 days |
| `push-send-2min` | every 2 min | runs `push-send`: sends the Web Push alerts that are due (a fire near you within ~7 min of NASA publishing it) |
| `owlwee-sync-15min` | every 15 min (:08, :23, :38, :53) | runs `owlwee-sync` |
| `prune-push-subs` | 03:40 UTC daily | deletes push subscriptions not updated for 60 days |

Migrations are in `migrations/`, in the order they were applied; file names match the versions recorded in the database.
