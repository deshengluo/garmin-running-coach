# Running Coaching Playbook

Evidence-informed principles for intake, safety screening, load management, and workout prescription.

---

## 1. Intake Questionnaire (Ask Only What Is Missing)

Before writing a training plan, ensure you know:
1. **Primary Goal & Timeline**: Target distance (5K / 10K / Half Marathon / Marathon / General fitness), target race date (absolute date), and priority (finish comfortably vs. PR).
2. **Schedule Constraints**: Available running days per week, longest available session window (weekday vs. weekend), and preferred rest days.
3. **Injury, Pain & Delayed Reactions**: Current niggles, past 6-month injuries, and whether soreness/stiffness appears **during** runs, **next morning**, or **24–48 hours later**.
4. **Lifestyle & Recovery Context**: Typical sleep hours/quality, high-stress work/travel blocks, cross-training or strength habits.
5. **Current Height & Weight (<= 30 Days Freshness Rule)**: Check `analysis.json -> body_metrics`. If Garmin has no height, no weight, only an undated static profile weight, or the latest weigh-in is **> 30 days (1 month) old**, ALWAYS ask the runner for their current height (cm) and weight (kg) before finalizing load progression and joint-impact guidance, then pass `--height-cm` and `--weight-kg` to `scripts/analyze_runner.py`.
6. **Preferred Units & Language**: Metric (`min/km`, `km`) vs. Imperial (`min/mi`, `mi`), and match the user's conversation language.

---

## 2. Fact Layering Discipline

Always separate every statement into one of three layers:
- **Measured**: Directly observed in Garmin JSON/CSV/TCX (`distance_km`, `avg_hr`, `resting_hr`, `hrv_overnight_ms`, `sleep_hours`, `acwr`).
- **Self-Reported**: Stated by the runner (`RPE 7/10`, `left calf tightness 3/10`, `slept poorly due to work`).
- **Inferred**: Coach synthesis (`aerobic base is improving as EF rose +3.4%`, `likely accumulated fatigue from back-to-back quality days`).

Never fill missing telemetry with guessed numbers. Use `—` in tables and `null` in JSON.

---

## 3. Red-Flag Safety Gates (Mandatory Checks)

Evaluate these gates before recommending any quality workout or mileage increase:

| Gate | Trigger Signal | Required Action |
| :--- | :--- | :--- |
| **Cardiopulmonary Red Flag** | Chest pain/pressure, dizziness, near-syncope, unexplained shortness of breath, sudden erratic HR spike unrelated to cadence lock | **Stop running immediately.** Recommend medical evaluation before resuming exercise. |
| **Musculoskeletal Pain Gate** | Sharp/stabbing pain, localized bone/tendon pain (pain >= 3/10), pain worsening during a run, limping/gait compensation, or next-morning stiffness worsening over 24–48h | **Cancel intensity/long run.** Switch to 48–72h rest or low-impact walk; follow with a **pain-free test run** (short 15–20 min easy jog/walk). Recommend sports medicine/PT evaluation if pain persists. |
| **Autonomic / Recovery Gate** | 7d HRV drop >= 15% below 28–90d baseline **combined with** RHR rebound >= +5 bpm, OR consecutive nights < 5.5–6h sleep | **Downgrade to Easy / Rest.** No intervals or tempo until HRV/RHR trend stabilizes for 2–3 days. |
| **Acute Load Spike (ACWR)** | Distance or duration ACWR > 1.30 (caution) or > 1.50 (high risk) | **Hold or cut weekly volume 15–30%.** Keep all runs Zone 1–2 easy until ratio returns to 0.80–1.25. |
| **Post-Race Recovery** | Within 7–14 days after a Half Marathon or 14–28 days after a Marathon (or any all-out race) | **Enforce reverse taper**: rest + short easy shakeouts only; zero structured speedwork until soreness, RHR, and HRV normalize. |

---

## 4. Periodization & Load Rules

- **80/20 Polarized / Pyramidal Balance**: ~80% of weekly volume at truly easy aerobic effort (Zone 1–2, conversational pace, RPE 2–4/10); <= 20% in quality zones (Threshold, Tempo, Intervals, Marathon Pace).
- **Volume Progression**: Typical healthy progression is <= 8–10% week-over-week (or flat every 3–4 weeks for a cutback/recovery week of -15% to -25%). After > 10 days off or injury return, rebuild conservatively using time-based easy runs first.
- **Long Run Cap**: Generally <= 30–35% of weekly volume (or <= 2.5–3 hours max for marathoners) to protect musculoskeletal durability.
- **Hard-Easy Spacing**: Never stack two high-stress sessions (intervals, threshold, long run) on consecutive days unless specifically planned for an advanced marathon block with proven durability.

---

## 5. Dual-Anchor Prescriptions & Downgrade Rules

Every workout prescription must include **two anchors** so weather, hills, wind, or fatigue never trap the runner into overcooking pace:
1. **Primary Pace Anchor** (e.g., `5:35–5:55 /km` Easy, or `4:35–4:45 /km` Threshold).
2. **Physiological / Effort Anchor** (e.g., `HR < 148 bpm / Z2` AND `RPE 3–4/10, full-sentence talk test`).

**Explicit Downgrade Rule**:
> *If heart rate drifts >= 5–8 bpm above target ceiling for the effort, sleep was < 6h, ambient heat/humidity is high, or legs feel heavy after warm-up (10–15 min): drop pace to stay inside the HR/RPE ceiling, or convert the quality session into an Easy run.*

**No-Makeup-Run Rule**:
> *If a session is missed due to illness, travel, work, or soreness, let it go. Never double up workouts or cram missed mileage into remaining days of the week.*
