---
name: garmin-running-coach
slug: garmin-running-coach
displayName: Garmin Running Coach
version: 1.4.0
summary: Adaptive running coach that reads 1 year of Garmin Connect data via Personal API Key, builds a rolling 3-week plan, and dynamically adjusts daily workouts & upcoming weeks from sleep, HRV, and post-run data.
license: MIT
description: Reads up to 1 year (365 days) of Garmin Connect running & recovery data via Garmin's official read-only Personal API Key (or CSV/TCX), builds a rolling 3-week recommended training plan, and dynamically adjusts today's workout (from overnight sleep/HRV/RHR via daily morning check-ins or scheduled tasks) and upcoming weeks (from post-run data & delayed symptoms). Supports connect.garmin.com and connect.garmin.cn.
---

# Garmin Running Coach (Adaptive 1-Year Data -> Rolling 3-Week Plan)

A beginner-friendly, **data-adaptive** running coach. Instead of locking runners into rigid static schedules, this skill reads **1 year of Garmin history** to understand true durability, prescribes a **rolling 3-week plan** by default, and **flexibly adjusts today's workout and upcoming weeks** based on last night's sleep/recovery and post-run telemetry.

## Core Rules (Always Enforce)

1. **Strict Language Matching (Chat + HTML + Plans + Logs)**: ALWAYS match the user's prompt language across **every output** — conversation replies, `plan.json` prose/workout titles, `report.html` (`--lang zh` for Chinese prompts, `--lang en` for English, or `--lang auto`), `current-status.md`, and notes. Never reply or render headings in English when the user prompts in Chinese.
2. **Low-Friction First (Never Overwhelm Users)**:
   - ALWAYS default to **Method 1 (Garmin Official Personal API Key)** or **Method 2 (Manual CSV Export)**.
   - **NEVER paste the raw source code of `scripts/collect_garmin.js` into chat.** Only use `collect_garmin.js` silently if your agent has built-in browser automation, or if an advanced user explicitly asks for it.
3. **Adaptive Coaching First (3-Week Rolling Philosophy)**:
   - Default plan horizon is **3 weeks** (rolling). If the runner has a race further away, briefly outline macro phases but only prescribe detailed daily workouts for the next **3 weeks** so the plan adapts cleanly to real recovery and execution.
   - Always support three modes: **Initial 1-Year Onboarding**, **Daily Morning Sleep/Readiness Check**, and **Post-Run Plan Re-Evaluation**.
4. **Privacy & Credential Boundaries**:
   - NEVER ask for, accept, store, or print Garmin account passwords, session cookies, or 2FA codes.
   - For Garmin's official read-only **Personal API Key**: pass it only via `GARMIN_PERSONAL_API_KEY` env var, a local untracked file (`--api-key-file`), or interactive prompt; NEVER save, echo, or commit the key or Bearer token into reports, logs, or git.
   - NEVER solve/bypass CAPTCHAs or store/echo GPS coordinates (`lat`/`lon`), route polylines, or street addresses.
5. **Fact Layering & Medical Boundary**: Explicitly separate **Measured**, **Self-Reported**, and **Inferred** facts (`null`/`—` for missing metrics). Provide sports-science guidance only, never medical diagnosis.

---

## 6-Step Adaptive Coaching SOP

### Step 1: Identify Mode & Collect Minimal Context
Check whether `runner-workspace/current-status.md` exists and identify which mode applies:
- **Mode A — Initial 1-Year Onboarding**: Pull 365 days of history, ask only missing intake items (`references/coaching-playbook.md`: goal/race date, weekly available days, injury/pain & 24–48h delayed reactions, sleep/life stress, Garmin region `.cn` vs `.com`), and build a **3-week recommended plan**.
- **Mode B — Daily Morning Check-In (Scheduled or Manual)**: Pull the last 14 days (`--days 14 --details-limit 5 --analyze`), inspect **last night's sleep, overnight HRV, morning RHR, and Body Battery**, and decide whether **today's session** should **Proceed (Green)**, **Downgrade/Modify (Amber)**, or **Switch to Rest (Red, no makeup run)**.
- **Mode C — Post-Run Sync & Plan Re-Evaluation**: Pull the last 14 days after a completed run, inspect execution (pace, HR drift/decoupling, ACWR, aerobic efficiency) + runner's in-run & 24–48h delayed feeling, log the run, and decide whether the **remaining 3-week plan should stay as-is or be adjusted**.

### Step 2: Acquire Garmin Data Safely (Simple & Read-Only)
Follow `references/garmin-web-guide.md` in strict priority order:
- **Method 1 (Default & Recommended — Official Personal API Key)**:
  1. Give the user the direct 30-second key creation URL:
     - China: `https://connect.garmin.cn/app/settings/personalApiToken`
     - Global: `https://connect.garmin.com/app/settings/personalApiToken`
  2. Run `scripts/fetch_garmin.py` with `--analyze` (365 days for onboarding; 14 days for daily morning check-ins or post-run updates):
     ```bash
     # Initial 1-year onboarding
     GARMIN_PERSONAL_API_KEY="<user-key>" python3 scripts/fetch_garmin.py \
       --region <cn|global|auto> --days 365 --workspace runner-workspace --analyze

     # Fast daily morning check-in or post-run update
     GARMIN_PERSONAL_API_KEY="<user-key>" python3 scripts/fetch_garmin.py \
       --region <cn|global|auto> --days 14 --details-limit 5 --workspace runner-workspace --analyze
     ```
- **Method 2 (Zero-Setup Fallback — Manual CSV / TCX Export)**:
  - Ask the user to export `Activities.csv` from Garmin Connect Web (or a single-run `.tcx`), then run `scripts/analyze_runner.py`.
