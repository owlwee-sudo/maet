# Anemo risk score: how the knowledge feeds it

Hand-written. Numbers marked **team judgment** are our design choices, not values from a source. Say so in the pitch and in the app.

## Formula (current)

```
Risk = Air level (1-5) x Sensitivity (1.0-2.0) x Time outside (1.0-1.5)
Score 0-100 = Risk x 100 / 15          (max = 5 x 2 x 1.5 = 15)
```

| Part | Graph nodes that feed it | Where to look | Evidence |
|---|---|---|---|
| Air level 1-5 | `aqi_band:*` (Thai PCD bands) | [concepts/dose-and-bands.md](concepts/dose-and-bands.md) | `TH_AQI` (official), live data `AIR4THAI` |
| Sensitivity 1.0-2.0 | `group:*` | [concepts/groups.md](concepts/groups.md) | Which groups are more at risk: `AIRNOW`, `AIRNOW_GROUPS`, `EPA_*`. The weights: **team judgment** |
| Time outside 1.0-1.5 | `activity:*`, `concept:inhaled-dose-of-pm25` | [concepts/dose-and-bands.md](concepts/dose-and-bands.md) | Idea of dose: `AIRNOW`, `AIRNOW_SMOKE`. Breathing multipliers: **estimate** |
| Advice / reducer | `protection:*` | [concepts/protection.md](concepts/protection.md) | `AIRNOW_SMOKE`, `EPA_CLEANER`, `EPA_IAQ`. The x0.8 reducer: **team judgment** |
| Season warning | `region:*` | [concepts/regions-seasons.md](concepts/regions-seasons.md) | `NASA_TH`, `AQLI` |
| Forecast / explain bad days | `driver:*` | [concepts/drivers.md](concepts/drivers.md) | `NASA_TH`, `WHO_FS`, `EPA_*` |
| Long-term counter (days orange/red this month) | `aqi_band:*` | [facts.md](facts.md) F08 | `CHEN_HOEK`: long-term harm builds up |

## 1. Air level (keep the Thai PCD bands)

1 = 0-15, 2 = 15.1-25, 3 = 25.1-37.5, 4 = 37.6-75, 5 = 75.1+ µg/m³ (24-h average, since 1 June 2023, `TH_AQI`).
The maet web app applies these to **hourly** values as a guide. Say this in the demo.
Idea: add an ozone warning on sunny afternoons, because ozone peaks mid-afternoon while PM2.5 peaks at night and early morning (facts F13).

## 2. Sensitivity weights (team judgment)

| Group (graph id) | Weight |
|---|---|
| Healthy teen or adult (`group:general-population-healthy-teens-adults`, `group:teenagers-grades-7-12`) | 1.0 |
| Allergies (`group:people-with-allergies-allergic-rhinitis`), smoker (`group:smokers`) | 1.2 |
| Child under 12 (`group:children-under-12`), pregnant (`group:pregnant-women-unborn-babies`) | 1.3 |
| 65+ (`group:older-adults-65plus`), diabetes (`group:people-with-diabetes`) | 1.4 |
| Asthma (`group:people-with-asthma`) | 1.5 |
| COPD (`group:people-with-copd-chronic-lung-disease`), heart disease (`group:people-with-heart-disease`) | 1.7 |
| Two or more conditions | multiply, cap at 2.0 |

The research supports **which** groups are more at risk. It does not give these multipliers.

## 3. Time outside + how hard you breathe

Dose = how dirty the air is x how hard you breathe x how long you stay out.
Suggested (team judgment): duration 1.0 / 1.2 / 1.4 for < 1 h / 1-3 h / > 3 h, plus activity (sitting +0, walking +0.05, cycling or sport +0.1), cap 1.5.

## 4. Protection reducer (optional, team judgment)

For example x0.8 with a well-fitted N95 or a filtered room. Masks do not block gases such as ozone (`AIRNOW_SMOKE`).

## 4b. Fire-upwind smoke warning (maet app, team judgment)

Evidence: wind blowing from burning areas raises PM2.5 and CO (`driver:wind-direction-from-burning-areas`, Strong, `NASA_TH`). The formula and cutoffs are ours (fact F22):

```
Smoke score = sum over fires of  FRP (MW) x cos^4(angle to wind) x e^(-km / 50)   /  wind speed (m/s, at least 1)
```

- Fire spots: NASA FIRMS VIIRS, last 24 h (low-confidence spots dropped).
- Only fires the wind can reach in 24 h count (wind km/h x 24, max 300 km). Calm air: fires within 30 km, half weight.
- 5+ = "smoke possible", 25+ = "smoke likely". It is a warning only; it does not change the PM2.5 value.
- Next step: calibrate against `pm25_readings` history (does PM2.5 rise 6-24 h after the score jumps?).

