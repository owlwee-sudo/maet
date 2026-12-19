# Legal handoff: maet (maet.owlwee.co)

Prepared 19 December 2026 from a three-pass review: (1) a full read of the in-app Terms and Privacy Policy (Thai and English, `DOCS` in `index.html`); (2) every claim checked against `index.html`, `supabase/migrations` and the live Supabase tables (`profiles`, `push_subs`, `feedback`, `walks`, `walk_samples`, `place_owners`); (3) a final pass over the drafts. Not legal advice. **[Lawyer]** = needs one.

Replacement text: the Claude Doc "Strict legal drafts" (https://claude.ai/artifact/2E9cpg6LBAVTeap3hJwi43), sections A (privacy), B (terms), C (cookie choices). maet can link to the shared owlwee pages and keep a short in-app summary.

## Actual risks (true today)

| # | Problem | Law | Fix |
|---|---|---|---|
| 1 | Health information (age group, conditions, mask, job, schedule, trip) syncs to Supabase when "Save health info and trip" is on. The switch is opt-in (good), but nothing says it's sensitive data, gives the legal basis, or checks age. Users under 20 only get "read with a parent". | PDPA s.26 (explicit consent for health data) and s.20 (minors), GDPR Art. 9, Washington My Health My Data Act (no size threshold; lets people sue) | Reword the switch: "I agree that maet stores my health info and trip so they sync. I'm 20 or older, or a parent or guardian agrees." Add the age confirmation before the switch can turn on. |
| 2 | The switch note says the data is saved "in your owlwee account", but it's stored in maet's Supabase database (Japan), not owlwee.co. | FTC s.5, GDPR Art. 5(1)(a) | Change `meNoteOn` and `shareOnToast` (Thai and English) to "in maet's database". |
| 3 | No retention period for account data or feedback ("until we delete them"). | PDPA s.23(3), GDPR Art. 13(2)(a), COPPA retention policy | Add a scheduled job: delete `feedback` older than 12 months, and `profiles` (and their trips) 12 months after the last sign-in. Then state those periods. |
| 4 | The controller is "Team Anemo, a student team", with no contact other than in-app feedback. owlwee.co's policy calls maet "my app", so the two disagree. | PDPA s.23, GDPR Art. 13(1)(a), Quebec Law 25 | Name one controller and add `privacy@owlwee.co`. **[Lawyer]** |
| 5 | No legal bases, no right to complain to an authority, and only Japan mentioned for transfers (Cloudflare, Google Fonts and unpkg are US/global; OSM services are EU). | PDPA s.23 and s.28, GDPR Art. 13 and Ch. V | Use draft A s.3, s.7 and s.9. |
| 6 | The consent screen bundles "I accept the Terms and the Privacy Policy" into one tick. Accepting a privacy policy isn't consent under the GDPR, and terms acceptance shouldn't be tied to data consent. | GDPR Art. 7(2), PDPA s.19 | Change it to "I accept the Terms of Service and have read the Privacy Policy." Keep health consent on its own switch (item 1). Bump `TERMS_V` so everyone sees it again. |
| 7 | "No tracking" may be untrue if Cloudflare Web Analytics is on for owlwee.co subdomains (owlwee.co's policy says it is). | FTC s.5 | Check the dashboard. Either exclude maet.owlwee.co or mention the cookie-free visit counter. |
| 8 | Google Fonts (Anuphan) and unpkg load from outside, sending visitors' IP addresses to them. | GDPR, ePrivacy (strict EU view) | Self-host the font and libraries. |

## Potential risks

| # | Problem | Law | Fix |
|---|---|---|---|
| 9 | The `walks` and `walk_samples` tables can hold precise GPS traces with times. They're unused today (0 rows, no app code). | GDPR (location), Vietnam PDPL (location safeguards), Washington My Health My Data Act (precise location) | Before using them: opt-in consent, an 18+ (or guardian) rule, a stated retention period, and a policy update first. |
| 10 | Feedback can carry settings including health info (`about_user`) when ticked. | PDPA s.26, GDPR Art. 9 | The tick box text must say it includes health info; delete after 12 months (item 3). |
| 11 | The terms have no governing law, liability cap, minimum age or licence for places users add. | Enforceability | Link to the shared owlwee Terms (draft B) and keep a short in-app summary. |
| 12 | Future product analytics (opt-in usage data). | ePrivacy 5(3), DPDP (no tracking of under-18s), Brazil Digital ECA (health and wellness apps likely used by minors) | Use the shared banner. No health data and no under-18s in analytics. Bump `TERMS_V` when the policy changes. |

## Status (19 December 2026)

Built on branch `legal-handoff` (this pull request). Not legal advice: I'm not a lawyer.

| # | What changed | Where | Live? |
|---|---|---|---|
| 1 | Turning on health sync now opens a consent screen: what is stored, why, where (Supabase, Japan), that it's sensitive, an age choice ("20 or older" or "13 to 19 and a parent or guardian agrees") and a separate tick. "Agree and save" stays off until both are chosen; "Not now" is just as easy. The consent record (version, time, age choice) is saved with the data. People who switched it on before get asked again; "Not now" removes the database copy. | `index.html` (`#hcD`, `askHealthConsent`, `recheckHealthConsent`, sync code) | With the merge |
| 2 | "owlwee account" wording changed to "maet's database" everywhere the health switch and sync are described. | `index.html` strings | With the merge |
| 3 | Time limits stated in the policy; the daily job that enforces them is in a migration. | `supabase/migrations/20261219140000_privacy_consent_retention.sql` | **Waits for Trin's yes** (deletes real data) |
| 4 | Controller named: "made by Team Anemo, run by owlwee (owlwee.co)"; contact `privacy@owlwee.co`. **[Lawyer]** for the legal name. | Privacy Policy and Terms | With the merge |
| 5 | Legal bases, transfers abroad (Japan, US, Europe), rights list, right to complain to the PDPC or local authority, breach notice. | Privacy Policy | With the merge |
| 6 | Consent screen: "I accept the Terms of Service and have read the Privacy Policy. I'm 13 or older, and if I'm under 20, a parent or guardian agrees too." Health consent is separate (item 1). `TERMS_V` bumped to `2026-12-19`, so everyone sees it again. | `index.html` | With the merge |
| 7 | "No tracking" replaced by "no ads, no tracking cookies, no usage analytics", plus a line that Cloudflare may count total visits without cookies. **Still to check** in the Cloudflare dashboard whether Web Analytics is on for maet.owlwee.co. | Privacy Policy | With the merge |
| 8 | Font (Anuphan, OFL) and Leaflet, MapLibre GL and maplibre-gl-leaflet are served from `vendor/` (same versions as before, from the npm registry). No requests to Google Fonts or unpkg. | `vendor/`, `index.html` head | With the merge |
| 10 | Feedback switch says it includes health info and needs a guardian's OK under 20; log and settings deleted after 90 days, message after 12 months. | `index.html` strings, migration | Text with the merge; deletion waits for the migration |
| 11 | Terms now have minimum age 13, guardian agreement under 20, licence for added places, liability cap (THB 1,000) with consumer carve-outs, Thai law and courts with consumer rights kept. **[Lawyer]** | Terms | With the merge |
| 12 | Future analytics: policy says off until "Allow", no under-18s, no health data, no reuse of old data. | Privacy Policy | With the merge |

Before or right after the merge:
- [ ] Set up `privacy@owlwee.co` (Cloudflare Email Routing to your inbox), because the policy now names it.
- [ ] Check Cloudflare Web Analytics for maet.owlwee.co (item 7).
- [ ] Apply the migration once you say yes, then check `select private.prune_personal_data();` runs (it deletes nothing today: all data is newer than 90 days).
- [ ] One account switched health sync on before consent had its own step. The app asks that person again next time they open maet. Optional: delete that copy now instead of waiting.
- [ ] Item 9 (`walks`, `walk_samples`) unchanged: still unused; needs its own consent before any use.
- [ ] Lawyer check for items 4 and 11, and the Thai wording.

## Practice changes to ship with the new text

- [ ] Age confirmation and new wording on the health switch (items 1–2)
- [ ] Retention job (pg_cron) for `feedback` and inactive `profiles` (item 3)
- [ ] New consent wording and a `TERMS_V` bump (item 6)
- [ ] Fonts and libraries self-hosted (item 8)
- [ ] A way to ask for deletion besides feedback: `privacy@owlwee.co`

This file is listed in `.assetsignore`, so it never goes online.
