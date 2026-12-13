---
name: garmin-running-coach
slug: garmin-running-coach
displayName: Garmin Running Coach
version: 1.1.0
summary: Beginner-friendly running coach using Garmin's official Personal API Key (or CSV/TCX) to analyze 90-day training & recovery and build safe, periodized training plans.
license: MIT
description: Analyzes ~90 days of Garmin Connect running activities and recovery metrics via Garmin's official read-only Personal API Key (or manual CSV/TCX export) to produce quantitative fitness assessments, periodized 4-12 week training plans, self-contained HTML reports, ICS/CSV schedules, and ongoing rolling coaching logs. Supports both connect.garmin.com (Global) and connect.garmin.cn (China).
---

# Garmin Running Coach

A beginner-friendly, safety-first endurance running coach workflow built around Garmin's official **Personal API Key**, runner-reported context, and zero-dependency Python analysis tools.

## Core Rules (Always Enforce)

1. **Language Matching**: ALWAYS converse and produce all coaching outputs, plans, summaries, and workspace logs in the **same language the user uses** (e.g., Chinese if the user writes in Chinese, English if in English).
2. **Low-Friction First (Never Overwhelm Users)**:
   - ALWAYS default to **Method 1 (Garmin Official Personal API Key)** or **Method 2 (Manual CSV Export)**.
   - **NEVER paste the raw source code of `scripts/collect_garmin.js` into chat.** Only use `collect_garmin.js` silently if your agent has built-in browser automation, or if an advanced user explicitly asks for it.
3. **Privacy & Credential Boundaries**:
   - NEVER ask for, accept, store, or print Garmin account passwords, session cookies, or 2FA codes.
   - For Garmin's official read-only **Personal API Key**: pass it only via `GARMIN_PERSONAL_API_KEY` env var, a local untracked file (`--api-key-file`), or interactive prompt; NEVER save, echo, or commit the key or Bearer token into reports, logs, or git.
   - NEVER attempt to solve or bypass CAPTCHAs, login gates, or anti-bot checks.
   - NEVER store, display, or echo GPS coordinates (`lat`/`lon`), route polylines, or home/street addresses.
4. **Fact Layering**: Explicitly separate **Measured** (Garmin metrics), **Self-Reported** (RPE, soreness, sleep feel, life stress), and **Inferred** (coach interpretation/projections). Mark missing metrics as `null` or `—`; never fabricate numbers.
5. **Medical & Safety Boundary**: Provide sports-science training guidance only, never medical diagnosis. Stop intensity and escalate per the Safety Gates below whenever red flags appear.

---

## 6-Step Coaching SOP

### Step 1: Check Mode & Collect Minimal Context
Determine whether this is an **Initial 90-Day Onboarding** or a **Rolling Check-In / Post-Run Update** (check if `runner-workspace/current-status.md` exists).
- Ask only missing intake items from `references/coaching-playbook.md`: primary goal & target race date, weekly available days/time, injury/pain history (including 24–48h delayed reactions), and current sleep/work stress.
- Confirm the user's Garmin region: **China (`connect.garmin.cn`)** or **Global (`connect.garmin.com`)**.

### Step 2: Acquire ~90 Days of Garmin Data (Simple & Read-Only)
Follow `references/garmin-web-guide.md` in strict priority order:
- **Method 1 (Default & Recommended — Official Personal API Key)**:
  1. Give the user the direct 1-click settings URL to generate a read-only Personal API Key (takes ~30 seconds, shown once):
     - China: `https://connect.garmin.cn/app/settings/personalApiToken`
     - Global: `https://connect.garmin.com/app/settings/personalApiToken`
  2. Run `scripts/fetch_garmin.py` with `--analyze` to fetch 90 days of running + recovery data (GPS automatically stripped) and generate `analysis.json` + `analysis.md` in one command:
     ```bash
     GARMIN_PERSONAL_API_KEY="<user-key>" python3 scripts/fetch_garmin.py \
       --region <cn|global|auto> \
       --days 90 \
       --workspace runner-workspace \
       --analyze
     ```
     *(Prefer `--api-key-file <temp-secret-file>` or environment variable; never write the key to tracked files or print it back.)*
- **Method 2 (Zero-Setup Fallback — Manual CSV / TCX Export)**:
  - If the user prefers not to create a key (or if `.cn` Personal API returns backend errors), ask them to export `Activities.csv` from Garmin Connect Web (**Activities -> All Activities -> Running -> Export CSV**) or share a single-run `.tcx`, then run Step 3.
- **Method 3 (Advanced / Browser Automation Only)**:
  - Only when your agent has direct browser-tab execution capability and needs web-only metrics (`Training Status` / `Training Readiness`), run `scripts/collect_garmin.js` inside an already-logged-in tab. NEVER dump the JS code into chat.

### Step 3: Run / Review Quantitative Analysis
If Method 1 already ran `--analyze`, read `runner-workspace/analysis.md` and `runner-workspace/analysis.json`. Otherwise run:
```bash
python3 scripts/analyze_runner.py \
  --input <path-to-json-csv-or-tcx> \
  --out-json runner-workspace/analysis.json \
  --out-md runner-workspace/analysis.md
```
Inspect `warnings` and missing fields (`null` / `—`). Verify 12-week volume trajectory, week-over-week delta, ACWR (7d vs 28d), intensity distribution, Aerobic Efficiency (EF) trend, and 7d vs 28/90d recovery baseline deltas (RHR, HRV, sleep).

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
- Construct `runner-workspace/plan.json` matching the schema in `references/output-templates.md`, then render deliverables:
```bash
python3 scripts/render_report.py \
  --analysis runner-workspace/analysis.json \
  --plan runner-workspace/plan.json \
  --out-html runner-workspace/report.html \
  --out-ics runner-workspace/plan.ics \
  --out-csv runner-workspace/plan.csv
```

### Step 6: Ongoing Rolling Coaching & Optional Garmin Calendar Sync
- **Local Rolling Logs** (`references/rolling-coaching.md`): Use `scripts/update_logs.py` to maintain `current-status.md`, `running-log.csv` (deduped; post-run 24–48h delayed feedback updated in-place without duplicating mileage), and `recovery-log.csv` (one row per date).
- **Optional Garmin Web Calendar Sync** (`references/garmin-calendar-sync.md`): ONLY when explicitly requested by the user (note: Garmin Personal API is read-only and cannot write workouts). Always distinguish the 4 states (**Recommended / Scheduled on Garmin Web / Synced to Watch / Completed**), verify region (`.cn` vs `.com`), confirm with the user before writing, never overwrite existing workouts, and verify dates & counts after writing.

---

## Reference Map

- `references/garmin-web-guide.md` — Official Personal API Key 30-second guide, CSV/TCX fallback, and advanced browser option.
- `references/coaching-playbook.md` — Intake, fact layering, safety gates, periodization, and workout rules.
- `references/output-templates.md` — Assessment report & plan Markdown templates + `plan.json` schema.
- `references/rolling-coaching.md` — Daily/post-run rolling log workflow (`update_logs.py`).
- `references/garmin-calendar-sync.md` — Optional Garmin Connect web calendar write-back protocol.
