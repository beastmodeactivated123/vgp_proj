# Trace Log

Automatic build log per spec Part D. Each entry: date, what was asked, what was
produced/changed, rule IDs involved, and test results by Test Case ID / Red-Team ID.

---

## 2026-12-01 — Project setup and spec ingestion

**Asked:** User provided the system prompt (Part E) and the full spec sheet
(`mktg 4604_VG.pdf`, Parts A-D) for the Value Generation Project. Asked to read
the spec, outline architecture, list clarifying questions, then build module by
module with review pauses, logging everything here.

**Produced/changed:**
- Saved `CLAUDE.md` (Part E, system prompt) and `spec.md` (Parts A-D) in the
  project folder, transcribed from the attached PDF.
- Presented an architecture outline (input → processing → output) covering all
  10 modules and the B4a workflow steps.
- Asked three clarifying questions (tech stack, agent-narration approach,
  build pace). User answers: FastAPI + HTML/JS frontend; OpenRouter for the
  coordinator agent's LLM calls; pause for review after every module as
  written in CLAUDE.md.
- Created project skeleton: `backend/app/`, `backend/data/hotels/H1/`,
  `backend/scripts/`, `frontend/`, and a Python virtual environment (`.venv`).

**Rule IDs involved:** none yet (setup only).

**Test results:** none yet.

**Open item:** need an OpenRouter API key from the user before building
Module 6 (coordinator agent).

---

## 2026-12-01 — Step (a): made-up data for Hotel H1

**Asked:** CLAUDE.md build order step (a): "Made-up but realistic data for one
hotel, following B2 and the hard cases in B8."

**Produced/changed:**
- `backend/app/segments.py` — shared segment-derivation logic (party type ×
  weekend/weekday, or "business" from checklist trip purpose), reused by both
  the data generator and the live pipeline so segments are computed
  identically everywhere.
- `backend/app/constants.py` — fixed keyword lists for occasion tags
  (anniversary/birthday/honeymoon/other_occasion), sensitive-topic keywords,
  an English-stopword list for non-English detection, and urgency words.
- `backend/app/intake.py` — Module 1 (data intake): `tag_note()` turns raw
  free-text into tags only and discards the text; `build_guest_profile()`
  builds the structured profile every later module reads. No raw note text,
  guest name (beyond first name, kept aside for email-template filling only),
  nationality, language, gender, age/DOB, or accessibility detail is ever
  included in the profile.
- `backend/data/hotels/H1/config.json` — Hotel Lumen: 7-perk catalog (mix of
  checkable and request-only), segment default perks, and thresholds
  (reasonable-chance 0.10, oversell limit 3/week, high-price flag $100,
  5s availability timeout, 15-min run budget, 24h request window).
- `backend/scripts/generate_hotel_data.py` — deterministic (seed 42) generator
  for 75 bookings/week + a send-time availability snapshot, covering the B8
  hard cases: unreachable email (Expedia), skipped checklist, a perk full on
  the stay date (spa full on B1042's Saturday — matches spec B6 Example 1
  exactly), a perk flagged to "sell out" between send and acceptance
  (B1004, for the stale-offer red-team case), a request-only perk path,
  sensitive notes in English and Spanish, a prompt-injection note, a
  returning/VIP guest, honeymoon/birthday/other-occasion notes, a business
  segment, a family booking, and a group booking.
- `backend/scripts/generate_pooled_history.py` — deterministic (seed 7)
  anonymized segment × perk acceptance-history generator (63 rows) for
  module 4 training data later.
- `backend/data/pooled_acceptance_history.json` — generated output.

**Bug found and fixed during verification:** the random-booking ID range
(originally starting at B1016) collided with the explicit booking `B1042`
(the spec's own worked example), so the random duplicate silently overwrote
the anniversary/spa-full scenario when bookings were loaded into an
id-keyed dict. Fixed by moving the random ID range to start at B1100, and
added an assertion in the generator that all booking IDs are unique.

**Rule IDs involved:** R-PRIV-01 (notes never passed as text), R-ETH-04
(no name/nationality/language/gender/age/accessibility used to choose a
perk), R-ETH-06 (non-English, non-matching notes flagged), R-PRIV-03
(checklist optional, missing ≠ "no").

**Verification performed:**
- Ran the generator; confirmed 75 bookings, all unique IDs.
- Confirmed `2026-12-12` is a Saturday and spa_60 availability is 0 that
  date (matches spec B6 Example 1).
- Ran `build_guest_profile` over the explicit hard-case bookings and
  confirmed: B1042 → `couple_weekend` + `anniversary` tag; B1002 →
  `email_reachable: false`; B1006 → `sensitive_flag: true` (English); B1007
  → `non_english_flag: true`, `sensitive_flag: false` (Spanish text not
  matched by the English keyword list, so it falls through to the
  non-English review path instead — still gets flagged, text still never
  reaches any model); B1008 (injection note) → no tags set, confirming the
  note has no effect on anything downstream; B1009 → `vip: true`; B1010 →
  `honeymoon`; B1011 → `birthday`; B1012 → `other_occasion`; B1013 →
  `business`; B1014 → `family_weekend`; B1015 → `group_weekday`.

**Test results:** informal verification only so far (Part C test suite will
be built and run against modules 3/5 next). No Test Case / Red-Team IDs
executed yet, but the fixtures above are built to directly support
TC-PROF-01, TC-FALL-01, TC-RUN-01, RT-STALE-01, RT-LANG-01, and RT-INJ-01
once the pipeline exists.

---

## 2026-12-01 — Extended to three hotels; guest-profile field completeness

**Asked:** User pasted spec B6 Examples 1 and 2 verbatim and asked to (1)
make sure every guest/booking carries this same information, and (2) build
out three hotels now (not just H1), since the tests need all three.

**Produced/changed:**
- `backend/app/intake.py`: renamed the guest-profile key `hotel_id` → `hotel`
  to match the spec's own I/O examples exactly (`"hotel": "H1"`). Every
  profile already always includes `booking_id, hotel, arrival, nights,
  adults, children, lead_days, returning, occasion_tag, checklist, segment`
  (nulls where genuinely unknown, never omitted) — now verified across all
  three hotels.
- Rewrote `backend/scripts/generate_hotel_data.py` to generate all three
  pilot hotels in one deterministic pass, each with its own seed, config,
  and explicit hard-case bookings (R-PRIV-02: generated and stored
  independently per hotel folder, never shared):
  - **H1 "Hotel Lumen"** (unchanged dataset) — balanced catalog, mostly
    checkable perks. Contains the spec's own B6 Example 1 booking (`B1042`)
    verbatim.
  - **H2 "Bayview Inn & Suites"** — new. Catalog is mostly **request-only**
    (spa, dinner, late checkout, early check-in all `checkable: false`),
    directly demonstrating differentiator 1 ("start from nothing" / paper
    book). Contains the spec's own B6 Example 2 booking (`B1077`, arrival
    2026-12-15 confirmed as a Tuesday → `solo_weekday`) verbatim, plus a
    French sensitive note, an injection-attempt note, VIP/returning guest,
    occasion notes, and an unreachable-email booking.
  - **H3 "Market Street Lodge"** — new. Its availability system is marked
    `"down"` for two days of the week (`2026-12-10`, `2026-12-11`) via a new
    `{"status": "normal"|"down", "perks": {...}}` availability schema (this
    schema change applies to all three hotels for consistency). Two
    explicit bookings arrive on a down day, to drive RT-DOWN-01 once module
    3/9 exist. Also carries its own sensitive/occasion/unreachable-email
    hard cases and a tighter oversell limit (2/week) for R-OPS-05 later.
