# maet

Walk to school, dodge the PM2.5. A demo web page for Bangkok students: pick where you are going, and maet shows walking routes coloured by live PM2.5, recommends the one with the least dust, and warns you when dust on the way is above your own warning level.

Made for the Elemental hackathon (team air-08).

## What it does

- **Live PM2.5**: the latest hourly reading from every Air4Thai station (Pollution Control Department) near your trip. Between stations the app estimates the value from stations within 10 km, weighted by distance; with wind, stations upwind count more (up to ×1.5).
- **Walking routes**: up to 3 walking routes from OpenStreetMap. Each route is coloured by expected PM2.5 along the way (Thai PCD colour scale).
- **One combined score per route** ("expected PM2.5"), with a details button:
  - station value (wind-weighted) ×
  - (1 + main-road extra × traffic). Main-road extra is an estimate: motorway/trunk +25%, primary +20%, secondary +10% within 20 m of the road, fading to 0 at 60 m. Road types come from OpenStreetMap, saved in `roads-bkk.json` (central Bangkok). Traffic is live from TomTom when you paste a key in settings, otherwise a time-of-day pattern (rush hours heavier). ×
  - dust change while walking: a small learned model (linear regression, one per 1–6 hours ahead) trained on 30 days of hourly Air4Thai PM2.5 at 9 Bangkok PCD stations. It uses the time of day, the last 1 and 3 hours of readings, Air4Thai stations 25–150 km upwind (smoke from burning shows up there first), the CAMS PM2.5 forecast and a stagnant-air index (wind speed, mixing height, pressure) from Open-Meteo. Retrain and check it with `python3 tools/spike_test.py --export tools/trend_model.json` (the spike test also scores weekday and rain, which did not help). `python3 tools/improve_model.py` tries tuning ideas with a practice/final-exam split; on 9 Dec none beat the current model on the final exam, so it was kept. `python3 tools/fire_test.py --cache <folder>` tests NASA fire spots as an extra input (needs a free FIRMS MAP_KEY in `tools/.firms_key`, which git ignores); on 9 Dec it made no difference, so it is not used yet.
- **Air on the way card**: wind, the dust trend for the next 3 hours, a build-up warning, the best time to leave in the next 6 hours, and details (pressure, humidity, mixing height, modelled NO₂ and CO).
- **Least-dust route**: dust you breathe = expected PM2.5 on the route × walking time. maet recommends the least-dust route only when it saves at least 3%; otherwise it recommends the fastest.
- **Risk warning on screen**: shows when the highest point on the route is above your warning level (everyone 37.5, sensitive 25, or your own number), with advice per level.
- **Notification before leaving home**: set a time and a saved trip; maet checks live data at that time and sends a notification. There's also a "test now" button for the stage.
- **Fire smoke warning**: NASA FIRMS satellite fire spots upwind of your route (last 24 h), shown on the map and as a warning. It does not change the PM2.5 numbers.
- **Map-app flow (like Apple Maps)**: search → place card (with the dust there) → Directions (From / To with a swap button) → route cards with **GO**. On phones the panel is a bottom sheet you drag between small, half and full. Recent places are remembered in this browser.
- **My pins**: hold the map (phone) or click it 3 times (computer) to make your own pin, with a name, icon and colour. Pins show on the map and on the home sheet; one tap there gives walking routes. They stay on the device.
- **Terms and Privacy first**: both must be accepted before using the app; signing in with owlwee stays optional. The texts are also at `/#terms` and `/#privacy`.
- **Send feedback** attaches a short technical log (no location or search words); personal settings are sent only if switched on.
- **One-handed on phones**: the map buttons sit just above the sheet, **GO** stays at the bottom of Directions, the voice button sits next to End while walking, and Settings has Done / Back at the bottom. Pull the search sheet down to close it; swipe right in Settings to go back.
- **Turn-by-turn walking**: after GO, a banner shows the next turn and the distance to it, the map follows you (drag to look around, tap the location button to follow again), voice prompts in Thai or English (mute button), dust here and a warning when the dust ahead gets worse, a new route if you go off course, and an arrival summary. The screen stays on while walking (where the browser allows it).
- **Map layers (like Apple Maps)**: the layers button turns the PM2.5 station numbers, train lines (BTS, MRT, ARL, SRT red lines) and the wind flow on or off. The wind flow is moving trails coloured by speed (light blue calm, blue, indigo, purple strong) that keep flowing while you drag or zoom; their small sway is only for looks. Hiding the numbers does not change routes or warnings. Train lines follow each line's track in OpenStreetMap (its route, from the Overpass API); rebuild them with `python3 tools/rail_snapshot.py`. Wind is from Open-Meteo.
- **Lighter graphics for older phones**: phones always get a cheaper wind layer (30 frames a second, lower resolution) and a base map at most 2× sharp. On a touch screen with few cores or little memory, or one that draws too slowly in the first seconds, maet also turns on lighter graphics: no glass blur (solid panels), fewer and slower wind trails that stop after 20 s without a touch, and a 1.5× base map. Settings → Lighter graphics turns it on or off by hand. The wind also stops drawing while the sheet covers the map or a dialog is open.
- **Send feedback**: in Settings, no sign-in needed. Messages go to the `feedback` table (apply `supabase/migrations/20261210060000_feedback.sql` first); read them in the Supabase dashboard.
- **Map gestures**: tap a grey route line to pick it; long-press the map (right-click on a computer) to drop a pin and get directions there.
- **Bangkok dust season card**: near Bangkok, the home screen shows what this week is usually like (typical PM2.5, share of orange-or-worse days, whether the next 4 weeks usually get worse) with a 52-week chart, from 2021–2026 daily averages at 4 PCD stations (OpenAQ archive). Past years, not a forecast. Rebuild with `python3 tools/season_outlook.py --cache <folder> --export tools/season_bkk.json`.
- **About you (personal settings)**: age group, health conditions (asthma, allergies, lung or heart disease, diabetes, pregnancy, smoking) and mask. maet sets your warning level (25 µg/m³ if you are more sensitive), shows **your risk score (0–100)** on each route, and adds advice for you (for example, carry your inhaler). Stored in this browser. If you sign in with owlwee, your health info and saved trip go to your account only if you turn on "Save health info and trip in my owlwee account" (off by default; turning it off deletes them from the account). The weights are our team's design choice, not medical advice.
- **Place search (our own database)**: about 384,000 named places in and around Bangkok (OpenStreetMap + Overture Maps + Wikidata) in Supabase, searched as you type. Train stations show their line ("BTS อโศก", "MRT เตาปูน", line colours), branches show where they are (which mall, nearest BTS/MRT, neighbourhood), and famous places, chains and many shops have a photo or logo. It finds words in another order, close spellings, Thai abbreviations (รพ., รร., ม.), "ตึก" = "อาคาร" (so "ตึกวรรณสรณ์" finds อาคารวรรณสรณ์), and Thai typed on an English keyboard (or the other way round): "lpk," finds สยาม. "Near me" buttons (coffee, 7-Eleven, food, train, bus stop, school, park, hospital, mall) and phrases like "กาแฟแถวอารีย์" list places around you or around an area, with pins on the map. Press Enter for a deeper search that also asks Nominatim.
- **Add a place (sign-in needed)**: if a place is missing, signed-in users can add it from the search list ("Not here? Add a place yourself") or from a dropped pin: name, type, a draggable pin, and optional hours / phone / website / street. It is searchable at once for everyone; only the person who added a place can delete it. Rules are enforced in the database: a real account (not anonymous), at most 20 places a day, no duplicates within 50 m, a spot inside Thailand. The team can remove places that do not belong (delete rows with `src = 'user'` in `places`).
- Thai / English toggle. Start = your GPS location, or search for a start point.

