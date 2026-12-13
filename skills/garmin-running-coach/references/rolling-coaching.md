# Rolling Coaching & Local Workspace Protocol (Phase 1B)

For ongoing multi-day or multi-week coaching, maintain a lightweight local workspace (e.g., `runner-workspace/`, excluded from git) using `scripts/update_logs.py`.

---

## 1. Workspace Files

Initialize with:
```bash
python3 scripts/update_logs.py init --workspace runner-workspace
```

This creates three files:
1. **`current-status.md`** (Rolling 1-page summary):
   - Always read this **first** at the start of a follow-up session instead of re-reading full history.
   - Contains: Athlete Goal & Constraints, Current Training Phase & Readiness, Next Scheduled Session (dual-anchor + state), Active Watch Items / Delayed Symptom Checks, and Long-Term Preferences.
2. **`running-log.csv`** (One row per run):
   - Deduplicated by `activity_id` (primary) or `start_time` (fallback).
   - Stores Garmin summary fields (`date`, `start_time`, `activity_id`, `type`, `distance_km`, `duration_min`, `avg_pace`, `avg_hr`, `max_hr`, `cadence_spm`) plus coaching feedback fields (`rpe`, `in_run_feeling`, `delayed_24h_feedback`, `delayed_48h_feedback`, `notes`).
   - **Critical rule**: Post-run delayed feedback MUST update the existing row in-place (`update-feedback`) — NEVER append a second row that would double-count mileage.
3. **`recovery-log.csv`** (One row per Garmin calendar date):
   - Upserted by `date` (`YYYY-MM-DD`).
   - Stores daily recovery telemetry (`resting_hr`, `hrv_ms`, `sleep_hours`, `sleep_score`, `stress_avg`, `body_battery_high`) alongside subjective check-in (`subjective_fatigue`, `soreness_score`, `rest_day_feedback`, `plan_adjustment`, `notes`).

---

## 2. Post-Run Check-In Workflow

When a runner finishes a session and shares new JSON/CSV/TCX data or subjective feedback:

1. **Inspect Single Run**:
   - If TCX or JSON is provided, run `scripts/analyze_runner.py --input <file> --laps` to check pace drift, HR decoupling, cadence stability, and elevation (GPS is stripped automatically).
2. **Log Run (Deduplicated)**:
   ```bash
   python3 scripts/update_logs.py log-run \
     --workspace runner-workspace \
     --date 2026-04-08 \
     --start-time 2026-04-08T07:10:00+08:00 \
     --activity-id 1000042 \
     --type Easy \
     --distance-km 8.0 \
     --duration-min 45.5 \
     --avg-pace 5:41 \
     --avg-hr 142 \
     --rpe 4 \
     --in-run-feeling "Legs felt smooth after km 2"
   ```
3. **24–48 Hour Delayed Reaction Follow-Up**:
   - On the next morning or 24–48h later, ask about calf/Achilles/knee stiffness, morning soreness, and sleep quality.
   - Update the **original** run row in-place:
   ```bash
   python3 scripts/update_logs.py update-feedback \
     --workspace runner-workspace \
     --activity-id 1000042 \
     --delayed-24h "Zero stiffness on waking; stairs normal" \
     --notes "Cleared for Thursday quality session"
   ```
4. **Log Daily Recovery & Adjustments**:
   ```bash
   python3 scripts/update_logs.py log-recovery \
     --workspace runner-workspace \
     --date 2026-04-09 \
     --rhr 51 \
     --hrv 60 \
     --sleep-hours 7.6 \
     --subjective-fatigue "Fresh (2/10)" \
     --plan-adjustment "Keep Thursday Tempo as prescribed"
   ```
5. **Roll Over `current-status.md`**:
   - Update `current-status.md` at the end of every check-in so the next conversation immediately sees the latest state, next workout, and open watch items within a single screen.
