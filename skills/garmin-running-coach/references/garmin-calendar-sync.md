# Garmin Connect Calendar Import Protocol (Structured Workouts -> Watch)

Use this protocol whenever the user asks to **import the generated 3-week training plan into their Garmin Connect Calendar** (so workouts sync directly to their watch with HR/pace targets).

> **Important API Note**: Garmin's official Personal API is **read-only** and cannot write workouts. Importing workouts into Garmin Connect Calendar requires an authenticated Garmin Connect web session (`connect.garmin.cn` or `connect.garmin.com`) and **explicit user confirmation**. (Note: `.ics` files are for Apple/Google/Outlook calendars only — Garmin Connect Web does not import `.ics` files.)

---

## 1. Mandatory 4-State Distinction

Never conflate workout states. Always label and track each session using these exact 4 states:
1. **Recommended** — Proposed in `plan.json` / `report.html` / `current-status.md`, not yet written to Garmin.
2. **Scheduled on Garmin Web** — Created via `workout-service` and scheduled on the Garmin Connect web calendar, not yet confirmed on the watch.
3. **Synced to Watch** — Confirmed synced via Garmin Connect Mobile app or Garmin Express onto the watch.
4. **Completed** — Recorded activity exists in Garmin Connect / `running-log.csv`.

---

## 2. Step-by-Step Safe Import Workflow

### Step 1: Convert `plan.json` Into Garmin Structured Workout Payloads
Run `scripts/export_garmin_workouts.py` (pure Python 3 stdlib) to convert running sessions (skipping Rest days) into standard Garmin running workout payloads (`sportType: running`, warmup/main/cooldown steps, HR/pace target anchors, and downgrade rules in notes):

```bash
python3 scripts/export_garmin_workouts.py \
  --plan runner-workspace/plan.json \
  --out-json runner-workspace/garmin-workouts.json \
  --out-md runner-workspace/garmin-import-preview.md \
  --target-mode auto
```
- Optional filters: `--week 1`, `--from-date YYYY-MM-DD`, `--to-date YYYY-MM-DD`.
- `--target-mode`: `auto` (HR zone preferred, fallback to pace zone), `hr`, `pace`, or `none`.

### Step 2: Confirm Region & Get Explicit User Approval
1. Show the user the exact table from `garmin-import-preview.md` (every date, workout title, distance/duration, and pace/HR target).
2. Confirm their Garmin region: **China (`https://connect.garmin.cn/app/calendar`)** or **Global (`https://connect.garmin.com/app/calendar`)**.
3. Wait for explicit confirmation before writing anything.

### Step 3: Pre-Flight Dry-Run (Conflict Check — Zero Writes)
Inside a browser tab where the user has manually logged in to Garmin Connect (never ask for passwords, cookies, or bypass CAPTCHAs):
1. Set `window.__GARMIN_CALENDAR_IMPORT__ = { bundle: <garmin-workouts.json>, dryRun: true, skipExisting: true }`.
2. Execute `scripts/sync_garmin_calendar.js` via browser automation.
3. Inspect the dry-run report (`ready_to_schedule[]` and `skipped_conflicts[]`). Existing workouts on the same date are **skipped by default** — never silently overwrite or delete them without asking.

### Step 4: Execute Confirmed Import & Mandatory Post-Write Audit
1. After the user approves the conflict check, run `scripts/sync_garmin_calendar.js` with `dryRun: false, skipExisting: true`.
2. The script creates each workout (`POST /workout-service/workout`), schedules it onto its exact `YYYY-MM-DD` date (`POST /workout-service/schedule/{workoutId}`), and **automatically reloads the target month(s) via `calendar-service`** (0-indexed month) to verify:
   - Exact **calendar date** of every scheduled workout (guarding against timezone midnight shifts).
   - Exact **total workout count** per date and per week (no duplicates).
3. Update `current-status.md` (`--next-state "Scheduled on Garmin Web"`) and `plan.json` session statuses.
4. **Watch Sync Reminder**: Remind the user to open the **Garmin Connect Mobile app** (or Garmin Express) to push the scheduled calendar from **Scheduled on Garmin Web** -> **Synced to Watch**.
