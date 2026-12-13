# Adaptive Rolling Coaching, Daily Morning Check-In & Post-Run Re-Evaluation

The core advantage of `garmin-running-coach` over static spreadsheets is **continuous, data-driven plan adaptation**:
1. **Daily Morning Readiness Check (Scheduled Task)**: Pulls last night's sleep, HRV, and RHR shortly after waking to decide whether **today's session** should proceed, downgrade, or become a rest day.
2. **Post-Run Sync & Plan Re-Check**: Pulls freshly synced run data after each workout (+ 24–48h delayed feedback) to decide whether the **rolling 3-week plan** should stay as-is or be updated.

---

## 1. Local Workspace Files

Initialize with:
```bash
python3 scripts/update_logs.py init --workspace runner-workspace
```

This maintains three gitignored files:
1. **`current-status.md`** (Rolling 1-page summary): Read this **first** at the start of every daily check-in or post-run conversation.
2. **`running-log.csv`** (One row per run): Deduped by `activity_id` / `start_time`. Post-run 24–48h delayed feedback updates the original row in-place via `update-feedback` (never double-counting mileage).
3. **`recovery-log.csv`** (One row per Garmin calendar date): Upserted by `date` (`YYYY-MM-DD`), storing RHR, HRV, sleep, stress, Body Battery, subjective fatigue, soreness, and plan adjustments.

---

## 2. Daily Morning Check-In (Recommended as a Daily Scheduled Task)

Encourage the runner to configure a **daily scheduled task** (e.g., 15–30 minutes after waking up, once their Garmin watch has synced last night's sleep) using their agent's scheduler (such as `/schedule`, WorkBuddy scheduled tasks, or cron).

### Morning Check-In Workflow
1. Read `runner-workspace/current-status.md` to see today's scheduled workout and any open watch items.
2. Pull the latest 14 days of Garmin data quickly:
   ```bash
   python3 scripts/fetch_garmin.py \
     --region <cn|global|auto> --days 14 --details-limit 5 \
     --workspace runner-workspace --analyze
   ```
3. Compare **last night's telemetry** against the runner's 28–365d baseline:
   - **Sleep**: total duration, sleep score, fragmented/short sleep (< 6h vs >= 7h).
   - **Overnight HRV**: latest value & 7d trend vs baseline (watch for >= 15% drop).
   - **Morning RHR**: rebound >= +4–5 bpm above baseline.
   - **Body Battery / Stress**: overnight recharge quality.
4. Output a clear **Today's Workout Verdict**:
   - **GREEN — Proceed as Planned**: Sleep >= 6.5–7h, HRV/RHR within normal band, no active pain -> Execute today's workout with its dual-anchor pace & HR/RPE ceilings.
   - **AMBER — Modify / Downgrade**: Sleep 5.5–6.5h, mild RHR uptick (+3–4 bpm), or mild HRV dip -> Downgrade intervals/threshold to Zone 2 easy run, trim distance by 20–30%, or run strictly by HR/RPE cap instead of pace.
   - **RED — Switch to Rest (No Makeup Run)**: Sleep < 5.5h, HRV drop >= 15% + RHR rebound >= +5 bpm, illness signs, or active/worsening pain -> Convert today to Rest; NEVER cram the missed workout onto tomorrow.
5. Update `recovery-log.csv` (including `plan_adjustment`) and roll over `current-status.md`.

### Ready-to-Use Daily Scheduled Task Prompt (Share With Runner)
- **Chinese**:
  > 每天早上起床后执行一次晨检：使用 `garmin-running-coach` 拉取我最近 14 天的佳明数据，重点结合昨晚睡眠时长/得分、夜间 HRV 和晨起静息心率，对照 `runner-workspace/current-status.md` 中的今日课表，明确告诉我今天这堂课是照常执行、降级调整还是改休息（不补课），并更新恢复日志和近况。
- **English**:
  > Run my daily morning running check-in using `garmin-running-coach`: pull my latest 14 days of Garmin data, review last night's sleep, overnight HRV, and morning RHR against today's session in `runner-workspace/current-status.md`, tell me clearly whether to proceed, downgrade, or switch to rest (no makeup run), and update my recovery log and current status.

---

## 3. Post-Run Data Pull & 3-Week Plan Re-Evaluation

After finishing a run and syncing the watch to Garmin Connect, pull fresh data to verify execution and decide whether the **rolling 3-week plan** should change:

1. **Fetch Latest Data**:
   ```bash
   python3 scripts/fetch_garmin.py \
     --region <cn|global|auto> --days 14 --details-limit 5 \
     --workspace runner-workspace --analyze
   ```
   *(Or pass a newly exported `.tcx` / `.csv` to `scripts/analyze_runner.py --laps`.)*
2. **Log the Run & Delayed Feedback**:
   - Batch import or log via `update_logs.py log-run` (auto-deduplicated).
   - After 24–48 hours, record delayed soreness/stiffness in-place via `update_logs.py update-feedback` (without duplicating mileage).
3. **Decide Whether the 3-Week Plan Needs Changes**:
   - **Keep Plan As-Is**: Completed within target HR/RPE, normal cardiac drift, ACWR stays within `0.80–1.25`, and 24–48h delayed check is clean.
   - **Adjust Pace/Volume Gently**: Aerobic Efficiency (EF) improved consistently over 2–3 weeks with low RPE and strong recovery -> Nudge easy/threshold anchors smoothly (<= 8–10% weekly load increase).
   - **Revise / Pull Back the 3-Week Plan**: Significant HR decoupling on an easy run, ACWR > 1.30–1.50, cumulative soreness, or any pain/gait compensation -> Re-generate `plan.json` (insert a cutback week, remove quality sessions, or switch to a pain-free test run protocol) and re-render `report.html` / `plan.ics` / `plan.csv`.
4. **Roll Over `current-status.md`**: Record the updated next session, watch items, and plan revision reason.
