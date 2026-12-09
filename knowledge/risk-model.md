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

## 5. Long-term counter and 6. season warning

Show "days in orange or red this month". Warn before the burning season using the region x month table (North: Feb-Apr high).

*Student research aid, not medical advice.*
