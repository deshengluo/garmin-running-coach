#!/usr/bin/env python3
"""
Garmin Running Coach — Rolling Coaching Workspace Log Manager (Pure Python 3 Stdlib)

Maintains a local coaching workspace:
  - running-log.csv  : one row per run (dedup by activity_id or start_time; in-place delayed feedback updates)
  - recovery-log.csv : one row per Garmin calendar date (upsert by date)
  - current-status.md: concise 1-page rolling status & next-session tracker
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional


RUNNING_FIELDS = [
    "date",
    "start_time",
    "activity_id",
    "type",
    "title",
    "distance_km",
    "duration_min",
    "avg_pace",
    "avg_hr",
    "max_hr",
    "cadence_spm",
    "rpe",
    "in_run_feeling",
    "delayed_24h_feedback",
    "delayed_48h_feedback",
    "notes",
]

RECOVERY_FIELDS = [
    "date",
    "resting_hr",
    "hrv_ms",
    "sleep_hours",
    "sleep_score",
    "stress_avg",
    "body_battery_high",
    "subjective_fatigue",
    "soreness_score",
    "rest_day_feedback",
    "plan_adjustment",
    "notes",
]

DEFAULT_STATUS_TEMPLATE = """# Runner Current Status

- **Last Updated**: {updated_at}
- **Goal & Constraints**: {goal}
- **Current Phase & Readiness**: {phase} | {readiness}
- **Next Session**: {next_session}
- **Next Session State**: {next_state}

## Watch Items & Delayed Follow-Ups
{watch_items}