## Run it

It needs a small local web server (GPS, notifications and map tiles do not work from a `file://` page):

```bash
python3 -m http.server 5180
```

Then open http://localhost:5180

**Demo without GPS:** open http://localhost:5180/?demo, plan a route with a start point you search for, and press GO. maet then walks along the route at 6× walking speed, so you can record the turn-by-turn screens for a video.

To use it on a phone, it has to be on an `https://` address (for example GitHub Pages, Vercel or Netlify).

## Limits (say these honestly in the demo)

- Stations are 1–5 km apart, so routes in the same area often differ by only a few percent. On high-dust days the gap between areas is bigger.
- Values between stations are estimates, not street-level measurements.
- The main-road extra and traffic pattern are simple estimates chosen for this demo, not a validated model. The dust-change model was checked on 9 days it never saw: 3 hours ahead it is off by 4.2 µg/m³ on average (guessing "no change": 5.3; our old hand-made formula: 6.4), within ±5 µg/m³ 66% of the time, right direction 73%, right colour band 67%; 1 hour ahead 2.1 µg/m³. Upwind stations tripled the sudden rises it catches (7% → 20%), but it still misses most of them and 26% of its "above 37.5" warnings are false, so live readings stay the main warning. The app shows this next to the forecast. It was trained on one month (Nov–Dec), so retrain it as the season changes. Air4Thai's history service only keeps about 2–3 months; training on 70 days (with rainy-season October) or on all ~75 Bangkok sensors made it less accurate, so longer training needs readings saved over time (the Supabase collector keeps a year).
- Road data covers central Bangkok only (13.60–13.95 N, 100.40–100.75 E). Outside it there is no main-road extra.
- The TomTom key is stored only in the browser (localStorage). Anyone using the page needs their own key; without one, traffic is estimated.
- The Thai PCD colour scale is defined for 24-hour averages; maet applies it to hourly values as a guide.
- Notifications only fire while the page is open (computer, or Chrome on Android). iPhone is not supported in this demo.
- Turn-by-turn needs the page open in front: browsers stop GPS updates when the screen locks or you switch apps. Turn instructions come from the OSRM foot router; small paths often have no street name. Voice uses the phone's built-in speech, which may have no Thai voice on some devices.

## Data and services

- PM2.5: [Air4Thai](https://air4thai.pcd.go.th), Pollution Control Department
- Walking routes: OSRM foot profile by FOSSGIS (routing.openstreetmap.de)
- Place search: maet places database (© OpenStreetMap contributors, ODbL; Overture Maps places, CDLA-Permissive-2.0; Wikidata, CC0; photos from Wikimedia Commons and the places' own Facebook pages), Photon (komoot), Nominatim
- Map and road types: © OpenStreetMap contributors (ODbL), Leaflet
- Wind, pressure, humidity, mixing height: Open-Meteo
- PM2.5 / NO₂ / CO forecast: CAMS via Open-Meteo
- Live traffic (optional): TomTom Traffic Flow
