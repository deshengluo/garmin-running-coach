# Garmin Running Coach Skill

[中文说明 (README_CN.md)](./README_CN.md)

An open-source [Agent Skills](https://agentskills.io) package that turns your AI coding/assistant agent (Antigravity, Claude Code, Codex, WorkBuddy, etc.) into an **adaptive, safety-first Garmin Connect Running Coach**.

Unlike static 16-week PDF templates, **the core strength of this skill is flexible, data-driven plan adaptation**: it reads **1 year (365 days)** of your Garmin history to understand your real aerobic base, prescribes a **rolling 3-week recommended plan** by default, and continuously adjusts **today's session** (from last night's sleep/HRV/RHR via a daily morning scheduled task) and **upcoming weeks** (from freshly synced post-run telemetry) — **with zero external Python dependencies and zero GPS/credential leakage**.

---

## What Makes This Skill Special: Flexible Data-Driven Adaptation

- **1-Year Baseline -> Rolling 3-Week Plan**: Analyzes up to **365 days** of running history (12-month continuity, seasonal trends, longest run, 365d/90d/28d recovery baselines) and defaults to a **3-week recommended schedule** rather than locking you into rigid far-future workouts.
- **Daily Morning Readiness Check (Ideal as a Scheduled Task)**: Set up a daily scheduled task 15–30 minutes after waking up (once your watch syncs last night's sleep). The agent pulls the latest 14 days of Garmin data, evaluates **last night's sleep, overnight HRV, and morning resting HR**, and tells you clearly whether today's session should **Proceed (Green)**, **Downgrade to Easy / Shorter (Amber)**, or **Switch to Rest with No Makeup Run (Red)**.
- **Post-Run Sync -> Dynamic 3-Week Plan Updates**: After every run, pull freshly synced data to check pace/HR decoupling, ACWR, and 24–48h delayed soreness — deciding automatically whether the **remaining 3-week plan** stays on track, progresses smoothly, or shifts into a recovery/cutback week.

---

## Features

- **Official Garmin Personal API Collector (`fetch_garmin.py`) — Recommended & Beginner-Friendly**: Uses Garmin's official read-only **Personal API Key** (`connect.garmin.com` / `connect.garmin.cn`, no DevTools or password needed). Pulls up to **1 year (365 days)** for onboarding — or a fast **14-day** slice for daily morning check-ins and post-run reviews — auto-exchanges the key for a 24h Bearer token, chunks recovery queries into 28-day spans (activities, RHR, HRV, sleep, body battery, stress, VO2 max), strips all GPS/location fields, and optionally runs quantitative analysis in one command (`--analyze`).
- **Pure-Stdlib Training & Recovery Analyzer (`analyze_runner.py`)**: Parses `fetch_garmin.py` / `collect_garmin.js` JSON, Garmin Connect exported Activities CSV (English and Chinese headers), or single-run TCX files (also GPS-stripped). Computes **1-year (12-month)** and **90-day (12-week)** volume trends, week-over-week delta, ACWR (7d vs 28d), intensity distribution, Aerobic Efficiency (EF) trend, and 7d vs 28d/90d/365d recovery baselines.
- **Automatic Height & Weight Freshness Check (<= 30 Days)**: Reads Garmin profile height and weigh-in history (`/userprofile-service/userprofile/settings` & `/weight-service/weight/range/...`). If height/weight is missing or the latest weigh-in is **older than 30 days (1 month)**, the skill automatically prompts the runner to enter current height & weight to compute accurate BMI and joint-load guidance.
- **Detailed Single-File HTML Situation Analysis (`report.html`)**: Produces a comprehensive, self-contained HTML report (zero CDN, print-friendly) covering current body metrics/BMI, 1-year (12-month) & 12-week SVG volume charts, 80/20 intensity distribution, Aerobic Efficiency trend, full 7d/28d/90d/365d recovery baseline tables, fact layering, safety flags, and the 3-week schedule — while keeping `.ics` calendar, `.csv` schedule, and rolling coaching workspace outputs unchanged.
- **Garmin Connect Calendar Import (`export_garmin_workouts.py` + `sync_garmin_calendar.js`)**: Converts your generated 3-week plan (`plan.json`) into structured Garmin running workouts (warmup/main/cooldown steps with HR or pace targets) and safely imports them into your Garmin Connect Calendar (`.com` or `.cn`) with mandatory user confirmation, conflict-safe pre-flight dry-run (never overwrites existing workouts), and post-write date/count audit.
- **Rolling Coaching Workspace (`update_logs.py`)**: Maintains local `current-status.md`, `running-log.csv` (deduplicated, with in-place 24–48h delayed feedback updates so mileage is never double-counted), and `recovery-log.csv` (one row per date).
- **Safety-First Coaching Playbook**: Enforces measured vs. self-reported vs. inferred fact layering, red-flag safety gates (sharp/localized pain, HRV drop + RHR rebound, severe sleep deficit, abnormal HR/symptoms), dual-anchor prescriptions (pace + HR/RPE), and no-makeup-run downgrade rules.
- **Advanced Browser Fallback (`collect_garmin.js`)**: Optional read-only browser script kept for agents with built-in browser automation or users wanting extra web-only metrics (`Training Status` / `Training Readiness`).

---

## Installation

Choose either **Script Installation** (fastest via terminal) or **AI Prompt Installation** (copy-paste into your AI agent).

### Method 1: Script Installation

#### Option A: One-line remote install script (macOS / Linux)

Run inside your target project directory — by default this installs into the **current project's skills directory** for Antigravity, Claude Code, Codex, and WorkBuddy:

```bash
curl -fsSL https://raw.githubusercontent.com/deshengluo/garmin-running-coach/main/install.sh | bash -s -- --repo deshengluo/garmin-running-coach
```

Or specify a single agent or global scope:

```bash
# Install into the current project for a specific agent (antigravity | claude | codex | workbuddy | all)
curl -fsSL https://raw.githubusercontent.com/deshengluo/garmin-running-coach/main/install.sh | bash -s -- --repo deshengluo/garmin-running-coach --target antigravity

# Optional: install globally across all projects
curl -fsSL https://raw.githubusercontent.com/deshengluo/garmin-running-coach/main/install.sh | bash -s -- --repo deshengluo/garmin-running-coach --scope global
```

#### Option B: Local clone + `./install.sh` (or `npx skills`)

```bash
git clone https://github.com/deshengluo/garmin-running-coach.git
./garmin-running-coach/install.sh --project-dir /path/to/your-project
```

If you already use the universal Agent Skills CLI:

```bash
npx skills add deshengluo/garmin-running-coach
```

#### Target paths installed by `install.sh`

- **Antigravity**: `<project>/.agents/skills/garmin-running-coach` (default) or `~/.gemini/config/skills/garmin-running-coach` (`--scope global`)
- **Claude Code**: `<project>/.claude/skills/garmin-running-coach` (default) or `~/.claude/skills/garmin-running-coach` (`--scope global`)
- **Codex**: `<project>/.codex/skills/garmin-running-coach` (default) or `~/.codex/skills/garmin-running-coach` (`--scope global`)
- **WorkBuddy**: `<project>/.workbuddy/skills/garmin-running-coach` (default) or `~/.workbuddy/skills/garmin-running-coach` (`--scope global`)

### Method 2: Install via AI Prompt

Copy and send the prompt below directly to your AI agent (Antigravity, Claude Code, Codex, WorkBuddy, etc.):

```text
Please install the `garmin-running-coach` skill from https://github.com/deshengluo/garmin-running-coach into the current project's skills directory by default (or global only if I explicitly ask):
1. Fetch the repository (or run its `install.sh` script) and copy `skills/garmin-running-coach` to the current project's skills path (e.g., `.agents/skills/garmin-running-coach`, `.claude/skills/garmin-running-coach`, `.codex/skills/garmin-running-coach`, or `.workbuddy/skills/garmin-running-coach`).
2. Verify that `SKILL.md`, `scripts/fetch_garmin.py`, and `scripts/analyze_runner.py` exist and run `python3 <installed-path>/scripts/analyze_runner.py --help` to confirm Python 3 works without external dependencies.
3. Do NOT ask for my Garmin password or touch any existing personal files. Report the installed path and let me know when the skill is ready to use.
```

---

## Quick Start

1. **Create a read-only Garmin Personal API Key (~30 seconds)**:
   - Open [Global Personal API Key Settings](https://connect.garmin.com/app/settings/personalApiToken) or [China Personal API Key Settings](https://connect.garmin.cn/app/settings/personalApiToken).
   - Click **Create Key**, choose an expiration period, and copy the key (shown once).
2. **Fetch & analyze 1 year (365 days) of data in one command** (for onboarding; use `--days 14` for fast daily check-ins or post-run updates):
   ```bash
   export GARMIN_PERSONAL_API_KEY="paste-your-key-here"

   # Initial 1-year onboarding -> build your rolling 3-week recommended plan
   python3 skills/garmin-running-coach/scripts/fetch_garmin.py \
     --region auto \
     --days 365 \
     --workspace runner-workspace \
     --analyze

   # Fast daily morning sleep check or post-run re-check (last 14 days)
   python3 skills/garmin-running-coach/scripts/fetch_garmin.py \
     --region auto \
     --days 14 \
     --details-limit 5 \
     --workspace runner-workspace \
     --analyze
   ```
   *(Zero-setup fallback: if you prefer not to create a key, export `Activities.csv` from Garmin Connect Web and run `analyze_runner.py --input Activities.csv --out-json runner-workspace/analysis.json --out-md runner-workspace/analysis.md`.)*
3. **Render HTML report, ICS calendar, and CSV schedule (default: 3-week rolling plan)**:
   ```bash
   python3 skills/garmin-running-coach/scripts/render_report.py \
     --analysis runner-workspace/analysis.json \
     --plan skills/garmin-running-coach/examples/sample-plan.json \
     --out-html runner-workspace/report.html \
     --out-ics runner-workspace/plan.ics \
     --out-csv runner-workspace/plan.csv
   ```
4. **Set up Daily Morning Scheduled Check-In & Post-Run Re-Evaluation (Recommended)**:
   - **Daily Morning Scheduled Task** (e.g., 15–30 min after waking up, via `/schedule`, WorkBuddy scheduled tasks, or cron):
     ```text
     Run my daily morning running check-in using `garmin-running-coach`: pull my latest 14 days of Garmin data, review last night's sleep, overnight HRV, and morning RHR against today's session in `runner-workspace/current-status.md`, tell me clearly whether to proceed, downgrade, or switch to rest (no makeup run), and update my recovery log and current status.
     ```
   - **Post-Run Plan Check**: After finishing a run and syncing your watch, ask your agent:
     ```text
     I just finished and synced my run. Pull my latest 14 days of Garmin data with `garmin-running-coach`, log the run, check execution & fatigue, and tell me whether my upcoming 3-week training plan needs any adjustments.
     ```
5. **Import the generated plan into Garmin Connect Calendar (optional, syncs to your watch)**:
   ```bash
   python3 skills/garmin-running-coach/scripts/export_garmin_workouts.py \
     --plan runner-workspace/plan.json \
     --out-json runner-workspace/garmin-workouts.json \
     --out-md runner-workspace/garmin-import-preview.md
   ```
   Review the preview table, then let your agent import `garmin-workouts.json` into your logged-in Garmin Connect web session via `scripts/sync_garmin_calendar.js` (`dryRun: true` conflict check -> confirmed write -> automatic date/count audit -> sync watch via Garmin Connect app).
6. **Initialize & update your ongoing coaching workspace**:
   ```bash
   python3 skills/garmin-running-coach/scripts/update_logs.py init --workspace runner-workspace
   python3 skills/garmin-running-coach/scripts/update_logs.py log-run --workspace runner-workspace --from-analysis runner-workspace/analysis.json
   python3 skills/garmin-running-coach/scripts/update_logs.py log-recovery --workspace runner-workspace --from-analysis runner-workspace/analysis.json
   ```

---

## Repository Structure

```text
garmin-running-coach/
├── README.md
├── README_CN.md
├── LICENSE
├── .gitignore
├── install.sh
├── tests/
│   └── test_scripts.py
└── skills/
    └── garmin-running-coach/
        ├── SKILL.md
        ├── scripts/
        │   ├── fetch_garmin.py
        │   ├── analyze_runner.py
        │   ├── render_report.py
        │   ├── export_garmin_workouts.py
        │   ├── sync_garmin_calendar.js
        │   ├── update_logs.py
        │   └── collect_garmin.js
        ├── references/
        │   ├── garmin-web-guide.md
        │   ├── coaching-playbook.md
        │   ├── output-templates.md
        │   ├── garmin-calendar-sync.md
        │   └── rolling-coaching.md
        └── examples/
            ├── sample-analysis.json
            ├── sample-plan.json
            └── sample-report.md
```

---

## Running Tests

Requires Python 3.9+ (standard library only):

```bash
python3 -m unittest discover -s tests -v
```

---

## Privacy, Safety & Legal Disclaimers

- **Medical Disclaimer**: This skill provides general fitness and endurance training organization based on sports-science principles. It is **not** medical advice, diagnosis, or treatment. Stop running and consult a qualified physician or sports medicine clinician if you experience chest pain, dizziness, syncope, unexplained shortness of breath, abnormal heart rhythm, or persistent/worsening musculoskeletal pain.
- **Privacy & Credentials**: Never share Garmin passwords, session cookies, or 2FA codes with an AI agent. Always log in yourself. All provided scripts strip GPS coordinates and location metadata before outputting files.
- **Non-Affiliation Disclaimer**: This project is an independent open-source community skill and is **not** affiliated with, endorsed by, or sponsored by Garmin Ltd. or its subsidiaries. Garmin and Garmin Connect are trademarks of Garmin Ltd.