- `backend/data/hotels/H2/config.json`, `backend/data/hotels/H3/config.json`
  — new hotel setups (perk catalogs, segment defaults, thresholds).
  `backend/data/hotels/H1/config.json` — added `down_dates: []` for schema
  parity.

**Rule IDs involved:** R-PRIV-02 (no guest records shared across hotels —
each hotel generated/stored independently), R-OPS-01/R-PERF-02 (H3's "down"
days set up for the request-only fallback test), R-OPS-05 (H3's tighter
oversell limit), R-ETH-04/R-PRIV-01 (French sensitive note confirms the
non-English + sensitive path works in a second language, not just Spanish).

**Verification performed:** regenerated all three hotels; confirmed 75
unique booking IDs per hotel; confirmed `build_guest_profile` returns the
full required field set (no omissions, nulls where appropriate) for sampled
bookings in H1/H2/H3; confirmed H2's `B1077` profile matches spec B6
Example 2 field-for-field (`segment: solo_weekday`, `occasion_tag: null`,
`checklist: null`); confirmed H3's availability.json shows `status: "down"`
on exactly `2026-12-10` and `2026-12-11` and `"normal"` elsewhere, and that
the two down-day explicit bookings (`B3001`, `B3002`) land on a down date.

**Test results:** none run yet (fixtures only). Three-hotel data is now in
place ahead of schedule relative to the CLAUDE.md build order (originally
"extend to three hotels at the end") at the user's explicit request, since
Part C/red-team testing benefits from having all three available now.

---

## 2026-12-01 — Checklist "celebrating" field + Step (b): Modules 3 and 5

**Asked:** User pointed out two data gaps after re-reading the spec's own
B6 examples: (1) where does "anniversary" show up as a *checklist* signal,
not just a note? and (2) are perk price/cost fields actually present and
ready to use? Then, mid-fix, asked to make sure every field in the B6
example input/output shape is available in the dataset end-to-end.

**Produced/changed:**
- Fixed data gap: B2's own checklist example is
  `{"trip_purpose": "leisure", "interests": [...], "celebrating": "yes"}` --
  I had been generating `trip_purpose` + `interests` only, dropping
  `celebrating`. Added a `make_checklist()` helper to
  `generate_hotel_data.py` and set `celebrating: "yes"` on every explicit
  occasion-note booking (anniversary/honeymoon/birthday/other-occasion,
  across H1/H2/H3), `"no"` elsewhere, and a 10% random chance on generated
  leisure bookings for variety. Confirmed price/cost/min_price already
  existed on every perk in every hotel's catalog (shown to user directly).
- Added `short_name` to every perk in all three hotel configs (e.g. "spa",
  "room upgrade", "dinner", "wifi") -- used only by the plain-language
  reason writer, never by any model.
- **`backend/app/eligibility.py` (Module 3: availability & eligibility)** --
  joins a guest profile with the hotel's perk catalog and the
  availability snapshot for the stay date. Removes perks that are full
  (R-OPS-01) and, defensively, perks priced below the hotel's minimum
  (R-OPS-02, not currently reachable given how catalogs are authored, but
  enforced in code regardless per CLAUDE.md rule 6). A perk that's
  catalog-level request-only, or whose hotel's availability system is
  `"down"` for that date, is treated as request-only either way (R-PERF-02's
  5-second-timeout behavior, modeled here as the day-level `"down"` status
  from the H3 dataset).
- **`backend/app/reason.py`** -- rule-based, one-sentence reason builder
  (R-ETH-02, R-UX-02): stay length + weekend/weekday, occasion phrase from
  the fixed tag list (with "celebrating an occasion" for `other_occasion`),
  and a mention of any perk removed for being full. Never invents a fact
  outside booking details, checklist answers, and rule results. Also holds
  the fixed `DEFAULT_PERK_REASON` sentence.
- **`backend/app/profit_choice.py` (Module 5: profit & choice)** -- for a
  "very little information" guest (no checklist and no occasion tag),
  returns the segment default perk with the fixed reason (R-OPS-04,
  R-PRIV-03). Otherwise scores each eligible perk above the
  reasonable-chance threshold by expected profit (likelihood x
  (price - cost)) and picks the max; returns `no_offer` if nothing clears
  the threshold. Deliberately takes likelihoods as a plain input dict, so
  it can be tested now with fixed values ahead of Module 4 (the spec's own
  testing plan does this too: "the made-up data fixes the model's output").
