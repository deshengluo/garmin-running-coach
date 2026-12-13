# Optional Garmin Connect Web Calendar Sync Protocol (Phase 1B)

Use this protocol **ONLY when the user explicitly asks** to write or adjust workouts on their Garmin Connect Web calendar. By default, coaching plans live in local Markdown/ICS/CSV files.

---

## 1. Mandatory 4-State Distinction

Never conflate workout states. Always label and track each session using these exact 4 states:
1. **Recommended** — Coach-proposed in conversation / `plan.json` / `current-status.md`, not yet entered in Garmin.
2. **Scheduled on Garmin Web** — Created on the user's Garmin Connect web calendar, not yet confirmed on the watch.
3. **Synced to Watch** — Confirmed synced via Garmin Connect Mobile or Garmin Express onto the runner's watch.
4. **Completed** — Recorded activity exists in Garmin Connect / `running-log.csv`.

---

## 2. Pre-Write Safety & Verification Rules

1. **Explicit User Confirmation Required**: Before creating, editing, or deleting any workout on Garmin Connect Web, present the exact list of changes (date, workout title, distance/duration, pace/HR target) and receive explicit confirmation from the user.
2. **Region Verification**: Confirm whether the user is on the **China region** (`connect.garmin.cn`) or **Global region** (`connect.garmin.com`). Calendar dates, workout templates, and endpoints are isolated per region.
3. **Never Overwrite Existing Workouts Without Asking**: Inspect the target date(s) on the Garmin calendar first. If a workout already exists (e.g., an old plan session or a race), do NOT silently overwrite or delete it. Ask the user or adjust only the agreed dates.
4. **Never Share Credentials**: The user must already be logged in to their browser session. Stop and ask the user if the session has expired or shows a CAPTCHA/MFA prompt.

---

## 3. Execution & Post-Write Verification

1. **Inspect Existing Calendar**: Open the Garmin Connect Calendar view for the target week(s) and verify the timezone/date alignment.
2. **Apply Agreed Changes**: Create or reschedule only the confirmed workouts with dual-anchor notes (pace range + HR/RPE target + downgrade trigger).
3. **Mandatory Post-Write Audit**: After writing, reload or re-read the affected week(s) in the calendar and verify:
   - Exact **calendar date** for every workout (watch out for UTC vs local midnight shifts).
   - Exact **total workout count** for each week (no duplicates or phantom entries).
   - Correct **workout step targets** (warmup, main set, cooldown).
4. **Sync Reminder**: Remind the user to open the **Garmin Connect app** (or connect via USB/Garmin Express) to push the updated calendar from **Scheduled on Garmin Web** -> **Synced to Watch**.
5. **Local State Update**: Update `current-status.md` (and `recovery-log.csv` plan adjustment column if it was a reschedule) to reflect the new state.
