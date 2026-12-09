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
- `load-kg` — reloads the knowledge graph from the `knowledge-map` branch (pinned commit). Run again after the graph changes (update `SHA`).

## Scheduled jobs (pg_cron)

| Job | When | What |
|---|---|---|
| `collect-pm25-hourly` | every hour at :25 | runs `collect-pm25` |
| `check-pm25-health` | every hour at :50 | writes a row to `pm25_health` |
| `finish-stale-walks` | every 15 min | closes walks with no GPS point or pause for 2 h, at their last activity (idle time not counted) |
| `prune-pm25` | 03:00 UTC daily | deletes readings older than 1 year |
| `prune-walk-samples` | 03:30 UTC daily | deletes raw GPS samples of walks finished over 7 days ago (the route stays in `walks.route`); `pm25_health` rows over 90 days |

Migrations are in `migrations/`, in the order they were applied; file names match the versions recorded in the database.
