# Anemo research summary: what makes air dirty, and how it hurts health

The spreadsheet `anemo_air_health_relationships.xlsx` has **1,071 relationships** (cause → effect). Each one has a source link. It also has a `.csv` copy.

| Part | Rows | What it covers |
|---|---|---|
| A. What affects air quality | 292 | Burning, traffic, industry, weather, geography, time of day, season, indoor/outdoor, policy, climate. Also region × month patterns for Thailand |
| B. How air affects health | 464 | 7 pollutant types × short- and long-term outcomes × 14 groups of people |
| C. Dose and personal risk | 115 | Thai PM2.5 colour bands × groups, and time outside × activity × band |
| D. What lowers exposure | 200 | Masks, air purifiers, timing, routes, indoor habits |

**How to read a row:** *Cause* → *Effect*, *Direction* (up or down), *Strength* (Strong / Moderate / Limited), *Timeframe* (short or long term), *Affected group*, *Thailand relevance*, a *Simple explanation* and the *Source*. Use the filter buttons in Excel or Google Sheets.

**About the rows:** the rows were made by combining a list of known findings, so many rows share one source. For example, "PM2.5 → asthma attacks" appears once for each group at risk. The numbers come only from the sources. Where a value is an estimate (like breathing multipliers), the row says so.

---

## 10 key findings (simple version)

1. **All of Thailand breathes air dirtier than the WHO guideline.** The 2023 national average was 23.1 µg/m³. The WHO guideline is 5. On average, people in Thailand lose about **1.8 years** of life to PM2.5. In the North they lose about **2.7 years** (AQLI 2025).
2. **Burning is the main cause of smoke in the North.** Forest fires, crop burning and smoke from Myanmar and Laos all add to it. The peak months are Feb to Apr. Chiang Mai sits in a valley, so the smoke gets trapped there (NASA/GISTDA ASIA-AQ).
3. **In Bangkok, traffic, industry and still cool-season air cause the dirty air.** PM2.5 averages about 40 µg/m³ in Jan to Feb and about 12 µg/m³ in May to Oct (NASA/GISTDA).
4. **Weather matters as much as pollution sources.** Low wind, temperature inversions and no rain trap pollution near the ground. Rain and monsoon winds clean the air.
5. **Time of day matters.** PM2.5 and NO2 are worst at night, in the early morning and at rush hour. Ozone is worst in the mid-afternoon.
6. **Short-term harm:** on high-PM2.5 days there are more asthma attacks, more COPD flare-ups, more heart attacks and strokes, and slightly more deaths. US EPA says PM2.5 is a *causal* factor for heart effects and death.
7. **Long-term harm:** years of exposure lead to heart disease, stroke, lung cancer (WHO's IARC lists it as a Group 1 carcinogen), COPD, slower lung growth in children, low birth weight and shorter life. Long-term death risk goes up about **8% for every +10 µg/m³** (Chen & Hoek 2020).
8. **There is a Thai study.** In 8 northern provinces, hospital visits for chronic lung disease and stroke went up about **2% for every +10 µg/m³ of PM10** on the same day (Mueller et al. 2020).
9. **Some people are at higher risk:** children, teenagers, older adults, people with asthma or COPD, heart disease or diabetes, pregnant women, outdoor workers and people exercising outside.
10. **Protection works:** a well-fitted N95 mask, a HEPA purifier in the bedroom, moving PE indoors, and avoiding busy roads and bad hours all help. Surgical or cloth masks help much less. Masks do not block gases like ozone.

---

## How this could improve the Anemo risk score

Current formula: **Risk = Air level (1–5) × Sensitivity (1.0–2.0) × Time outside (1.0–1.5)**, scaled to 0–100. The maximum is 5 × 2 × 1.5 = 15, so multiply by 100/15.

**1. Air level: keep the Thai PCD bands. They fit the data well.**
1 = 0–15, 2 = 15.1–25, 3 = 25.1–37.5, 4 = 37.6–75, 5 = 75.1+ µg/m³ (in use since 1 June 2023).
*Idea:* on sunny afternoons, add an ozone warning, because ozone has a different daily pattern from PM2.5.

**2. Sensitivity: use different weights for different groups instead of one yes/no.** The research tells us *which* groups are at higher risk. It does **not** give exact multipliers, so the numbers below are our team's judgment and should be shown that way:

| Group | Suggested weight |
|---|---|
| Healthy teen or adult | 1.0 |
| Child under 12, pregnant woman | 1.3 |
| Allergies, smoker | 1.2 |
| Older adult 65+, diabetes | 1.4 |
| Asthma | 1.5 |
| COPD or heart disease | 1.7 |
| Two or more conditions | multiply them, **cap at 2.0** |

**3. Time outside: add how hard you breathe.** Dose = how dirty the air is × how hard you breathe × how long you stay out. Running breathes in several times more air than sitting. *Idea:* Time factor = duration (1.0 / 1.2 / 1.4) + activity (sitting +0, walking +0.05, cycling or sport +0.1), capped at 1.5.

**4. Add a protection reducer (new, optional).** For example, if the user wears an N95 or stays in a filtered room, show a lower score, say ×0.8. This is a design assumption, not a measured value, so label it as one.

**5. Add a "long-term" counter.** Long-term risk builds up over time, while a single day's score shows only short-term risk. Show "days in orange or red this month" so students can see their exposure adding up.

**6. Use season and region for warnings.** Part A has region × month patterns, for example "Northern Thailand, March = High". Anemo can use them to send a reminder before the burning season starts.

---

## Main sources
WHO Air Quality Guidelines 2021 · WHO fact sheets · US EPA Integrated Science Assessments (PM, ozone, NO2, SO2, CO) · AirNow and the EPA Wildfire Smoke Guide · IARC · GBD 2019 (The Lancet) · Chen & Hoek 2020 and Orellano 2020 (meta-analyses for WHO) · Thai PCD / Air4Thai and the 2023 AQI update · AQLI Thailand 2025 · NASA/GISTDA ASIA-AQ Thailand report · Mueller et al. 2020 (northern Thailand). All links are in the **Sources** sheet.

*Note: this is a student research aid, not medical advice.*