## Long-Term Preferences
{preferences}
"""


def _format_pace(sec_per_km: Optional[float]) -> str:
    if sec_per_km is None or sec_per_km <= 0:
        return ""
    total = int(round(sec_per_km))
    m, s = divmod(total, 60)
    return f"{m}:{s:02d}"


def _read_csv_rows(path: Path, fieldnames: List[str]) -> List[Dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        rows: List[Dict[str, str]] = []
        for row in reader:
            rows.append({k: (row.get(k) or "") for k in fieldnames})
        return rows


def _write_csv_rows(path: Path, fieldnames: List[str], rows: List[Dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def init_workspace(workspace: Path, force: bool = False) -> None:
    workspace.mkdir(parents=True, exist_ok=True)
    run_csv = workspace / "running-log.csv"
    rec_csv = workspace / "recovery-log.csv"
    status_md = workspace / "current-status.md"

    if force or not run_csv.exists():
        _write_csv_rows(run_csv, RUNNING_FIELDS, [])
    if force or not rec_csv.exists():
        _write_csv_rows(rec_csv, RECOVERY_FIELDS, [])
    if force or not status_md.exists():
        status_md.write_text(
            DEFAULT_STATUS_TEMPLATE.format(
                updated_at=dt.date.today().isoformat(),
                goal="TBD (collect goal & race date during onboarding)",
                phase="Onboarding",
                readiness="Pending baseline check",
                next_session="Pending assessment",
                next_state="Recommended",
                watch_items="- None yet",
                preferences="- Metric units (km, min/km)",
            ),
            encoding="utf-8",
        )


def _match_run_index(rows: List[Dict[str, str]], activity_id: str, start_time: str, date: str) -> Optional[int]:
    if activity_id:
        for idx, r in enumerate(rows):
            if r.get("activity_id") == activity_id:
                return idx
    if start_time:
        st_norm = start_time[:16]
        for idx, r in enumerate(rows):
            r_st = (r.get("start_time") or "")[:16]
            if r_st and r_st == st_norm:
                return idx
    if date and not activity_id and not start_time:
        matches = [idx for idx, r in enumerate(rows) if r.get("date") == date]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            raise ValueError(
                f"Multiple runs found on {date}; specify --activity-id or --start-time to update unambiguously."
            )
    return None


def upsert_run(workspace: Path, entry: Dict[str, str]) -> str:
    run_csv = workspace / "running-log.csv"
    if not run_csv.exists():
        init_workspace(workspace, force=False)
    rows = _read_csv_rows(run_csv, RUNNING_FIELDS)

    idx = _match_run_index(
        rows,
        activity_id=entry.get("activity_id", ""),
        start_time=entry.get("start_time", ""),
        date="",
    )
    # Also dedup by (date + exact distance_km + duration_min) when activity_id and start_time are absent
    if idx is None and not entry.get("activity_id") and not entry.get("start_time"):
        for i, r in enumerate(rows):
            if (
                r.get("date") == entry.get("date")
                and r.get("distance_km") == entry.get("distance_km")
                and r.get("duration_min") == entry.get("duration_min")
                and entry.get("distance_km")
            ):
                idx = i
                break

    action = "inserted"
    if idx is not None:
        action = "updated"
        existing = rows[idx]
        for k in RUNNING_FIELDS:
            if entry.get(k):
                existing[k] = entry[k]
    else:
        new_row = {k: entry.get(k, "") for k in RUNNING_FIELDS}
        rows.append(new_row)

    rows.sort(key=lambda r: (r.get("date", ""), r.get("start_time", "")))
    _write_csv_rows(run_csv, RUNNING_FIELDS, rows)
    return action


def update_run_feedback(
    workspace: Path,
    activity_id: str,
    start_time: str,
    date: str,
    updates: Dict[str, str],
) -> None:
    run_csv = workspace / "running-log.csv"
    if not run_csv.exists():
        raise FileNotFoundError(f"running-log.csv not found in {workspace}")
    rows = _read_csv_rows(run_csv, RUNNING_FIELDS)
    idx = _match_run_index(rows, activity_id=activity_id, start_time=start_time, date=date)
    if idx is None:
        raise KeyError("Matching run not found in running-log.csv")

    for k, v in updates.items():
        if v:
            rows[idx][k] = v
    _write_csv_rows(run_csv, RUNNING_FIELDS, rows)


def upsert_recovery(workspace: Path, entry: Dict[str, str]) -> str:
    rec_csv = workspace / "recovery-log.csv"
    if not rec_csv.exists():
        init_workspace(workspace, force=False)
    rows = _read_csv_rows(rec_csv, RECOVERY_FIELDS)

    date_val = entry.get("date", "").strip()
    if not date_val:
        raise ValueError("Recovery entry requires a date (YYYY-MM-DD).")

    idx = next((i for i, r in enumerate(rows) if r.get("date") == date_val), None)
    action = "inserted"
    if idx is not None:
        action = "updated"
        for k in RECOVERY_FIELDS:
            if entry.get(k):
                rows[idx][k] = entry[k]
    else:
        rows.append({k: entry.get(k, "") for k in RECOVERY_FIELDS})

    rows.sort(key=lambda r: r.get("date", ""))
    _write_csv_rows(rec_csv, RECOVERY_FIELDS, rows)
    return action


def update_status_file(
    workspace: Path,
    goal: Optional[str] = None,
    phase: Optional[str] = None,
    readiness: Optional[str] = None,
    next_session: Optional[str] = None,
    next_state: Optional[str] = None,
    watch_items: Optional[str] = None,
    preferences: Optional[str] = None,
    updated_at: Optional[str] = None,
) -> None:
    status_md = workspace / "current-status.md"
    if not status_md.exists():
        init_workspace(workspace, force=False)

    text = status_md.read_text(encoding="utf-8")
    current: Dict[str, str] = {
        "updated_at": dt.date.today().isoformat(),
        "goal": "TBD",
        "phase": "Base",
        "readiness": "Normal",
        "next_session": "TBD",
        "next_state": "Recommended",
        "watch_items": "- None",
        "preferences": "- Metric units (km, min/km)",
    }

    # Parse existing bullet lines and sections cleanly
    lines = text.splitlines()
    section = None
    watch_buf: List[str] = []
    pref_buf: List[str] = []
    for line in lines:
        if line.startswith("- **Last Updated**:"):
            current["updated_at"] = line.split(":", 1)[1].strip()
        elif line.startswith("- **Goal & Constraints**:"):
            current["goal"] = line.split(":", 1)[1].strip()
        elif line.startswith("- **Current Phase & Readiness**:"):
            val = line.split(":", 1)[1].strip()
            if "|" in val:
                p_part, r_part = val.split("|", 1)
                current["phase"] = p_part.strip()
                current["readiness"] = r_part.strip()
            else:
                current["phase"] = val
        elif line.startswith("- **Next Session**:"):
            current["next_session"] = line.split(":", 1)[1].strip()
        elif line.startswith("- **Next Session State**:"):
            current["next_state"] = line.split(":", 1)[1].strip()
        elif line.startswith("## Watch Items"):
            section = "watch"
        elif line.startswith("## Long-Term Preferences"):
            section = "pref"
        elif line.startswith("## "):
            section = None
        elif section == "watch":
            watch_buf.append(line)
        elif section == "pref":
            pref_buf.append(line)

    if any(x.strip() for x in watch_buf):
        current["watch_items"] = "\n".join(watch_buf).strip()
    if any(x.strip() for x in pref_buf):
        current["preferences"] = "\n".join(pref_buf).strip()

    if updated_at:
        current["updated_at"] = updated_at
    elif any(x is not None for x in (goal, phase, readiness, next_session, next_state, watch_items, preferences)):
        current["updated_at"] = dt.date.today().isoformat()
    if goal is not None:
        current["goal"] = goal
    if phase is not None:
        current["phase"] = phase
    if readiness is not None:
        current["readiness"] = readiness
    if next_session is not None:
        current["next_session"] = next_session
    if next_state is not None:
        current["next_state"] = next_state
    if watch_items is not None:
        current["watch_items"] = watch_items
    if preferences is not None:
        current["preferences"] = preferences

    status_md.write_text(DEFAULT_STATUS_TEMPLATE.format(**current), encoding="utf-8")


def _import_runs_from_json(workspace: Path, json_path: Path) -> Dict[str, int]:
    data = json.loads(json_path.read_text(encoding="utf-8"))
    acts = data.get("recent_activities") or data.get("activities") or []
    counts = {"inserted": 0, "updated": 0}
    for act in acts:
        if not isinstance(act, dict):
            continue
        dur_sec = act.get("duration_sec")
        dur_min = f"{round(float(dur_sec) / 60.0, 1)}" if dur_sec else ""
        dist_km = f"{round(float(act['distance_km']), 2)}" if act.get("distance_km") is not None else ""
        entry = {
            "date": str(act.get("date") or ""),
            "start_time": str(act.get("start_time_local") or ""),
            "activity_id": str(act.get("activity_id") or ""),
            "type": str(act.get("activity_type") or "running"),
            "title": str(act.get("activity_name") or "Running"),
            "distance_km": dist_km,
            "duration_min": dur_min,
            "avg_pace": _format_pace(act.get("avg_pace_sec_per_km")),
            "avg_hr": str(int(round(act["avg_hr"]))) if act.get("avg_hr") else "",
            "max_hr": str(int(round(act["max_hr"]))) if act.get("max_hr") else "",
            "cadence_spm": str(int(round(act["avg_cadence_spm"]))) if act.get("avg_cadence_spm") else "",
        }
        if not entry["date"]:
            continue
        res = upsert_run(workspace, entry)
        counts[res] += 1
    return counts


def _import_recovery_from_json(workspace: Path, json_path: Path) -> Dict[str, int]:
    data = json.loads(json_path.read_text(encoding="utf-8"))
    rows = data.get("recovery_daily") or data.get("recent_recovery") or []
    if not rows and isinstance(data.get("recovery_summary"), dict):
        # Fallback: extract latest snapshot per date from analysis recovery_summary
        rec_sum = data["recovery_summary"]
        by_date: Dict[str, Dict[str, Any]] = {}
        key_map = (
            ("resting_hr", "resting_hr"),
            ("hrv_overnight_ms", "hrv_overnight_ms"),
            ("sleep_hours", "sleep_hours"),
            ("sleep_score", "sleep_score"),
            ("stress_avg", "stress_avg"),
            ("body_battery_high", "body_battery_high"),
        )
        for src_k, dst_k in key_map:
            block = rec_sum.get(src_k)
            if isinstance(block, dict) and block.get("latest_date") and block.get("latest") is not None:
                d = str(block["latest_date"])
                by_date.setdefault(d, {"date": d})[dst_k] = block["latest"]
        rows = [by_date[k] for k in sorted(by_date.keys())]

    counts = {"inserted": 0, "updated": 0}
    for row in rows:
        if not isinstance(row, dict) or not row.get("date"):
            continue
        entry = {
            "date": str(row.get("date")),
            "resting_hr": str(row["resting_hr"]) if row.get("resting_hr") is not None else "",
            "hrv_ms": str(row["hrv_overnight_ms"]) if row.get("hrv_overnight_ms") is not None else "",
            "sleep_hours": str(row["sleep_hours"]) if row.get("sleep_hours") is not None else "",
            "sleep_score": str(row["sleep_score"]) if row.get("sleep_score") is not None else "",
            "stress_avg": str(row["stress_avg"]) if row.get("stress_avg") is not None else "",
            "body_battery_high": str(row["body_battery_high"]) if row.get("body_battery_high") is not None else "",
        }
        res = upsert_recovery(workspace, entry)
        counts[res] += 1
    return counts


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Manage rolling coaching logs (running-log.csv, recovery-log.csv, current-status.md)."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Initialize coaching workspace files")
    p_init.add_argument("--workspace", default="runner-workspace", help="Workspace directory path")
    p_init.add_argument("--force", action="store_true", help="Overwrite existing workspace files")

    p_run = sub.add_parser("log-run", help="Upsert a running session (deduped by activity_id or start_time)")
    p_run.add_argument("--workspace", default="runner-workspace", help="Workspace directory path")
    p_run.add_argument("--from-json", "--from-analysis", dest="from_json", help="Batch import runs from collect_garmin or analysis JSON")
    p_run.add_argument("--date", help="Run date YYYY-MM-DD")
    p_run.add_argument("--start-time", default="", help="Start timestamp ISO-8601")
    p_run.add_argument("--activity-id", default="", help="Garmin activity ID")
    p_run.add_argument("--type", default="Easy", help="Session type (Easy, Tempo, Long Run, etc.)")
    p_run.add_argument("--title", default="Running", help="Activity title")
    p_run.add_argument("--distance-km", default="", help="Distance in km")
    p_run.add_argument("--duration-min", default="", help="Duration in minutes")
    p_run.add_argument("--avg-pace", default="", help="Average pace (e.g. 5:40)")
    p_run.add_argument("--avg-hr", default="", help="Average HR (bpm)")
    p_run.add_argument("--max-hr", default="", help="Max HR (bpm)")
    p_run.add_argument("--cadence-spm", default="", help="Average cadence (spm)")
    p_run.add_argument("--rpe", default="", help="Perceived exertion 1-10")
    p_run.add_argument("--in-run-feeling", default="", help="In-run subjective feeling")
    p_run.add_argument("--delayed-24h", default="", help="24h delayed reaction")
    p_run.add_argument("--delayed-48h", default="", help="48h delayed reaction")
    p_run.add_argument("--notes", default="", help="Coaching notes")

    p_fb = sub.add_parser("update-feedback", help="Update delayed feedback on an existing run row in-place")
    p_fb.add_argument("--workspace", default="runner-workspace", help="Workspace directory path")
    p_fb.add_argument("--activity-id", default="", help="Target Garmin activity ID")
    p_fb.add_argument("--start-time", default="", help="Target start timestamp")
    p_fb.add_argument("--date", default="", help="Target date YYYY-MM-DD (only if single run on date)")
    p_fb.add_argument("--rpe", default="", help="Updated RPE")
    p_fb.add_argument("--in-run-feeling", default="", help="Updated in-run feeling")
    p_fb.add_argument("--delayed-24h", default="", help="24h delayed symptom feedback")
    p_fb.add_argument("--delayed-48h", default="", help="48h delayed symptom feedback")
    p_fb.add_argument("--notes", default="", help="Coaching notes")

    p_rec = sub.add_parser("log-recovery", help="Upsert daily recovery row (one row per date)")
    p_rec.add_argument("--workspace", default="runner-workspace", help="Workspace directory path")
    p_rec.add_argument("--from-json", "--from-analysis", dest="from_json", help="Batch import recovery_daily from collect_garmin JSON")
    p_rec.add_argument("--date", help="Garmin calendar date YYYY-MM-DD")
    p_rec.add_argument("--rhr", default="", help="Resting heart rate (bpm)")
    p_rec.add_argument("--hrv", default="", help="Overnight HRV (ms)")
    p_rec.add_argument("--sleep-hours", default="", help="Sleep duration (hours)")
    p_rec.add_argument("--sleep-score", default="", help="Sleep score")
    p_rec.add_argument("--stress", default="", help="Average stress")
    p_rec.add_argument("--body-battery", default="", help="Body Battery high")
    p_rec.add_argument("--subjective-fatigue", default="", help="Self-reported fatigue")
    p_rec.add_argument("--soreness", default="", help="Self-reported soreness score")
    p_rec.add_argument("--rest-day-feedback", default="", help="Rest day feedback")
    p_rec.add_argument("--plan-adjustment", default="", help="Plan adjustment record")
    p_rec.add_argument("--notes", default="", help="Recovery notes")

    p_st = sub.add_parser("set-status", help="Update current-status.md rolling summary")
    p_st.add_argument("--workspace", default="runner-workspace", help="Workspace directory path")
    p_st.add_argument("--goal", help="Goal & schedule constraints")
    p_st.add_argument("--phase", help="Current training phase")
    p_st.add_argument("--readiness", help="Current readiness / safety status")
    p_st.add_argument("--next-session", help="Next prescribed session")
    p_st.add_argument("--next-state", choices=("Recommended", "Scheduled on Garmin Web", "Synced to Watch", "Completed"), help="4-state workout status")
    p_st.add_argument("--watch-items", help="Active watch items / follow-ups")
    p_st.add_argument("--preferences", help="Long-term runner preferences")
    p_st.add_argument("--updated-at", help="Update date YYYY-MM-DD")

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    ws = Path(args.workspace)

    try:
        if args.command == "init":
            init_workspace(ws, force=args.force)
            print(f"Initialized coaching workspace at {ws}")
            return 0

        if args.command == "log-run":
            if args.from_json:
                counts = _import_runs_from_json(ws, Path(args.from_json))
                print(f"Imported runs: {counts['inserted']} inserted, {counts['updated']} updated")
                return 0
            if not args.date:
                parser.error("log-run requires --date or --from-json.")
            res = upsert_run(
                ws,
                {
                    "date": args.date,
                    "start_time": args.start_time,
                    "activity_id": args.activity_id,
                    "type": args.type,
                    "title": args.title,
                    "distance_km": str(args.distance_km),
                    "duration_min": str(args.duration_min),
                    "avg_pace": str(args.avg_pace),
                    "avg_hr": str(args.avg_hr),
                    "max_hr": str(args.max_hr),
                    "cadence_spm": str(args.cadence_spm),
                    "rpe": str(args.rpe),
                    "in_run_feeling": args.in_run_feeling,
                    "delayed_24h_feedback": args.delayed_24h,
                    "delayed_48h_feedback": args.delayed_48h,
                    "notes": args.notes,
                },
            )
            print(f"Run {res} in {ws / 'running-log.csv'}")
            return 0

        if args.command == "update-feedback":
            if not (args.activity_id or args.start_time or args.date):
                parser.error("update-feedback requires one of --activity-id, --start-time, or --date.")
            update_run_feedback(
                ws,
                activity_id=args.activity_id,
                start_time=args.start_time,
                date=args.date,
                updates={
                    "rpe": str(args.rpe),
                    "in_run_feeling": args.in_run_feeling,
                    "delayed_24h_feedback": args.delayed_24h,
                    "delayed_48h_feedback": args.delayed_48h,
                    "notes": args.notes,
                },
            )
            print(f"Updated feedback in-place in {ws / 'running-log.csv'}")
            return 0

        if args.command == "log-recovery":
            if args.from_json:
                counts = _import_recovery_from_json(ws, Path(args.from_json))
                print(f"Imported recovery days: {counts['inserted']} inserted, {counts['updated']} updated")
                return 0
            if not args.date:
                parser.error("log-recovery requires --date or --from-json.")
            res = upsert_recovery(
                ws,
                {
                    "date": args.date,
                    "resting_hr": str(args.rhr),
                    "hrv_ms": str(args.hrv),
                    "sleep_hours": str(args.sleep_hours),
                    "sleep_score": str(args.sleep_score),
                    "stress_avg": str(args.stress),
                    "body_battery_high": str(args.body_battery),
                    "subjective_fatigue": args.subjective_fatigue,
                    "soreness_score": str(args.soreness),
                    "rest_day_feedback": args.rest_day_feedback,
                    "plan_adjustment": args.plan_adjustment,
                    "notes": args.notes,
                },
            )
            print(f"Recovery {res} in {ws / 'recovery-log.csv'}")
            return 0

        if args.command == "set-status":
            update_status_file(
                ws,
                goal=args.goal,
                phase=args.phase,
                readiness=args.readiness,
                next_session=args.next_session,
                next_state=args.next_state,
                watch_items=args.watch_items,
                preferences=args.preferences,
                updated_at=args.updated_at,
            )
            print(f"Updated {ws / 'current-status.md'}")
            return 0

    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
