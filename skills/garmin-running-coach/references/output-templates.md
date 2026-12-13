# Output Templates & Plan JSON Schema

Use these structures when presenting the 90-day assessment, the periodized plan, and when building `plan.json` for `scripts/render_report.py`.

---

## 1. 90-Day Assessment Report Structure (Markdown)

Adapt headings and prose into the user's language:

1. **Executive Summary & Coaching Verdict**
   - Current fitness & readiness snapshot (3–5 bullets).
   - Active Safety Gates (Green / Caution / Red Flag) with clear conditions.
2. **Data Provenance & Fact Separation**
   - Source (`connect.garmin.com` / `connect.garmin.cn` / CSV / TCX), date range, activity count, and explicit `warnings` / missing metrics (`—`).
   - Separate **Measured**, **Self-Reported**, and **Inferred** highlights.
3. **12-Week Training Load & Trend Analysis**
   - Weekly volume table (Week, Runs, Distance km, Duration, Longest Run km, Avg Pace, Avg HR, WoW %).
   - ACWR (7d vs 28d) interpretation and Aerobic Efficiency (EF) trend.
   - Intensity distribution check against the 80/20 target.
4. **Recovery & Readiness Baselines**
   - 7d vs 28–90d baseline table: RHR, Overnight HRV, Sleep Duration, Stress, Body Battery.
5. **Key Limiters & Immediate Priorities**
   - 2–4 actionable focus areas for the next training block.

---

## 2. Periodized Plan Structure (Markdown)

1. **Goal, Macro-Structure & Phase Map** (e.g., Base -> Build -> Peak/Specificity -> Taper, or Return-to-Run).
2. **Training Zones & Dual-Anchor Reference Table** (Easy / Recovery, Steady/Aerobic, Marathon Pace, Threshold, VO2 Max Intervals — Pace + HR + RPE).
3. **Week-by-Week Schedule** (Volume target, quality focus, exact daily sessions with distance/duration, dual anchors, and downgrade triggers).
4. **Week 1 Execution Checklist & Next Check-In Trigger**.

---

## 3. `plan.json` Schema for `scripts/render_report.py`

Build a JSON file matching this schema so `render_report.py` can generate the HTML report, `.ics` calendar, and `.csv` schedule:

```json
{
  "schema_version": "1.0",
  "plan_title": "10K Base & Threshold Build (8 Weeks)",
  "generated_at": "2026-04-01",
  "language": "en",
  "athlete_label": "Runner A",
  "goal": {
    "event": "10K Road Race",
    "target_date": "2026-05-24",
    "target_outcome": "Sub-46:00 or comfortable strong finish"
  },
  "safety_status": {
    "level": "GREEN",
    "summary": "ACWR 1.08 within 0.80-1.25; HRV and RHR stable; no pain reported.",
    "downgrade_rule": "If RHR >= +5 bpm, sleep < 6h, or soreness >= 3/10, convert quality run to 35 min Z2 easy."
  },
  "phases": [
    {
      "name": "Phase 1: Aerobic Consistency",
      "weeks": "1-3",
      "focus": "Steady Z2 mileage + strides; cap weekly increase <= 8%"
    }
  ],
  "training_zones": [
    {
      "zone": "Z1-Z2 Easy",
      "pace": "5:35-6:00 /km",
      "hr": "132-148 bpm",
      "rpe": "3-4 / 10",
      "purpose": "Aerobic base, capillary density, recovery"
    }
  ],
  "weekly_summary": [
    {
      "week": 1,
      "phase": "Base",
      "target_distance_km": 32.0,
      "runs": 4,
      "key_workout": "6x20s strides + 12 km easy long run",
      "is_cutback": false
    }
  ],
  "sessions": [
    {
      "week": 1,
      "date": "2026-04-06",
      "day_of_week": "Mon",
      "session_type": "Rest",
      "title": "Rest & Mobility",
      "target_distance_km": 0,
      "target_duration_min": 0,
      "pace_target": "—",
      "hr_rpe_target": "—",
      "purpose": "Recovery after weekend long run",
      "status": "Recommended"
    },
    {
      "week": 1,
      "date": "2026-04-07",
      "day_of_week": "Tue",
      "session_type": "Easy",
      "title": "Easy Aerobic Run + 4x20s Strides",
      "target_distance_km": 7.0,
      "target_duration_min": 40,
      "pace_target": "5:40-6:00 /km",
      "hr_rpe_target": "134-146 bpm / RPE 3-4",
      "purpose": "Aerobic maintenance + neuromuscular economy",
      "status": "Recommended"
    }
  ]
}
```

### Field Notes
- `status`: One of `"Recommended"`, `"Scheduled on Garmin Web"`, `"Synced to Watch"`, or `"Completed"`.
- `session_type`: Standard labels such as `"Rest"`, `"Easy"`, `"Recovery"`, `"Long Run"`, `"Tempo"`, `"Threshold"`, `"Intervals"`, `"Race"`, `"Cross-Training"`.
- Missing numeric targets should be `0` (for Rest) or `null`.