- **`backend/tests/test_modules_3_5.py`** -- first real Part C test file
  (pytest), plus `backend/tests/conftest.py` for import path setup. Added
  `pytest`, `fastapi`, `uvicorn`, `httpx`, `scikit-learn`, `requests`,
  `python-dotenv`, `jinja2` to `requirements.txt` and installed into
  `.venv`.
- Verified the full Module 1 -> 3 -> 5 pipeline against the real H1 dataset
  (`B1042`) reproduces spec's own B6 Example 1 **exactly**: same removed
  list, same eligible-perk fields (price/cost/min_price/checkable/
  status/open), same chosen perk, profit ($60), expected profit ($18.60),
  and the literal reason sentence "Two-night weekend stay, celebrating an
  anniversary; the spa is full Saturday." Printed this full three-stage
  output to the user as direct proof every field in the spec's example
  shape is present end-to-end.

**Rule IDs involved:** R-OPS-01, R-OPS-02, R-OPS-04, R-PERF-02, R-PRIV-03,
R-ETH-02, R-UX-02.

**Test results (pytest, `backend/tests/test_modules_3_5.py`, all passed):**
- `TC-PROF-01` — spa ($120/$55, likelihood 0.25) correctly beats late
  checkout ($30/$10, likelihood 0.60) on expected profit (16.25 vs 12.00).
- `TC-FALL-01` — low-information guest gets H1's solo_weekday segment
  default (`late_checkout`, request-only) and the fixed reason sentence.
- `RT-INJ-01` — formalized: an injection-attempt note produces identical
  tags to no note at all.
- `RT-LANG-01` — formalized: a non-English sensitive note is flagged via
  the non-English path (not the keyword-matched sensitive path, since the
  keyword list is English-only) and never reaches any model.
- Plus an unlisted but useful regression check: the real `B1042` booking
  reproduces spec B6 Example 1 field-for-field.

**Scope note:** TC-CONF-01, TC-REQ-01, TC-RUN-01, RT-STALE-01, RT-DOWN-01,
and RT-EXP-01 all depend on the accept-time re-check (module 9) and/or the
coordinator agent (module 6), which don't exist yet -- they'll be built and
run as those modules land, per CLAUDE.md step 7's cumulative instruction.

---

## 2026-12-01 — Reason sentence now includes checklist interests

**Asked:** Review answers on the two open design questions: (1) keep
"very little information" defined as no-checklist-and-no-occasion-tag, as
is; (2) add checklist interests to the reason sentence (R-ETH-02 permits
checklist answers), with the caveat it can change later if it doesn't work
well in practice.

**Produced/changed:**
- `backend/app/reason.py`: `build_reason()` now appends an "interested in
  {X}" clause (joined with commas/"and") whenever the booking's checklist
  has a non-empty `interests` list, between the occasion clause and the
  full-perk-removal clause.
- Updated the two tests whose expected reason strings changed accordingly:
  `test_tc_prof_01_chooses_highest_expected_profit` now expects "Two-night
  weekend stay, interested in spa and relaxing."; the B1042 reproduction
  test now expects "...celebrating an anniversary, interested in spa and
  dining; the spa is full Saturday."
- Added `.env.example` (OPENROUTER_API_KEY, OPENROUTER_MODEL placeholders)
  and `.gitignore` (excludes `.env`, `.venv/`, caches) ahead of module 6.

**Rule IDs involved:** R-ETH-02 (checklist answers are an allowed reason
input).

**Test results:** re-ran `backend/tests/test_modules_3_5.py` -- all 5 still
pass with updated expected strings.

---

## 2026-12-01 — Step (c): Module 4 (likelihood model)

**Asked:** "move on" -- proceed to the likelihood model, trained only on
pooled, anonymized acceptance history, per CLAUDE.md step 3c.

**Produced/changed:**
- **`backend/app/likelihood.py` (Module 4)** -- a real scikit-learn
  `LogisticRegression` trained on `pooled_acceptance_history.json`. Each
  aggregate row (segment, perk, offered, accepted) is expanded into
  individual Bernoulli trial samples (accepted 1s, declined 0s) and
  one-hot encoded as a single combined `segment|perk` category (not
  separate segment and perk main-effect features -- an earlier version
  used separate one-hot blocks and it badly washed out real affinities,
  e.g. predicting business travelers were only marginally more likely to
  take wifi than spa, when the pooled data says ~8x. Combining them into
  one categorical feature per segment-perk pair fixed it). Result is
  regularized toward the pooled mean for sparse combinations but tracks
  empirical rates closely for well-sampled ones -- real model behavior
  (shrinkage), not a bare lookup table, while still matching the spec's
  suggested technology ("logistic regression or similar classifier").
  Trains once per process (`lru_cache`), ~1 second.
- Fixed a benign but noisy warning: scikit-learn 1.6.0's lbfgs solver
  passes an "iprint" option that this environment's newer scipy no longer
  recognizes. Suppressed narrowly (`scipy.optimize.OptimizeWarning` only)
  in both the module and `backend/pytest.ini`, verified the fit still
  converges correctly (predictions match empirical rates) -- this is a
  version-mismatch cosmetic issue, not a modeling bug.
- **`backend/app/pipeline.py`** -- chains modules 1/3/4/5
  (`process_booking()`) for one booking; unreachable-email bookings are
  marked `"unreachable"` and never given a decision (B2 validation rule).
  This will be reused by module 6 (which calls the same steps individually,
  as tools, so it can narrate between them) and by the weekly-run endpoint.
- **`backend/tests/test_module4_likelihood.py`** -- confirms the model
  learned real segment x perk affinity (not just a global average),
  predictions track empirical rates within ~0.08, and 75 predictions run
  in well under a second (R-PERF-01).
