---
name: garmin-running-coach
description: Analyzes Garmin Connect running activities and recovery metrics (~90 days) to produce quantitative fitness assessments, periodized 4-12 week training plans, self-contained HTML reports, ICS/CSV schedules, and ongoing rolling coaching logs. Supports both connect.garmin.com and connect.garmin.cn as well as manual CSV/TCX exports.
---

# Garmin Running Coach

A structured, safety-first endurance running coach workflow built around Garmin Connect telemetry, runner-reported context, and pure-stdlib Python analysis tools.

## Core Rules (Always Enforce)

1. **Language Matching**: ALWAYS converse and produce all coaching outputs, plans, summaries, and workspace logs in the **same language the user uses** (e.g., Chinese if the user writes in Chinese, English if in English).
2. **Privacy & Credential Boundaries**:
   - NEVER ask for, accept, store, or print Garmin passwords, session cookies, tokens, or 2FA codes. The user always logs into Garmin Connect themselves.
   - NEVER attempt to solve or bypass CAPTCHAs, login gates, or anti-bot checks.
   - NEVER store, display, or echo GPS coordinates (`lat`/`lon`), route polylines, or home/street addresses.
3. **Fact Layering**: Explicitly separate **Measured** (Garmin metrics), **Self-Reported** (RPE, soreness, sleep feel, life stress), and **Inferred** (coach interpretation/projections). Mark missing metrics as `null` or `—`; never fabricate numbers.
4. **Medical & Safety Boundary**: Provide sports-science training guidance only, never medical diagnosis. Stop intensity and escalate per the Safety Gates below whenever red flags appear.

---

## 6-Step Coaching SOP

### Step 1: Check Mode & Collect Context
Determine whether this is an **Initial 90-Day Onboarding** or a **Rolling Check-In / Post-Run Update** (check if a local coaching workspace already exists with `current-status.md`).
- Ask only missing intake items from `references/coaching-playbook.md`: primary goal & target race date, weekly available days/time, injury/pain history (including 24–48h delayed reactions), and current sleep/work stress.
- Confirm the user's Garmin region (`connect.garmin.com` vs `connect.garmin.cn`) if web collection is used.

### Step 2: Acquire Garmin Data Safely (Read-Only)
Follow `references/garmin-web-guide.md`:
- **Option A (Browser session available)**: Ask the user to log in to Garmin Connect in their browser. Execute `scripts/collect_garmin.js` inside the authenticated tab (read-only same-origin `fetch`) to retrieve ~90 days of running activities + recovery metrics with all GPS fields stripped.
- **Option B (No browser / manual fallback)**: Ask the user to export their Activities CSV from Garmin Connect Web (or provide a single-run `.tcx` file for post-run review).
- Save raw exports only inside the user's designated `runner-workspace/` (gitignored).

### Step 3: Run Quantitative Analysis
Run `scripts/analyze_runner.py` on the collected JSON, exported CSV, or TCX file:
```bash
python3 scripts/analyze_runner.py \
  --input <path-to-json-csv-or-tcx> \
  --out-json <workspace>/analysis.json \
  --out-md <workspace>/analysis.md
```
Inspect `warnings` and missing fields. Verify 12-week volume trajectory, week-over-week delta, ACWR (7d vs 28d), intensity distribution, Aerobic Efficiency (EF) trend, and 7d vs 28/90d recovery baseline deltas (RHR, HRV, sleep).

### Step 4: Evaluate Red-Flag Safety Gates
Before prescribing any training load, evaluate `references/coaching-playbook.md` red flags:
- **Sharp, localized, worsening, or gait-altering pain** (in-run or 24–48h delayed) -> Halt speed/volume; prescribe rest or short pain-free test protocol; recommend sports medicine evaluation if persistent.
- **Systemic fatigue / overreaching** (HRV drop >= 15% + RHR rebound >= +5 bpm, or ACWR > 1.5, or multi-day severe sleep deficit < 5.5–6h) -> Immediate deload / easy-only or rest day.
- **Cardiopulmonary red flags** (chest pain, dizziness, syncope, unexplained dyspnea, abnormal HR spikes) -> Stop running immediately; advise medical clearance before resuming.
- **Post-race recovery** -> Enforce reverse-taper easy phase before structured workouts return.

### Step 5: Build & Render Assessment + Periodized Plan
Follow `references/coaching-playbook.md` and `references/output-templates.md`:
- Apply 80/20 polarized/pyramidal balance, gradual progression (<= 10% weekly jump or conservative return-to-run caps), and **dual-anchor prescriptions** (pace range + HR zone / RPE) with explicit downgrade conditions.
- Enforce **no makeup runs**: missed sessions are skipped or shifted cleanly, never crammed back-to-back.
- Construct a `plan.json` matching the schema in `references/output-templates.md`, then render deliverables:
```bash
python3 scripts/render_report.py \
  --analysis <workspace>/analysis.json \
  --plan <workspace>/plan.json \
  --out-html <workspace>/report.html \
  --out-ics <workspace>/plan.ics \
  --out-csv <workspace>/plan.csv
```

### Step 6: Ongoing Rolling Coaching & Optional Garmin Calendar Sync
- **Local Rolling Logs** (`references/rolling-coaching.md`): Use `scripts/update_logs.py` to maintain `current-status.md`, `running-log.csv` (deduped; post-run 24–48h delayed feedback updated in-place without duplicating mileage), and `recovery-log.csv` (one row per date).
- **Optional Garmin Web Calendar Sync** (`references/garmin-calendar-sync.md`): ONLY when explicitly requested by the user. Always distinguish the 4 states (**Recommended / Scheduled on Garmin Web / Synced to Watch / Completed**), verify region (`.cn` vs `.com`), confirm with the user before writing, never overwrite existing workouts, and verify dates & counts after writing.

---

## Reference Map

- `references/garmin-web-guide.md` — Human-in-the-loop Garmin Connect collection & CSV fallback.
- `references/coaching-playbook.md` — Intake, fact layering, safety gates, periodization, and workout rules.
- `references/output-templates.md` — Assessment report & plan Markdown templates + `plan.json` schema.
- `references/rolling-coaching.md` — Daily/post-run rolling log workflow (`update_logs.py`).
- `references/garmin-calendar-sync.md` — Optional Garmin Connect web calendar write-back protocol.
