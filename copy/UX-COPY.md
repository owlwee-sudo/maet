# maet UX copy

This is a review of every piece of text in the maet interface, in Thai and English, with recommended changes. The reviewed copy is exported to [`maet-strings.json`](maet-strings.json) so another app can use it.

`index.html` still has the old text. Copy the changed strings from the JSON into the `I` dictionary in `index.html` to update the app.

## What's in the export

| Part | What it is |
|------|------------|
| `th`, `en` | 81 keys in each language: the app's 76 dictionary keys, plus `langToggle`, `langToggleLabel` and `docTitle` (hard-coded in `index.html` today), and `levels` and `advice` |
| `levels` | The five Thai Pollution Control Department PM2.5 levels: name, range, upper limit (`null` for the top level) and colour |
| `advice` | One health tip per level; `advice[i]` goes with `levels[i]` |
| `$about.placeholders` | What each `{name}` placeholder stands for |

`aboutBody` contains HTML (paragraphs, bold text and a link). Every other string is plain text.

## How it reads now

The copy is in good shape. It's short and plain, honest about its limits ("estimates, not measured on the street", "iPhone is not supported in this demo"), and both languages have every key. The main problems:

1. **Several errors say what went wrong but not what to do next.** This covers `samePlace`, `tooFar`, `airFail`, `routeFail` and `notifUnsupported`.
2. **One sentence is misleading.** `advPersonal` says "still within the official scale". Every value is on the scale; the point is that it's below the official warning level.
3. **The names don't match.** The settings dialog is titled "Alert settings" but also sets the warning level. The notification says "best route" where the Thai and the rest of the app say "recommended". `okTitle` says "below" when the check is "at or below".
4. **One label is unclear.** "Everyone (orange starts)" doesn't say what starts at orange.

## Words to use

Use these terms the same way everywhere:

| Use | Meaning | Avoid |
|-----|---------|-------|
| dust / ฝุ่น | PM2.5, in friendly text | smog, pollution |
| PM2.5 | in numbers, headings and the status line | PM 2.5, pm25 |
| warning level / ระดับเตือน | the user's own limit (37.5, 25 or custom) | threshold, limit |
| alert / แจ้งเตือน | the notification sent before leaving home | reminder |
| route / เส้นทาง | one walking path on the map | path, way |
| trip | the saved start and destination used for alerts | journey |
| least dust / ฝุ่นน้อยสุด | the route with the lowest dust you breathe | cleanest, healthiest |
| recommended route / ทางแนะนำ | the route maet suggests | best route |

## Changes: English

| Key | Before | After | Why |
|-----|--------|-------|-----|
| `useGps` | Use GPS location | Use my location | Says what the user gets, not how it works |
| `noResults` | No places found. Try the full name with spaces, then press Enter | No places found. Try the full name, then press Enter. | "With spaces" helps with Thai search, not English |
| `searchFail` | Search failed. Check the internet and try again | Search isn't working right now. Check your connection and try again. | Less blunt; "connection" covers Wi-Fi and mobile data |
| `gpsFail` | GPS is not available. Type a starting point… | Couldn't find your location. Type a starting point… | GPS can be on and still fail; this covers both cases |
| `airOld` | Latest data from {time} (not updated yet) | Latest data is from {time}. No newer reading yet. | Says the source hasn't posted yet, not that maet is behind |
| `airFail` | Could not load PM2.5 data | Couldn't load PM2.5. Check your connection. | Adds what to do; the Retry button sits beside it |
| `routeFail` | Could not find a walking route. Try again | Couldn't find a walking route. The route service may be busy, so try again. | Adds why |
| `tooFar` | Further than {km} km — too far to walk | These places are more than {km} km apart, too far to walk. Pick a closer destination. | Adds what to do |
| `samePlace` | Start and destination are the same place | …Pick a different destination. | Adds what to do |
| `oneRoute` | Only one sensible walking route around here. | Only one good walking route here. | Shorter; "sensible" sounds like a judgement |
| `noCoverage` | …so dust cannot be estimated. | …so maet can't estimate the dust. | Active voice |
| `okTitle` | Dust on this route is below your warning level | …within your warning level | The check is "at or below", so a route exactly at the level still gets this message |
| `alertBody`, `okBody` | … · your level {thr} | … · your warning level {thr} | Uses the same term as the rest of the app |
| `advPersonal` | Still within the official scale, but above the level you set… | Below the official health-warning level, but above the level you set… | Fixes the misleading sentence |
| `settings` | Alert settings | Warning level and alerts | The dialog sets both |
| `thrGeneral` | Everyone (orange starts) | Everyone (warns at orange) | Says what happens at orange |
| `thrSensitive` | Sensitive: asthma / allergy | Sensitive (asthma, allergies) | Same pattern as the other options |
| `thrNote` | The app warns when… | maet warns you when… | Names the app and speaks to the user |
| `tripNone` | None yet — search a route, then tap "Use current trip" | No trip yet. Search a route, then tap "Use current trip". | Says what is missing |
| `testNow` | Test the alert now | Send a test alert now | Says what the button does |
| `notifDenied` | The browser blocked notifications. Allow them in the browser site settings. | Notifications are blocked. Allow them in your browser's site settings, then try again. | Ends with the next step |
| `notifUnsupported` | This browser does not support notifications | This browser can't show notifications. Try Chrome on a computer or on Android. | Adds what to do |
| `needTrip` | Search a route first, then test the alert | Search a route first, then send a test alert. | Matches the button |
| `nHigh`, `nOk` | PM2.5 on route… your level… best route… | PM2.5 on your route… your warning level… recommended route… | Uses the agreed terms, matching the Thai "ทางแนะนำ" |
| `nNoData` | Could not load PM2.5 yet · walk {dur} | Couldn't load PM2.5 yet · walk {dur} | Matches the other errors |