## 4c. How good is the 3-hour dust prediction? (backtest, 9 Dec 2026)

Script: `python3 tools/backtest_trend.py`. It replays the app's `trend()` hour by hour at the 9 PCD stations in Bangkok (Air4Thai, `AIR4THAI`) for 9 Nov - 9 Dec 2026 and compares it with what really happened 3 hours later (fact F23).

| Prediction (test days 30 Nov - 9 Dec, not used for learning) | Average error | Right direction* |
|---|---|---|
| maet now: CAMS change + stagnant-air index (team judgment weights) | 6.0 µg/m³ | 63% |
| "No change" | 5.2 µg/m³ | - |
| "Usual daily pattern" (typical 3-hour change at that hour) | 4.7 µg/m³ | 69% |
| Learned model (linear regression on the first 3 weeks) | 4.5 µg/m³ | 68% |

*Hours where PM2.5 really changed by 10% or more.

- The current hand-made formula is **worse than guessing "no change"**. The CAMS part is the weakest (its grid is 10-40 km).
- Most of what can be predicted 3 hours ahead is the **daily cycle** (night and morning build-up, afternoon clearing; facts F13). The learned model puts most of its weight there.
- "Leave later" tips promised 18% less dust on average; the real median was 5% (waiting helped 59% of the time).
- Caveat: weather and CAMS inputs are Open-Meteo's past values, not the forecasts the app saw at the time, so the formula's numbers are a best case.
- **Since 9 Dec 2026 the app uses the learned model** (`TREND_ML` in `index.html`, exported to `tools/trend_model.json`), one set of weights per 1-6 hours ahead, blended in between. It beats "no change" and the daily pattern at every range on the test days:

| Hours ahead | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|
| Old formula | 2.8 | 4.6 | 6.0 | 7.0 | 7.7 | 8.2 |
| No change | 2.6 | 4.1 | 5.2 | 6.0 | 6.6 | 7.2 |
| Daily pattern | 2.3 | 3.7 | 4.7 | 5.4 | 6.0 | 6.5 |
| Learned model | 2.2 | 3.6 | 4.5 | 5.2 | 5.7 | 6.1 |

  (average error, µg/m³). Its "leave later" tips helped 61% of the time; predicted saving 16%, real median 7%. The model is trained on one month in the cool season, so it is **team judgment to keep using it** outside that season without retraining.

### Error rate and false alarms (9 Dec 2026)

A number model cannot "hallucinate" facts like a chatbot; the closest thing is a **confident wrong warning** (false alarm). Checked on 9 test days the model never saw (30 Nov - 9 Dec 2026, about 1,900 station-hours per range, fact F23):

| Hours ahead | Average error | Within 5 µg/m³ | Off by 10+ | Right colour band |
|---|---|---|---|---|
| 1 | 2.3 µg/m³ | 91% | 0% | 83% |
| 3 | 4.6 µg/m³ | 64% | 10% | 64% |
| 6 | 6.3 µg/m³ | 50% | 21% | 53% |

- **Warnings, 3 h ahead, level 37.5:** when the model says "above 37.5", it is wrong 20% of the time (false alarm), but it misses 64% of hours that really go above. It almost never predicts a *new* rise from below 37.5 (17 times, 41% false) and misses 93% of real new rises. At level 25: 16% false alarms, 22% missed.
- **"Dust up / down" lines:** wrong way 30% (up) and 40% (down) of the time.
- **No runaway numbers:** 0% of predictions hit the x0.5 / x2 safety limits.
- **Meaning:** the forecast is a cautious trend, best within 1-3 hours. It cannot see sudden spikes (a nearby fire, a traffic jam), so live readings stay the main warning.

### Catching spikes: upwind stations (9 Dec 2026)

Spikes from crop or forest burning have to travel, so stations upwind see them first (wind direction from burning areas raises PM2.5: Strong, `NASA_TH`). `tools/spike_test.py` added inputs one group at a time and scored them on the same 9 unseen days (3 h ahead):

| Version | Average error | New rises above 37.5 caught | False alarms | Big rises (20%+) seen |
|---|---|---|---|---|
| Model before | 4.64 µg/m³ | 7% | 41% | 57% |
| + upwind stations (25-150 km, within 60° of the wind) | 4.24 | 20% | 39% | 70% |
| + weekday (Saturday/Sunday) | 4.63 | 5% | 53% | 55% |
| + rain forecast | 4.63 | 7% | 40% | 56% |

Only upwind stations helped, so only they went into the app (12 inputs now). Rain probably had no effect because the test days were dry. Weights are positive and sensible: dust rising upwind (+0.14) and dirtier air upwind (+0.31) mean more dust here 3 h later. One-off events (factory or refinery fires) are still not predictable.

