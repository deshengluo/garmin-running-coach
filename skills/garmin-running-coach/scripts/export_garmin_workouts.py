#!/usr/bin/env python3
"""
Garmin Running Coach — Garmin Connect Workout & Calendar Payload Exporter (Pure Python 3 Stdlib)

Converts a generated `plan.json` into a structured Garmin Connect workout bundle
(`garmin-workouts.json`) ready for safe, user-confirmed import into Garmin Connect Calendar
(`.com` or `.cn`) via `scripts/sync_garmin_calendar.js`.

Note: Garmin's official Personal API is read-only and cannot write workouts. Calendar write-back
requires an authenticated Garmin Connect web session and explicit user confirmation.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


SPORT_RUNNING = {"sportTypeId": 1, "sportTypeKey": "running"}

STEP_TYPES: Dict[str, Dict[str, Any]] = {
    "warmup": {"stepTypeId": 1, "stepTypeKey": "warmup"},
    "cooldown": {"stepTypeId": 2, "stepTypeKey": "cooldown"},
    "interval": {"stepTypeId": 3, "stepTypeKey": "interval"},
    "recovery": {"stepTypeId": 4, "stepTypeKey": "recovery"},
    "rest": {"stepTypeId": 5, "stepTypeKey": "rest"},
}

END_CONDITIONS: Dict[str, Dict[str, Any]] = {
    "lap.button": {"conditionTypeId": 1, "conditionTypeKey": "lap.button"},
    "time": {"conditionTypeId": 2, "conditionTypeKey": "time"},
    "distance": {"conditionTypeId": 3, "conditionTypeKey": "distance"},
}

TARGET_TYPES: Dict[str, Dict[str, Any]] = {
    "no.target": {"workoutTargetTypeId": 1, "workoutTargetTypeKey": "no.target"},
    "heart.rate.zone": {"workoutTargetTypeId": 4, "workoutTargetTypeKey": "heart.rate.zone"},
    "pace.zone": {"workoutTargetTypeId": 6, "workoutTargetTypeKey": "pace.zone"},
}

REST_LABELS = {"rest", "休息", "rest day", "off"}


def parse_hr_range(text: Optional[str]) -> Optional[Tuple[float, float]]:
    """Extract an HR range (low_bpm, high_bpm) from strings like '134-146 bpm' or '< 144 bpm'."""
    if not text:
        return None
    s = str(text)
    m = re.search(r"(\d{2,3})\s*[-–~]\s*(\d{2,3})\s*(?:bpm|次|心率)?", s, re.IGNORECASE)
    if m:
        lo, hi = float(m.group(1)), float(m.group(2))
        if 80 <= lo < hi <= 220:
            return lo, hi
    m_cap = re.search(r"(?:<|<=|≤|不超过|低于)\s*(\d{2,3})\s*(?:bpm|次)?", s, re.IGNORECASE)
    if m_cap:
        hi = float(m_cap.group(1))
        if 100 <= hi <= 220:
            return max(90.0, hi - 20.0), hi
    return None


def parse_pace_range_mps(text: Optional[str]) -> Optional[Tuple[float, float]]:
    """Extract pace range like '5:40-6:00 /km' and return (slow_mps, fast_mps) for Garmin pace.zone."""
    if not text:
        return None
    s = str(text)
    m = re.search(r"(\d{1,2}):(\d{2})\s*[-–~]\s*(\d{1,2}):(\d{2})", s)
    if not m:
        return None
    p1 = int(m.group(1)) * 60 + int(m.group(2))
    p2 = int(m.group(3)) * 60 + int(m.group(4))
    if p1 <= 120 or p2 <= 120 or p1 > 1200 or p2 > 1200:
        return None
    fast_sec, slow_sec = min(p1, p2), max(p1, p2)
    # Garmin pace.zone expects speed in m/s: targetValueOne = slower speed, targetValueTwo = faster speed
    return round(1000.0 / slow_sec, 4), round(1000.0 / fast_sec, 4)


def make_step(
    step_order: int,
    step_kind: str,
    distance_m: Optional[float] = None,
    duration_sec: Optional[float] = None,
    hr_range: Optional[Tuple[float, float]] = None,
    pace_mps_range: Optional[Tuple[float, float]] = None,
    target_mode: str = "hr",
    description: Optional[str] = None,
) -> Dict[str, Any]:
    step_type = STEP_TYPES.get(step_kind, STEP_TYPES["interval"])
    step: Dict[str, Any] = {
        "type": "ExecutableStepDTO",
        "stepOrder": step_order,
        "stepType": step_type,
    }

    if distance_m is not None and distance_m > 0:
        step["endCondition"] = END_CONDITIONS["distance"]
        step["endConditionValue"] = round(float(distance_m), 1)
        step["preferredEndConditionUnit"] = {"unitKey": "kilometer"}
    elif duration_sec is not None and duration_sec > 0:
        step["endCondition"] = END_CONDITIONS["time"]
        step["endConditionValue"] = round(float(duration_sec), 1)
    else:
        step["endCondition"] = END_CONDITIONS["lap.button"]

    chosen_target = TARGET_TYPES["no.target"]
    if target_mode == "hr" and hr_range:
        chosen_target = TARGET_TYPES["heart.rate.zone"]
        step["targetValueOne"] = hr_range[0]
        step["targetValueTwo"] = hr_range[1]
    elif target_mode == "pace" and pace_mps_range:
        chosen_target = TARGET_TYPES["pace.zone"]
        step["targetValueOne"] = pace_mps_range[0]
        step["targetValueTwo"] = pace_mps_range[1]
    elif target_mode == "auto":
        if hr_range:
            chosen_target = TARGET_TYPES["heart.rate.zone"]
            step["targetValueOne"] = hr_range[0]
            step["targetValueTwo"] = hr_range[1]
        elif pace_mps_range:
            chosen_target = TARGET_TYPES["pace.zone"]
            step["targetValueOne"] = pace_mps_range[0]
            step["targetValueTwo"] = pace_mps_range[1]

    step["targetType"] = chosen_target
    if description:
        step["description"] = description[:200]
    return step


def build_workout_payload(
    session: Dict[str, Any],
    downgrade_rule: Optional[str] = None,
    target_mode: str = "auto",
) -> Dict[str, Any]:
    title = str(session.get("title") or session.get("session_type") or "Running Workout").strip()
    stype = str(session.get("session_type") or "Easy").strip()
    dist_km = session.get("target_distance_km")
    dur_min = session.get("target_duration_min")
    pace_text = str(session.get("pace_target") or "").strip()
    hr_text = str(session.get("hr_rpe_target") or "").strip()
    purpose = str(session.get("purpose") or "").strip()

    desc_parts = [f"Type: {stype}"]
    if pace_text and pace_text != "—":
        desc_parts.append(f"Pace: {pace_text}")
    if hr_text and hr_text != "—":
        desc_parts.append(f"HR/RPE: {hr_text}")
    if purpose and purpose != "—":
        desc_parts.append(f"Purpose: {purpose}")
    if downgrade_rule:
        desc_parts.append(f"Downgrade: {downgrade_rule}")
    full_desc = " | ".join(desc_parts)[:1000]

    hr_range = parse_hr_range(hr_text)
    pace_range = parse_pace_range_mps(pace_text)

    steps: List[Dict[str, Any]] = []
    explicit_steps = session.get("garmin_steps")
    if isinstance(explicit_steps, list) and explicit_steps:
        for idx, raw_s in enumerate(explicit_steps, start=1):
            if not isinstance(raw_s, dict):
                continue
            s_kind = str(raw_s.get("step_type") or "interval").lower()
            s_dist = float(raw_s["distance_m"]) if raw_s.get("distance_m") else (
                float(raw_s["distance_km"]) * 1000.0 if raw_s.get("distance_km") else None
            )
            s_dur = float(raw_s["duration_sec"]) if raw_s.get("duration_sec") else (
                float(raw_s["duration_min"]) * 60.0 if raw_s.get("duration_min") else None
            )
            s_hr = parse_hr_range(raw_s.get("hr_target")) or hr_range
            s_pace = parse_pace_range_mps(raw_s.get("pace_target")) or pace_range
            steps.append(
                make_step(
                    step_order=idx,
                    step_kind=s_kind,
                    distance_m=s_dist,
                    duration_sec=s_dur,
                    hr_range=s_hr if s_kind == "interval" else None,
                    pace_mps_range=s_pace if s_kind == "interval" else None,
                    target_mode=target_mode,
                    description=raw_s.get("notes"),
                )
            )
    else:
        is_quality = stype.lower() in {"tempo", "threshold", "intervals", "race", "间歇", "阈值", "节奏跑"}
        total_m = float(dist_km) * 1000.0 if dist_km and float(dist_km) > 0 else None
        total_sec = float(dur_min) * 60.0 if dur_min and float(dur_min) > 0 else None

        if is_quality and total_m and total_m >= 5000:
            wu_m = 1500.0
            cd_m = 1500.0
            main_m = max(1000.0, total_m - wu_m - cd_m)
            steps.append(make_step(1, "warmup", distance_m=wu_m, target_mode="none", description="Easy warmup"))
            steps.append(
                make_step(
                    2,
                    "interval",
                    distance_m=main_m,
                    hr_range=hr_range,
                    pace_mps_range=pace_range,
                    target_mode=target_mode,
                    description=f"{pace_text} / {hr_text}".strip(" /"),
                )
            )
            steps.append(make_step(3, "cooldown", distance_m=cd_m, target_mode="none", description="Easy cooldown"))
        else:
            # Prefer distance when specified, otherwise duration
            steps.append(
                make_step(
                    1,
                    "interval",
                    distance_m=total_m,
                    duration_sec=None if total_m else total_sec,
                    hr_range=hr_range,
                    pace_mps_range=pace_range,
                    target_mode=target_mode,
                    description=f"{pace_text} / {hr_text}".strip(" /"),
                )
            )

    return {
        "workoutName": title[:80],
        "description": full_desc,
        "sportType": SPORT_RUNNING,
        "workoutSegments": [
            {
                "segmentOrder": 1,
                "sportType": SPORT_RUNNING,
                "workoutSteps": steps,
            }
        ],
    }


def build_export_bundle(
    plan: Dict[str, Any],
    from_date: Optional[dt.date] = None,
    to_date: Optional[dt.date] = None,
    week_filter: Optional[int] = None,
    target_mode: str = "auto",
) -> Dict[str, Any]:
    downgrade = (plan.get("safety_status") or {}).get("downgrade_rule")
    items: List[Dict[str, Any]] = []
    skipped_rest = 0

    for sess in plan.get("sessions") or []:
        if not isinstance(sess, dict):
            continue
        stype = str(sess.get("session_type") or "").strip()
        if stype.lower() in REST_LABELS:
            skipped_rest += 1
            continue
        if week_filter is not None and sess.get("week") != week_filter:
            continue
        date_str = str(sess.get("date") or "").strip()
        try:
            d = dt.date.fromisoformat(date_str)
        except ValueError:
            continue
        if from_date and d < from_date:
            continue
        if to_date and d > to_date:
            continue

        items.append(
            {
                "date": date_str,
                "week": sess.get("week"),
                "day_of_week": sess.get("day_of_week"),
                "session_type": stype,
                "title": str(sess.get("title") or stype),
                "target_distance_km": sess.get("target_distance_km"),
                "target_duration_min": sess.get("target_duration_min"),
                "pace_target": sess.get("pace_target"),
                "hr_rpe_target": sess.get("hr_rpe_target"),
                "workout_payload": build_workout_payload(sess, downgrade_rule=downgrade, target_mode=target_mode),
            }
        )

    items.sort(key=lambda x: x["date"])
    return {
        "schema_version": "1.0",
        "generated_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "plan_title": plan.get("plan_title") or "Running Plan",
        "target_mode": target_mode,
        "workout_count": len(items),
        "skipped_rest_days": skipped_rest,
        "workouts": items,
    }


def render_preview_markdown(bundle: Dict[str, Any]) -> str:
    lines = [
        f"# Garmin Calendar Import Preview — {bundle['plan_title']}",
        "",
        f"- **Workouts to Schedule**: {bundle['workout_count']} (Rest days skipped: {bundle['skipped_rest_days']})",
        "- **Safety Rule**: Confirm dates and region (`connect.garmin.cn` vs `connect.garmin.com`) before syncing. Existing workouts on the same date will be skipped by default.",
        "",
        "| Date | Day | Type | Workout Name | Dist (km) | Time (min) | Pace | HR / RPE |",
        "| :--- | :--- | :--- | :--- | ---: | ---: | :--- | :--- |",
    ]
    for w in bundle["workouts"]:
        dist = f"{w['target_distance_km']}" if w.get("target_distance_km") else "—"
        dur = f"{w['target_duration_min']}" if w.get("target_duration_min") else "—"
        lines.append(
            f"| {w['date']} | {w.get('day_of_week') or '—'} | {w['session_type']} | "
            f"{w['workout_payload']['workoutName']} | {dist} | {dur} | "
            f"{w.get('pace_target') or '—'} | {w.get('hr_rpe_target') or '—'} |"
        )
    return "\n".join(lines)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Convert plan.json into Garmin Connect workout payloads for safe calendar import."
    )
    parser.add_argument("--plan", required=True, help="Path to plan.json")
    parser.add_argument("--out-json", required=True, help="Output path for garmin-workouts.json bundle")
    parser.add_argument("--out-md", help="Optional path for Markdown confirmation preview table")
    parser.add_argument("--from-date", help="Optional inclusive start date filter YYYY-MM-DD")
    parser.add_argument("--to-date", help="Optional inclusive end date filter YYYY-MM-DD")
    parser.add_argument("--week", type=int, help="Optional week number filter (e.g. 1)")
    parser.add_argument(
        "--target-mode",
        choices=("auto", "hr", "pace", "none"),
        default="auto",
        help="Garmin step target anchor preference: auto (HR then pace), hr, pace, or none (default: auto)",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    plan_path = Path(args.plan)
    if not plan_path.exists():
        print(f"Error: plan file not found: {plan_path}", file=sys.stderr)
        return 1

    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        from_d = dt.date.fromisoformat(args.from_date) if args.from_date else None
        to_d = dt.date.fromisoformat(args.to_date) if args.to_date else None
    except Exception as exc:
        print(f"Error parsing inputs: {exc}", file=sys.stderr)
        return 1

    bundle = build_export_bundle(
        plan=plan,
        from_date=from_d,
        to_date=to_d,
        week_filter=args.week,
        target_mode=args.target_mode,
    )

    out_json = Path(args.out_json)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(bundle, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    preview = render_preview_markdown(bundle)
    if args.out_md:
        out_md = Path(args.out_md)
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text(preview + "\n", encoding="utf-8")
    else:
        print(preview)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