## Changes: Thai

A native Thai speaker should check these before release.

| Key | Before | After | Why |
|-----|--------|-------|-----|
| `airOld` | ข้อมูลล่าสุดเมื่อ {time} น. (ยังไม่อัปเดต) | ข้อมูลล่าสุดเมื่อ {time} น. ยังไม่มีค่าใหม่ | Says the source has no new value yet |
| `airFail` | โหลดค่าฝุ่นไม่ได้ | โหลดค่าฝุ่นไม่ได้ ตรวจอินเทอร์เน็ต | Adds what to do |
| `routeFail` | หาเส้นทางเดินไม่ได้ ลองใหม่อีกครั้ง | หาเส้นทางเดินไม่ได้ ระบบเส้นทางอาจไม่ว่าง ลองใหม่อีกครั้ง | Adds why |
| `tooFar` | ไกลเกิน {km} กม. สำหรับการเดิน | สองจุดห่างกันเกิน {km} กม. ไกลเกินไปสำหรับการเดิน ลองเลือกปลายทางที่ใกล้กว่า | Adds what to do |
| `samePlace` | จุดเริ่มต้นกับปลายทางอยู่ที่เดียวกัน | …เลือกปลายทางอื่น | Adds what to do |
| `advPersonal` | ค่านี้ยังอยู่ในเกณฑ์ของกรมควบคุมมลพิษ… | ค่านี้ยังไม่ถึงระดับเริ่มมีผลกระทบต่อสุขภาพตามเกณฑ์กรมควบคุมมลพิษ… | Same fix as the English |
| `settings` | ตั้งค่าการแจ้งเตือน | ระดับเตือนและการแจ้งเตือน | The dialog sets both |
| `thrGeneral` | คนทั่วไป (เริ่มสีส้ม) | คนทั่วไป (เตือนเมื่อถึงสีส้ม) | Says what happens at orange |
| `thrSensitive` | กลุ่มเสี่ยง หอบหืด/ภูมิแพ้ | กลุ่มเสี่ยง (หอบหืด ภูมิแพ้) | Same pattern as the other option |
| `testNow` | ทดสอบแจ้งเตือนตอนนี้ | ส่งแจ้งเตือนทดสอบตอนนี้ | Says what the button does |
| `notifUnsupported` | เบราว์เซอร์นี้ไม่รองรับการแจ้งเตือน | เบราว์เซอร์นี้แสดงการแจ้งเตือนไม่ได้ ลองใช้ Chrome บนคอมพิวเตอร์หรือ Android | Adds what to do |
| `needTrip` | …แล้วค่อยทดสอบแจ้งเตือน | …แล้วค่อยส่งแจ้งเตือนทดสอบ | Matches the button |

## Other options for key strings

**Route warning title** (`alertTitle`, shown when dust on the route is above the user's level)

| Option | Copy | Tone | Best for |
|--------|------|------|----------|
| A (current, kept) | Dust on this route is above your warning level | Clear, calm | The default |
| B | High dust on this route today | Short, direct | Small screens and notification titles |
| C | This route is dustier than your limit | Plain, friendly | Younger students |

**Settings dialog title** (`settings`)

| Option | Copy | Tone | Best for |
|--------|------|------|----------|
| A (recommended) | Warning level and alerts | Descriptive | The dialog as it is now |
| B | Settings | Neutral | If more settings are added later |
| C | Your dust settings | Personal | A friendlier app |

**Test button** (`testNow`)

| Option | Copy | Tone | Best for |
|--------|------|------|----------|
| A (recommended) | Send a test alert now | Clear | The default |
| B | Try an alert | Casual | Stage demos |
| C | Preview tomorrow's alert | Explains the result | Users who don't know what an alert looks like |

## Translation notes

- **Placeholders:** Keep every `{name}` placeholder exactly as written. Word order around them can change.
- **Times:** Thai times are followed by "น." (`{time} น.`); English times have nothing after them. Keep the 24-hour clock in both.
- **Units:** µg/m³ stays the same in both languages. Thai uses กม., ม., ชม. and นาที; English uses km, m, h and min. Don't put a line break between a number and its unit.
- **Search hint:** Thai doesn't put spaces between words, so the Thai search-failure hint (`noResults`) tells people to add spaces. Keep that advice in Thai only.
- **Length:** In total, the English has about 10% more characters than the Thai, but single strings vary a lot either way. Size the route cards and the three warning-level options for whichever language is longer.
- **Health levels:** The five level names follow the Thai Pollution Control Department scale. Use the official names; don't paraphrase them.
- **Health advice:** Keep the advice text factual, and don't make it stronger than the source (for example, don't change "wear a dust mask" to "you must wear an N95").
- **Emoji:** The ⚠️ in `nHigh` is the only emoji, used only in notifications. Leave it out of on-screen text.

## Using it in another app

Load the file, pick a language, and fill in the placeholders:

```js
const S = await (await fetch('maet-strings.json')).json();
let lang = 'th';
const t = (key, vars = {}) =>
  String(S[lang][key] ?? S.th[key] ?? key).replace(/\{(\w+)\}/g, (_, x) => vars[x] ?? '');

t('tooFar', {km: 25});            // "สองจุดห่างกันเกิน 25 กม. …"
S[lang].levels[3].name;           // "เริ่มมีผลกระทบต่อสุขภาพ"
```

For i18next or similar libraries, which write placeholders as `{{name}}`, convert them once with `.replace(/\{(\w+)\}/g, '{{$1}}')`.