**NASA fire input tested (9 Dec 2026):** `tools/fire_test.py` added "smoke from fires upwind in the last 24 hours" (the app's fire-warning score, from 22,961 FIRMS VIIRS spots over 30 days; some smoke upwind in 50% of hours) to the model with upwind stations. On the same 9 unseen days it changed nothing (3 h error 4.26 both; weight +0.003). Likely reasons: upwind stations already see the smoke before Bangkok does, November-December is not the main burning season, and satellites pass only about twice a day. Not added; the fire warning stays as a separate warning. Re-test in January-April (the script and key file are ready; the key lives in `tools/.firms_key`, ignored by git).

### Tuning did not help (9 Dec 2026)

`tools/improve_model.py` tried 10 ideas the honest way: choose on 6 practice days (24-30 Nov), then check the chosen version once on the 9 final-exam days (30 Nov - 9 Dec). Ideas: training window (15 / 21 / 69 days), ridge 0.1 / 10 / 50, each station's own daily pattern, more upwind detail (near/far, 1/3/6 h), separate night and day weights, blending with the daily pattern.

- On practice days, ridge 50 + night/day + more upwind detail looked about 4% better.
- On the final exam it was **worse**: 3 h error 4.45 vs 4.25 for the current model, and it caught 9% of new rises above 37.5 vs 21%.
- Why: the practice week had no sudden rises, so the "safer" settings won there and then missed the spikes in the dustier test week.
- Decision: keep the current model. With about one month of data and few spike events, more tuning fits noise. Next real gains need more days (especially the burning season, now being collected) and fire data. Re-run this script monthly; make sure the practice days include some spikes.

### More training data is not always better (9 Dec 2026)

Air4Thai's history service only keeps about 2-3 months (1 Oct 2026 onward), so 6 years of station data could not be downloaded. Tested on the same 9 days (30 Nov - 9 Dec), 3 hours ahead:

| Trained on | Average error |
|---|---|
| 1 month, 9 PCD stations (used in the app) | 4.5 µg/m³ |
| 70 days, 9 PCD stations (adds rainy-season October) | 4.7 µg/m³ |
| 70 days, 75 stations (adds city sensors, some report 0) | 5.8 µg/m³ |

Recent, same-season, reference-grade data worked best. For a season-aware model, keep collecting hourly readings (the Supabase collector keeps a year) and retrain monthly.

**OpenAQ is not a substitute (checked 9 Dec 2026).** The free OpenAQ archive on AWS (`s3://openaq-data-archive`, no key needed) has Bangkok Air4Thai stations from 2021 to 2026, for example 02t = location 225612, 53t = 225653, 54t = 225673, 59t = 225650 (05t, 12t, 50t, 52t and 61t were not found in IDs 225300-225999). But its PM2.5 values are Air4Thai's **rolling 24-hour average** (they match it within 0.1 µg/m³, while the hourly value differs by about 2.5), and only about 40% of hours are present. That cannot train a 1-6 hour model. It could still support a slower product, such as a seasonal or next-day outlook from daily averages.

## 4d. "About you" in the maet app (team judgment)

The app's Settings has an "About you" section (stored only in the browser): age group, health conditions and mask.

- **Sensitivity** = the weights in section 2 (F16), multiplied, capped at 2.0.
- **Warning level** switches to 25 µg/m³ when sensitivity is above 1.0, unless the user typed their own number (F20, F24).
- **Your risk** on each route card = air level (1-5, from the route's expected PM2.5) x sensitivity x time outside (F17, walking +0.05) x 0.8 with an N95 (F19), scaled to 0-100 (F15). Labels: under 25 low, 25-49 medium, 50+ high (F24).
- **Advice for you** on the warning and place cards when the air is yellow or worse: inhaler and action plan for asthma (`AIRNOW`), N95 for pregnancy and allergies (`AIRNOW_SMOKE`), PE indoors for children on orange-red days (`AIRNOW`), and the N95 vs cloth mask note (`AIRNOW_SMOKE`, F14).

## 5. Long-term counter and 6. season warning

Show "days in orange or red this month". Warn before the burning season using the region x month table (North: Feb-Apr high).

**Built for Bangkok (9 Dec 2026):** the home screen shows a season card near Bangkok: the typical daily PM2.5 for this week of the year, the share of orange-or-worse days, whether the next 4 weeks are usually worse or better, and a 52-week chart. Data: 24-hour averages at 4 PCD stations, 2021-2026, from the OpenAQ archive (fact F25), made with `tools/season_outlook.py`. It agrees with F06 (`NASA_TH`: about 40 in Jan-Feb, about 12 in May-Oct). It describes past years; it is not a forecast.

*Student research aid, not medical advice.*