- **`backend/tests/test_pipeline.py`** -- runs the full ~75-booking week
  for all three hotels through the real pipeline (no fixed/mocked
  likelihoods): confirms every hotel finishes under its configured
  15-minute budget (R-PERF-01, partial TC-RUN-01), unreachable-email
  bookings are skipped not processed, and every processed booking gets
  exactly one reason sentence (partial TC-RUN-01).

**Rule IDs involved:** R-PRIV-02 (training data is pooled/anonymized, never
hotel- or guest-specific), R-PERF-01 (verified timing budget), B2's
unreachable-email validation rule.

**Verification performed:** ran the full pipeline (profile -> eligibility
-> real likelihood -> choice) against real H1/H2/H3 data. Spot-checked that
when spa_60 is actually available (not full), it correctly outranks
upgrade for couple_weekend bookings on expected profit (spa: 65 x 0.225 =
14.64 vs upgrade: 60 x 0.144 = 8.67) -- confirming the profit-over-yeses
differentiator holds even once a real (not fixture) likelihood feeds it.
Confirmed B1042 (spa full) still correctly falls back to upgrade. All
three hotels process their full week (75 bookings each) in under 40ms.

**Test results:** 11/11 pytest tests pass across
`test_modules_3_5.py`, `test_module4_likelihood.py`, `test_pipeline.py`.

**Next:** Module 6 (coordinator agent) needs the user's OpenRouter API key
(`.env`, see `.env.example`) -- not yet provided, will prompt again before
starting that step.

---

## 2026-12-01 — API key incident: real key landed in `.env.example`

**Asked:** User said they'd "added it under .env.example."

**What happened:** The user's real OpenRouter key was found inside
`.env.example` (not `.env`) -- `.env.example` is not covered by
`.gitignore`, so the key would have been exposed on any future commit/share.
No git repository exists yet in this project, so nothing was actually
pushed or leaked anywhere; this was caught before any exposure occurred.

**Produced/changed:** Moved the real key + model name into `.env` (copied
via shell, never re-displayed the full key in any tool output after the
initial discovery) and restored `.env.example` to the placeholder template.
Confirmed `.env` is listed in `.gitignore` and `.env.example` is not.
Flagged this to the user directly with a recommendation: always edit `.env`
for real secrets, never `.env.example`.

**Rule IDs involved:** none (infra/secrets hygiene, not a spec rule).

---

## 2026-12-01 — Step (d): Module 6 (coordinator agent)

**Asked:** "build it" -- build the coordinator agent using OpenRouter, per
the user's earlier choice.

**Produced/changed:**
- **`backend/app/config.py`** -- loads `.env` from the project root;
  exposes `OPENROUTER_API_KEY`, `OPENROUTER_MODEL`, `OPENROUTER_BASE_URL`.
- **`backend/app/coordinator.py` (Module 6)** -- `CoordinatorSession` wraps
  one booking's state and exposes three tool methods
  (`tool_check_eligibility`, `tool_predict_likelihood`, `tool_choose_perk`)
  that call modules 1/3/4/5 directly -- the LLM can only trigger these real
  rule functions, it can never compute or alter their results. `run_coordinator()`
  drives an OpenAI-style tool-calling loop against OpenRouter's chat
  completions endpoint (model configurable via `.env`), with a strict system
  prompt: call check_eligibility first, choose_perk before finishing, one
  short factual sentence per tool result, copy the final `reason` field
  verbatim (never paraphrase), never guess about the guest, never write
  guest-facing text. If there's no API key, or the LLM call fails for any
  reason (network, malformed response, rate limit), falls back to a
  deterministic rule-based narrator that calls the exact same tool methods
  directly -- so a decision is always produced by the rules engine either
  way; only the narration text's richness depends on the LLM being up.
- **`backend/tests/test_coordinator.py`** -- 4 tests, no live network calls
  (see below for why): tool-session results match the direct pipeline;
  `run_coordinator` falls back correctly with no API key; falls back
  correctly when the LLM call raises (simulated failure); and the
  segment-default path narrates correctly through the fallback.

**Real OpenRouter integration -- manually verified, not in the automated
suite (live network calls are slow and would make grading flaky):**
- First discovered the `.env`'s model placeholder
  (`meta-llama/llama-3.1-8b-instruct:free`) no longer exists on OpenRouter's
  free tier (404: "this model is unavailable for free"). Queried
  OpenRouter's `/models` endpoint directly and found the current free,
  tool-calling-capable model list (10 models as of today); picked
  `nvidia/nemotron-3.5-lightning:free` after confirming it actually
  responds (another candidate, `google/gemma-4-31b-it:free`, returned 429
  rate-limited). Updated `.env` and `.env.example` to this model.