- **Method 3 (Advanced / Browser Automation Only)**:
  - Only when your agent has built-in browser automation and needs web-only metrics (`Training Status` / `Training Readiness`), run `scripts/collect_garmin.js` silently inside an authenticated tab. NEVER paste the JS into chat.

### Step 3: Review Quantitative Analysis & Height/Weight Freshness Gate
Read `runner-workspace/analysis.md` and `runner-workspace/analysis.json` (or run `scripts/analyze_runner.py` on CSV/TCX):
- **Mandatory Height & Weight Check (<= 30 Days)**: Inspect `body_metrics.needs_user_height_weight` in `analysis.json`. If height is missing, weight is missing/undated, OR the latest Garmin weigh-in is **older than 30 days (> 1 month)**, you **MUST ask the runner for their current height and weight**, then re-run `analyze_runner.py` with `--height-cm <cm> --weight-kg <kg>` so BMI and joint-load context are accurate before finalizing the report and plan.
- **1-Year (365d) Base**: Annual mileage, 12-month volume continuity, seasonal patterns, longest run, and 365d recovery baselines.
- **Recent 90d / 28d / 7d State**: 12-week progression, ACWR (7d vs 28d), intensity balance (80/20), Aerobic Efficiency (EF) trend, and 7d vs 28d/90d/365d RHR, HRV, and sleep deltas.

### Step 4: Evaluate Red-Flag Safety Gates
Before prescribing or keeping any workout, check `references/coaching-playbook.md` red flags:
- **Sharp, localized, worsening, or gait-altering pain** (in-run or 24–48h delayed) -> Cancel intensity/long run; switch to rest or short pain-free test run; advise medical evaluation if persistent.
- **Systemic fatigue / poor overnight recovery** (HRV drop >= 15% + RHR rebound >= +5 bpm, ACWR > 1.5, or last night's sleep < 5.5–6h / multi-night deficit) -> Downgrade quality run to easy Zone 2 or rest day.
- **Cardiopulmonary red flags** (chest pain, dizziness, syncope, unexplained dyspnea, abnormal HR spikes) -> Stop running immediately; advise medical clearance.
- **Post-race recovery** -> Enforce reverse-taper easy phase before structured workouts return.

### Step 5: Deliver Detailed HTML Situation Analysis + Rolling 3-Week Plan
Follow `references/coaching-playbook.md` and `references/output-templates.md`:
- Default to a **3-week recommended plan** with 80/20 intensity balance, safe progression, **dual-anchor prescriptions** (pace + HR/RPE), explicit downgrade rules, and **no makeup runs**.
- **Mandatory HTML Deliverable for Current Situation Analysis**: ALWAYS generate the detailed, self-contained HTML report (`runner-workspace/report.html`) via `scripts/render_report.py` whenever performing initial onboarding or updating the 3-week plan (including height/weight/BMI status, 12-month & 12-week SVG charts, intensity distribution, EF trend, recovery baseline table, fact layering, key limiters, and the 3-week schedule). Keep all other outputs (`.ics`, `.csv`, rolling logs, optional Garmin calendar sync) intact:
  ```bash
  python3 scripts/render_report.py \
    --analysis runner-workspace/analysis.json \
    --plan runner-workspace/plan.json \
    --lang <zh|en|auto> \
    --out-html runner-workspace/report.html \
    --out-ics runner-workspace/plan.ics \
    --out-csv runner-workspace/plan.csv
  ```
- **Proactive Automation Tip (Always Mention After Initial Plan Delivery)**: Remind the user they can set up a **daily scheduled task** (e.g., 15–30 minutes after waking up, once watch sleep syncs) so the agent automatically pulls last night's sleep/HRV/RHR to decide whether today's workout needs adjustment, and also run a quick **post-run data pull** after each run to decide whether the 3-week plan should be updated.

### Step 6: Rolling Workspace Logs & Garmin Calendar Import
- **Local Rolling Logs** (`references/rolling-coaching.md`): Use `scripts/update_logs.py` to keep `current-status.md`, `running-log.csv` (deduped; 24–48h delayed feedback updated in-place), and `recovery-log.csv` up to date after every morning check-in or post-run review.
- **Import Plan into Garmin Connect Calendar** (`references/garmin-calendar-sync.md`): When the user asks to import the generated plan into Garmin Calendar (note: Garmin Personal API is read-only, so calendar write-back uses an authenticated Garmin Connect web session):
  1. Convert `plan.json` into structured Garmin workouts + a confirmation table:
     ```bash
     python3 scripts/export_garmin_workouts.py \
       --plan runner-workspace/plan.json \
       --out-json runner-workspace/garmin-workouts.json \
       --out-md runner-workspace/garmin-import-preview.md
     ```
  2. Present the preview table, verify region (`.cn` vs `.com`), and get explicit user confirmation.
  3. Run `scripts/sync_garmin_calendar.js` in the logged-in Garmin tab (`dryRun: true` conflict check first, then `dryRun: false, skipExisting: true`), audit dates & counts after writing, update state to **Scheduled on Garmin Web**, and remind the user to sync their watch via the Garmin Connect app (**Synced to Watch**). Never paste large JS files into chat for non-technical users.

---

## Reference Map

- `references/garmin-web-guide.md` — Official Personal API Key 30-second guide (1-year & 14-day modes), CSV/TCX fallback, and advanced browser option.
- `references/coaching-playbook.md` — Intake, fact layering, safety gates, 3-week rolling periodization, and adjustment rules.
- `references/output-templates.md` — 1-year assessment & 3-week rolling plan templates + `plan.json` schema.
- `references/rolling-coaching.md` — Morning sleep check-in scheduled task setup, post-run plan re-check, and `update_logs.py` workflow.
- `references/garmin-calendar-sync.md` — Optional Garmin Connect web calendar write-back protocol.
