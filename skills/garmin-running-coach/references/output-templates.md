# Output Templates & Plan JSON Schema

Use these structures when presenting the 1-year (365-day) assessment, the default **3-week rolling plan**, and when building `plan.json` for `scripts/render_report.py`.

---

## 1. 1-Year Assessment Report Structure (Markdown)

Adapt headings and prose into the user's language:

1. **Executive Summary & Coaching Verdict**
   - 1-year durability & recent 90-day fitness snapshot (3–5 bullets).
   - Active Safety Gates (Green / Caution / Red Flag) with clear conditions.
2. **Data Provenance & Fact Separation**
   - Source (`garmin_personal_api` / CSV / TCX / browser), 1-year & 90-day ranges, activity count, and explicit `warnings` / missing metrics (`—`).
   - Separate **Measured**, **Self-Reported**, and **Inferred** highlights.
3. **12-Month & 12-Week Training Load Trends**
   - 12-month volume continuity (seasonal patterns, consistency, longest run).
   - Recent 12-week volume table (Week, Runs, Distance km, Duration, Longest Run km, Avg Pace, Avg HR, WoW %).
   - ACWR (7d vs 28d) interpretation, Aerobic Efficiency (EF) trend, and 80/20 intensity balance.
4. **Recovery & Readiness Baselines**
   - 7d vs 28d / 90d / 365d baseline table: RHR, Overnight HRV, Sleep Duration, Stress, Body Battery.
5. **Key Limiters & Immediate Priorities**
   - 2–4 actionable focus areas for the next **3-week rolling block**.

---

## 2. Rolling 3-Week Plan Structure (Markdown)

1. **Goal, Macro Context & 3-Week Focus** (briefly map longer-term phases if targeting a future race, while prescribing concrete daily sessions for the next **3 weeks** so the plan stays adaptable).
2. **Training Zones & Dual-Anchor Reference Table** (Easy / Recovery, Steady/Aerobic, Marathon Pace, Threshold, VO2 Max Intervals — Pace + HR + RPE).
3. **3-Week Rolling Schedule** (Weekly volume targets, key focus, exact daily sessions with distance/duration, dual anchors, and downgrade triggers).
4. **Daily Morning Check-In & Post-Run Adaptation Guide** (remind the runner they can set up a daily morning scheduled task to adjust today's session from overnight sleep/HRV/RHR, and pull fresh data post-run to decide whether the 3-week plan should change).

---

## 3. `plan.json` Schema for `scripts/render_report.py`

Build a JSON file matching this schema so `render_report.py` can generate the HTML report, `.ics` calendar, and `.csv` schedule:

```json
{
  "schema_version": "1.0",
  "plan_title": "10K Base & Threshold Build (3-Week Rolling Plan)",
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
  "assessment_summary": "1-year durability is solid with steady aerobic efficiency gains; ready for a 3-week rolling threshold build.",
  "fact_layers": {
    "measured": "1-year 1,180 km; 90d 324.5 km; ACWR 1.08; EF +3.4%; 7d RHR 51.4 bpm, HRV 58.6 ms, Sleep 7.42 h; Height 174 cm, Weight 68.5 kg (BMI 22.6).",
    "self_reported": "4 running days/week available; zero current pain or 24-48h stiffness; prefers Sunday long runs.",
    "inferred": "Aerobic durability supports gradual threshold work while keeping 80% easy mileage."
  },
  "key_limiters": [
    "Protect joint durability by capping weekly volume jump <= 8%.",
    "Keep easy days strictly below 148 bpm so quality sessions stay sharp."
  ],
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