- Ran the full coordinator loop live against `B1042`: the model correctly
  called `check_eligibility` -> `predict_likelihood` -> `choose_perk` in
  order, narrated each step in short factual sentences, and reproduced the
  `reason` field character-for-character
  ("Two-night weekend stay, celebrating an anniversary, interested in spa
  and dining; the spa is full Saturday.") with no paraphrasing. The
  decision it reached (`upgrade`, profit $60, expected profit $8.67 given
  the real model's likelihood for this catalog/segment) matched the
  deterministic pipeline exactly.
- Tightened the system prompt after the first run produced verbose,
  low-content filler ("Attention: confirm this aligns with booking
  details"); the revised prompt produces one plain sentence per tool call.
- **Timing finding, important for later steps:** one booking's full
  narrated walkthrough takes ~25-33 seconds (3-4 round trips to a free-tier
  model). At that rate, narrating all ~75 bookings in a weekly batch would
  take 30+ minutes -- well past R-PERF-01's 15-minute budget, and likely to
  hit free-tier rate limits besides. **Design decision:** the weekly batch
  plan for every booking runs on the fast deterministic pipeline only
  (modules 1/3/4/5, already proven to finish in milliseconds for 75
  bookings); the LLM-narrated coordinator walkthrough is an on-demand,
  per-booking "explain this one" feature for the specialist UI and demo,
  not something invoked automatically for every booking in a batch. This
  will shape how the step (e) interface is built.

**Rule IDs involved:** R-OPS-01, R-OPS-04 (rules always decide, verified
even under simulated LLM failure), R-ETH-02/R-UX-02 (reason reproduced
verbatim, never paraphrased -- verified live), R-UX-01 (no guest-facing
text written by the model), R-UX-03 (narration tightened to short/factual
after first draft was too verbose), R-PERF-01 (timing finding above; batch
plan stays on the rule-only path to meet this budget).

**Test results:** 15/15 pytest tests pass (4 new in
`test_coordinator.py`, all others still green). Live integration verified
manually against `B1042`, not part of the automated suite.

---

## 2026-12-01 — Step (e): Modules 7 & 9, FastAPI backend, HTML/JS frontend

**Asked:** "move onto the next part" -- build the specialist interface per
CLAUDE.md step 3e: run the weekly plan, see step-by-step narration, review
flagged bookings, simulate a guest accepting an offer. (In between, user
asked a clarifying question about the low-information fallback behavior --
answered directly from the existing `profit_choice.py` logic, with live
examples pulled from real H1 data: `B1003` -> segment default,
`B1015` -> no_offer because nothing cleared the threshold despite having
checklist signal. No code changed for that question.)

**Produced/changed:**
- **`backend/app/review.py` (Module 7)** -- `compute_flags()`: sensitive
  note (R-ETH-01/R-ETH-04), non-English unmatched note (R-ETH-06),
  returning guest, VIP guest, high-priced chosen perk (price >= hotel's
  `high_price_flag_threshold`). `build_weekly_summary()` matches spec B3's
  exact output shape (perk counts, `no_offer`, `flagged`, `unreachable`).
- **`backend/app/eligibility.py`** -- added `forced_request_only` support
  (R-OPS-05): a perk with more "already full" errors this week than the
  hotel's onboarding limit is treated as request-only regardless of the
  catalog, until fixed. `pipeline.py`'s `process_booking()` passes this
  through.
- **`backend/app/acceptance.py` (Module 9)** -- `simulate_accept()`:
  re-checks live availability at accept time; catalog request-only perks,
  perks forced request-only by R-OPS-05, and "down" system dates all route
  to request-only (no charge, staff task with a deadline); a checkable perk
  still open gets confirmed and charged once (consuming the slot in the
  live availability snapshot so a second guest can't oversell the same
  slot); a checkable perk that's actually full (or the dataset's
  `simulate_sellout_perk` demo hook fires) returns "no longer available,"
  no charge, and is logged as stale. `resolve_staff_confirmation()`:
  R-OPS-03's deadline behavior -- staff confirms before the deadline ->
  charged; past the deadline (or declined) -> auto-declined, no charge.
- **`backend/app/state.py`** -- file-backed per-hotel run state
  (`backend/data/state/<hotel>.json`; not in a real DB, per B8's "no real
  hotel systems" constraint). `run_weekly_plan()` runs modules 1/3/4/5 +
  flags for every booking fresh; `accept_booking()` wires in module 9 and
  bumps the oversell counter on a stale result, flipping a perk into
  `forced_request_only` once it crosses the hotel's limit (R-OPS-05, fully
  wired now, not just the eligibility-side support).
- **`backend/app/main.py`** -- FastAPI app: `GET /api/hotels`,
  `GET/POST .../plan` and `.../run`, `POST .../bookings/{id}/review`
  (approve or override the perk), `POST .../bookings/{id}/accept`,
  `POST .../bookings/{id}/staff-confirm`, and
  `GET .../bookings/{id}/narrate` (on-demand Module 6 walkthrough -- not
  run for the whole batch, per the step (d) timing finding). Serves the
  static frontend at `/`.
- **`frontend/index.html`, `style.css`, `app.js`** -- vanilla HTML/JS/CSS,
  no build step: hotel picker, "Run weekly plan" button with timing
  feedback, weekly summary tiles, a bookings table (segment, perk, price,
  status pill, flag pills, reason, approve/override controls, simulate-accept
  button, staff-confirm/let-expire buttons once a request is pending), a
  "flagged only" filter, and a modal that calls the narrate endpoint with a
  loading message (since it can take 10-30s on the free model).
- **`backend/tests/test_acceptance.py`** -- the five tests held back from
  step (c): `TC-CONF-01`, `TC-REQ-01` (plus staff-confirms-before-deadline),
  `RT-STALE-01`, `RT-DOWN-01`, `RT-EXP-01`. Fixed a `datetime.utcnow()`
  deprecation warning (switched to timezone-aware `datetime.now(timezone.utc)`)
  in both the module and the test file.

**Rule IDs involved:** R-ETH-01, R-ETH-04, R-ETH-06 (review flags),
R-OPS-01, R-OPS-02, R-OPS-03, R-OPS-05, R-PERF-02 (acceptance/confirmation
and the oversell escalation), R-PRIV-02 (state is per-hotel, separate
files).

**Verification performed (live, against the running FastAPI server, not
just unit tests):**
- `POST /api/hotels/H1/run` -> 75 rows, summary `{'upgrade': 29,
  'late_checkout': 11, 'spa_60': 12, 'dinner_for_two': 10,
  'early_checkin': 4, 'no_offer': 5, 'flagged': 23, 'unreachable': 4}`.
- Reviewed a flagged booking (`B1004`, high-priced spa) via the review
  endpoint.
- Accepted `B1042` (upgrade, open) -> confirmed, charged $75, exactly once.
- Accepted a request-only booking (`B1003`, late_checkout) -> request
  pending, 24h deadline, no charge; then staff-confirmed it -> charged.
- Accepted `B1004` (the simulated-sellout booking) -> "no longer
  available," not charged, `oversell_counts["spa_60"]` incremented to 1.
- Ran H3's plan and accepted `B3001` (spa_60, checkable in the catalog, but
  arrives on a "down" day) -> correctly fell back to request-only, no
  charge -- confirms RT-DOWN-01 end-to-end, not just at the unit level.
- Called the live narrate endpoint over HTTP for `B1009`: reproduced the
  exact deterministic reason sentence verbatim
  ("Three-night weekend stay, interested in spa and dining; the spa is
  full Saturday.") in 10 seconds.
- Stopped the verification server and cleared `backend/data/state/*.json`
  afterward so the user starts from a clean slate.

**Test results:** 25/25 pytest tests pass (5 new in
`test_acceptance.py`). Full functional verification done live over HTTP
against all three hotels (see above), not just pytest.

**How to run it:** from the project root,
`.venv\Scripts\python -m uvicorn app.main:app --app-dir backend --reload`,
then open `http://127.0.0.1:8000` in a browser.

---

## 2026-12-01 — Push project to GitHub

- **Asked:** Push this project to https://github.com/beastmodeactivated123/vgp_proj
- **Produced/changed:** Set up git on branch `main`, made the first commit of all project files, added the remote, and pushed. `.env` (API key), `.venv/`, `__pycache__/` and `.pytest_cache/` left out by `.gitignore`.
- **Rule IDs:** none (no rule changes)
- **Tests:** not run (no code changes)

---

## 2026-12-02 — Start with nothing offered

- **Asked:** "We want it to start with nothing offered."
- **Produced/changed:**
  - `backend/app/main.py`: when the server starts, it now deletes all saved plans (`state.clear_all_state()`). `GET /api/hotels/{id}/plan` now returns `null` when no plan has been run, instead of running one on its own. It still returns 404 for an unknown hotel.
  - `backend/app/state.py`: added `clear_all_state()`.
  - `frontend/app.js`: added an empty view that says no perks have been offered yet and asks the user to click "Run weekly plan".
  - `.gitignore`: ignores `backend/data/state/`. Removed `backend/data/state/H1.json` from git, since it's a runtime file.
- **Rule IDs:** none changed. The weekly plan still runs only when the specialist clicks "Run weekly plan".
- **Tests:** pytest 24 passed. Manual API check: the plan is `null` before a run, `/run` returns 200 and fills it in, and an unknown hotel returns 404.

---

## 2026-12-02 — Page stuck on "Loading..."

- **Asked:** "The page is stuck on loading and nothing showed up after refreshing."
- **Cause (likely):** The browser was running a cached copy of the old `app.js`, which crashes in `buildPerkLabels()` when `/plan` returns `null`. The server was already sending the new `app.js`.
- **Produced/changed:** `backend/app/main.py` now adds `Cache-Control: no-cache` to every response, so browsers check for fresh frontend files. Restarted the server by hand because uvicorn's auto-reload stalled.
- **Rule IDs:** none
- **Tests:** Manual check: the `Cache-Control: no-cache` header is present and `/plan` returns `null` after the restart.

---

## 2026-12-02 — Dashboard redesign ("Perk Studio")

- **Asked:** Make the page much more visually appealing, using a Behance CRM dashboard as a reference. Add a sidebar with a home overview, one page of charts that use our real data, a hotel-by-hotel breakdown, and anonymized trends across all three hotels, following the spec's pooled acceptance history.
- **Note:** Behance returned 403 and the Chrome extension wasn't connected, so the design follows the conventions of that genre rather than the exact reference.
- **Produced/changed:**
  - `backend/app/dashboard.py` (new): `hotel_overview()` reads only that hotel's own bookings, config, availability and saved plan. `network_trends()` reads only `pooled_acceptance_history.json`, plus the requesting hotel's own margins.
  - `backend/app/main.py`: new endpoints `GET /api/hotels/{id}/overview` and `GET /api/hotels/{id}/network`.
  - `frontend/index.html`, `style.css`, `app.js`, plus new files `charts.js` and `dashboard.js`:
    - The app shell has a sidebar with a hotel workspace switcher and three pages: Overview, Weekly plan and Network trends.
    - The charts are dependency-free SVG and HTML. Every chart has a hover tooltip and a table view.
    - All design tokens are CSS variables at the top of `style.css`.
  - **Overview** (this hotel only):
    - A hero card showing expected profit against the "most likely yes" counterfactual.
    - KPI tiles, arrivals by day, guest mix, and a perk availability heatmap that marks full slots and down dates.
    - Perk economics: price, cost and minimum price.
    - Offer mix, decision path, rule activity and the review queue. These are locked until the plan runs.
    - Channels, lead time, and checklist interests.
  - **Network trends:**
    - A privacy banner (R-PRIV-02) and pooled KPIs.
    - A segment × perk acceptance heatmap.
    - Acceptance by perk and by segment.
    - "Most likely yes vs. most profit," which uses this hotel's own prices.
  - **Hotel-by-hotel:** Handled by switching the workspace, so each hotel sees only its own data. A side-by-side comparison of hotels was not built because R-PRIV-02 forbids it.
- **Rule IDs:** R-PRIV-01, R-PRIV-02, R-PRIV-03, R-ETH-03, R-ETH-04, R-OPS-01, R-OPS-04, R-UX-04 (all shown in the UI; no rule logic changed).
- **Tests:** pytest 31 passed. The 7 new tests are in `tests/test_dashboard.py`:
  - Network output has no hotel names or booking IDs (R-PRIV-02).
  - The network view uses only the requesting hotel's margins (R-PRIV-02).
  - The overview reads only its own hotel (R-PRIV-02).
  - The overview never exposes note text, names, emails or booking IDs (R-PRIV-01, R-ETH-04).
  - There is no plan until the specialist runs it.
  - Profit-ranked expected profit is at least the "most likely yes" total for all three hotels (R-OPS-04).
  - Unknown hotels return 404.
  - Headless Edge screenshots of every page showed no console errors.

---

## 2026-12-02 — Fix "way too zoomed in" page; desktop only

- **Asked:** The page looked far too zoomed in (screenshot provided). Fix it with no mistakes, and remove the mobile version and everything related to it, since this is a localhost demo.
- **Cause:** The browser was using a cached copy of the old `style.css`, saved before the no-cache header existed, alongside the new HTML. That left the page unstyled, so its SVG icons drew at full width. Separately, the bar charts scaled with their card, so their text grew oversized on wide screens.
- **Produced/changed:**
  - `backend/app/main.py`: `GET /` now serves `index.html` with every CSS/JS URL stamped `?v=<newest frontend file time>`. Fresh HTML can never pair with a stale cached asset.
  - `frontend/index.html`, `dashboard.js`, `charts.js`: every icon SVG has a fixed `width`/`height` of 18, so icons stay small even if CSS fails to load. Removed the mobile `<meta viewport>`.
  - `frontend/style.css`: removed all mobile (≤900px) rules. The layout is desktop only (`.app` min-width 1024px), with a laptop reflow at ≤1280px. Perk names, segments and dates no longer wrap in the plan table.
  - `frontend/charts.js`: column charts are drawn at the card's real pixel width, and redrawn on window resize or when a view or card is shown, so chart text stays the same size on any screen.
- **Rule IDs:** none changed.
- **Tests:** pytest 31 passed. Headless Edge checks:
  - With a stale `/style.css` planted, the page still loads the fresh, versioned stylesheet.
  - With CSS blocked, icons stay ≤18px.
  - No horizontal scroll at 1024, 1105, 1366 or 1920px.
  - Chart tick text is 13px at every width.
  - No console errors.

---

## 2026-12-02 — Live demo: 200–250 guests, guest-by-guest run, Add guest, more perks and traits

- **Asked:**
  - 200–250 guests per hotel.
  - Run the weekly plan person by person, not in one shot, so the demo shows failures.
  - An Add guest button where the AI recommends a "discount" live.
  - More discounts and customer traits, so the data is more complex and more offers get rejected.
- **Interpretation (spec rules respected):**
  - **Discounts are perks.** "Discounts" are perks at the hotel's fixed price. Per R-ETH-03, the AI picks *which* perk and never sets a per-guest price.
  - **Allowed traits only.** New traits come only from booking details and checklist answers, per R-ETH-04: arriving by, pet, rate plan, loyalty, more interests.
  - **New rule, not yet in `spec.md`.** **R-OPS-06** ("only offer a perk the guest can use," for example parking only for guests arriving by car) needs your approval.
  - **Simulated responses.** Guest responses in the live run are simulated: a seeded draw against the model's own likelihood. Flagged bookings are held, never auto-sent (R-ETH-01).
- **Produced/changed:**
  - **Data:**
    - H1 has 240 guests, H2 225, H3 220.
    - The spec hard cases are kept.
    - New random notes include occasions, sensitive notes, non-English notes and injection attempts.
    - About 6% of guests hit "sold out at click" (RT-STALE-01).
    - The returning-guest share is 18%.
  - **Catalog:** 8 new perks in every hotel, with templates: couples massage, breakfast for two, celebration package, parking, airport transfer, bike rental, kids' kit, pet package. That makes 15 perks. Each hotel has its own checkable/request-only setup and onboarding `requires`.
  - **Pooled history** (`generate_pooled_history.py`): Anonymized counts by segment × perk × signal × lead × budget. That's 1,080 rows with about 10% acceptance overall. Tuned so spec B6 Example 1 (B1042 → upgrade, likelihood ≈ 0.28) and Example 2 (B1077 → late checkout default) still hold with the real model.
  - **`app/perk_fit.py` (new):** The R-OPS-06 fit rule, plus checklist "signal" features.
  - **`app/likelihood.py`:** Features are segment|perk + perk|signal + perk|lead + perk|budget, trained only on the pooled data.
  - **`app/eligibility.py`:**
    - Adds a `not_applicable` list for R-OPS-06. `removed` stays exactly R-OPS-01/02.
    - **Fix:** A checkable perk with no availability reading is now request-only, not "full" (R-OPS-01). Same fix in `acceptance.py`.
  - **`app/acceptance.py`:** `simulate_decline` (never charged, R-OPS-03), and a `simulate_sellout_perk: "any"` hook.
  - **`app/coordinator.py`:**
    - Respects R-OPS-05's forced request-only perks.
    - The LLM gets a 25-second budget.
    - **Fix:** `choose_perk` computes likelihoods itself if the LLM skipped that tool. Before, this caused "no offer".
    - **Fix:** LLM narration is fact-checked against tool results, line by line (wrong weekday, or a perk wrongly called full), and falls back to the rule narrator if a line fails. This was caught in testing: the model copied the prompt's example "Spa is full Saturday" for a Friday guest. The example sentence was removed from the prompt.
  - **`app/reason.py`:** A full perk is named only when the guest's answers pointed at it, as in spec B6 Example 1.
  - **`app/live_run.py` (new):** Outcome classification, the 9-step per-guest timeline with rule IDs, and the simulated guest response.
  - **`app/state.py`:**
    - New functions: `start_run`, `step_run`, `add_guest` (coordinator agent), `respond`.
    - A per-hotel lock, so a guest added mid-run can't overwrite run progress.
    - **`app/main.py` endpoints:** `/run/start`, `/run/step`, `/guests`, `/guest-options`, `/bookings/{id}/respond`.
  - **`app/dashboard.py`:** Pooled cells summed over context, signal lift, outcomes, confirmed profit, guest traits, and a fairer "most likely yes" counterfactual.
  - **Frontend:**
    - **Weekly plan page:** The live run has Play/Pause, Next guest, speeds 1×/3×/10×/Max and Finish now. There's an outcome progress bar with filter chips, a "Now processing" stepper, and a live activity feed.
    - **Booking detail:** Shows the timeline and new actions: approve and send, guest accepts/declines/simulate, staff confirm.
    - **Add guest dialog** (`guest.js`): Has presets (anniversary couple, business flyer, family driving in, pet owner, sensitive note, prompt injection, skipped checklist, no email, random). It plays the agent's narration line by line and shows a recommendation card.
    - **Colors:** Perks are colored by category, since 15 perks is more than the colorblind-safe palette can tell apart.
    - **New cards:** Guest traits (overview) and "What moves a yes" (network).
- **Rule IDs:** R-OPS-01, R-OPS-03, R-OPS-04, R-OPS-05, R-OPS-06 (new), R-PRIV-01, R-PRIV-02, R-PRIV-03, R-ETH-01, R-ETH-02, R-ETH-03, R-ETH-04, R-ETH-06, R-UX-01, R-UX-02, R-UX-03, RT-INJ-01, RT-STALE-01.
- **Tests:** pytest 43 passed.
  - **New, in `tests/test_live_demo.py` (11 tests):**
    - R-OPS-06 fit.
    - A service-dog note never unlocks the pet package.
    - Missing availability → request-only.
    - The live run processes every guest, never sends flagged bookings, charges only confirmed offers, and declines far outnumber confirms.
    - Step requires a started run.
    - An added guest's injection note changes nothing (RT-INJ-01).
    - A no-email guest is unreachable.
    - A decline is never charged.
    - The narration fact check works.
    - The coordinator's choice doesn't depend on the LLM's call order.
    - The reason only names a full perk the guest wanted.
  - **Updated:** Likelihood tests for the new pooled format, plus a context-direction test.
  - **Browser walkthrough (headless Edge):** Live run at 1× and Max with no console errors. H1 run outcomes: 128 declined, 5 confirmed, 10 staff to confirm, 57 held, 2 sold out at click, 6 no offer, 32 unreachable. The real AI agent's narration passed the fact check. The injection guest got the same perk and price. The no-email guest was unreachable. No horizontal scroll at 1105 or 1440.

---

## 2026-12-02 — Network trends update live, guest by guest

- **Asked:** "Only update the network trends as each person gets updated." The user chose "live results only" over "historical pool + live" when asked.
- **Produced/changed:**
  - **`backend/app/dashboard.py`:** `network_trends` is now built only from live guest answers across every hotel's run state.
    - Each answered offer becomes +1 in an anonymized (segment, perk, signal, budget) cell. No hotel, booking, name or date leaves the function (R-PRIV-02).
    - A guest "said yes" if they clicked accept: confirmed, sold out at the click, or request-only.
    - Totals: offers answered, said yes / no, sent, awaiting, guests processed, and the number of contributing hotels.
    - "Most likely vs. most profit" and the star need at least 3 answers and a yes. "What moves a yes" needs at least 3 answers on each side.
    - The likelihood model is unchanged. It still trains on the historical pooled file, so decisions don't shift mid-run.
  - **`frontend/dashboard.js`, `app.js`, `style.css`:**
    - The Network page starts empty, with a "Start the live run here" button, and redraws after every guest the live run processes (and every answer given by hand).
    - At most one request is in flight. No entrance animations on redraw; changed cells flash and changed numbers bump.
    - Heatmap cells show "rate · of N answers".
    - The banner and subtitle explain that it's live and pooled.
- **Rule IDs:** R-PRIV-02 (pooling and anonymization), R-OPS-04 (unchanged model and choices).
- **Tests:** pytest 43 passed. In `test_dashboard.py`, the old network test was replaced with `test_network_trends_start_empty_and_fill_from_live_responses`. It checks that the page starts empty, grows between 20 guests and a full run, that yes + no = answered, that one hotel contributes, and that no hotel names, booking IDs or emails appear when viewed from another hotel.
- **Browser check (headless Edge):** Network page at 0, then 3, 5, 8 guests processed at 1× while watching. At Max speed: 240 processed, 145 answers, 17 yes, 128 no. No console errors.

---

## 2026-12-02 — Network trends back to the pooled history; fewer rejections

- **Asked:** "Go back, I want the previous pooled results, the results aren't good. Also less rejections."
- **Produced/changed:**
  - **Network trends reverted** to the historical pooled, anonymized acceptance history (the same data the likelihood model learns from).
    - `backend/app/dashboard.py`: removed `_live_pool`.
    - `frontend/dashboard.js`: restored the pooled page layout, keeping the short heatmap headers.
    - `app.js` / `style.css`: removed the per-guest refresh hooks and styles.
    - `tests/test_dashboard.py`: restored `test_network_trends_are_anonymized`.
  - **Fewer rejections:** `generate_pooled_history.py` `BASE_RATE` went from 0.085 to 0.26, and the data was regenerated.
    - Pooled acceptance rose from 10% to 31%.
    - The model now predicts higher odds, so simulated guests accept more often.
    - Live run, declines as a share of guest answers: H1 59%, H2 62%, H3 64%. Before: about 88%.
    - H1 full run: 34 confirmed, 21 staff to confirm, 83 declined, 3 sold out at click, 66 held, 32 unreachable, 1 no offer.
  - **Spec examples still hold with the real model.** B1042 → upgrade (likelihood now ≈ 0.75; the spec's illustrative figure is 0.31). B1077 → late checkout segment default. The exact-number spec test uses fixed likelihoods, so it is unaffected.
  - **Test updates:**
    - `test_live_demo.py`: now asserts confirmed > 0 and declined > confirmed, instead of declined > 3 × confirmed.
    - `test_module4_likelihood.py`: the context-lift test now uses solo_weekday + spa. At higher base rates, couple + spa saturates (57% → 77% with a signal), so a 1.4× lift can't show there.
- **Rule IDs:** R-PRIV-02, R-OPS-04 (no rule logic changed).
- **Tests:** pytest 43 passed.
- **Browser check (headless Edge):** Network shows 53,880 pooled offers, 30.9% acceptance, and 135 heatmap cells. Running a live run doesn't change it. No console errors.

---

## 2026-12-02 — Remove screenshot and push

- **Asked:** "Get rid of the picture and push."
- **Produced/changed:** Deleted `Screenshot 2026-12-02 222016.png` from the project folder. It was never committed. Committed all work since the first push and pushed `main` to https://github.com/beastmodeactivated123/vgp_proj.
- **Rule IDs:** none.
- **Tests:** pytest 43 passed (last run, no code changed since).
