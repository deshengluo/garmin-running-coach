#!/usr/bin/env python3
"""
Garmin Running Coach — Quantitative Training & Recovery Analyzer (Pure Python 3 Stdlib)

Parses:
  1. JSON exported by collect_garmin.js
  2. Garmin Connect Activities CSV (English or Chinese headers)
  3. Single-run TCX XML files (all GPS coordinates stripped)

Outputs structured JSON and/or a compact Markdown summary with:
  - 12-week volume, runs, longest run, pace, HR, WoW %
  - ACWR (7d vs 28d rolling distance & duration)
  - Intensity / HR zone distribution (80/20 check)
  - Aerobic Efficiency (EF) trend
  - Recovery baseline deltas (7d vs 28d/90d for RHR, HRV, sleep, stress, body battery)
  - Automated safety gate checks & explicit null/"—" for missing metrics
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


SENSITIVE_KEY_RE = re.compile(
    r"^(lat|lon|lng|latitude|longitude|startlatitude|startlongitude|"
    r"endlatitude|endlongitude|locationname|geopoint|geopolylinedto|"
    r"polyline|encodedpolyline|address|street|city|state|country|"
    r"postalcode|zipcode|email|phonenumber|userprofilename|fullname|"
    r"username|password|token|cookie|sessionid)$",
    re.IGNORECASE,
)

RUNNING_TYPE_KEYWORDS = (
    "running",
    "run",
    "trail",
    "treadmill",
    "track",
    "ultra_run",
    "virtual_run",
    "跑步",
    "越野跑",
    "跑步机",
    "田径场",
    "室内跑",
)

NON_RUNNING_EXCLUSIONS = (
    "cycling",
    "biking",
    "swimming",
    "swim",
    "walking",
    "walk",
    "hiking",
    "hike",
    "strength",
    "yoga",
    "elliptical",
    "rowing",
    "skating",
    "skiing",
    "stair",
    "骑行",
    "游泳",
    "步行",
    "徒步",
    "力量",
    "瑜伽",
    "椭圆机",
    "划船",
)


def strip_sensitive_fields(value: Any) -> Any:
    """Recursively remove GPS coordinates, polylines, addresses, and credentials."""
    if isinstance(value, list):
        return [strip_sensitive_fields(item) for item in value]
    if isinstance(value, dict):
        cleaned: Dict[str, Any] = {}
        for k, v in value.items():
            if SENSITIVE_KEY_RE.match(str(k)):
                continue
            cleaned[k] = strip_sensitive_fields(v)
        return cleaned
    return value


def safe_float(val: Any, decimals: Optional[int] = None) -> Optional[float]:
    if val is None:
        return None
    if isinstance(val, (int, float)):
        if math.isnan(val) or math.isinf(val):
            return None
        f = float(val)
    else:
        s = str(val).strip().replace(",", "")
        if not s or s in {"--", "—", "N/A", "null", "None", "nan"}:
            return None
        # Strip unit suffixes like "km", "bpm", "%"
        s = re.sub(r"\s*(km|m|mi|bpm|spm|h|hr|hrs|%|kcal)$", "", s, flags=re.IGNORECASE)
        try:
            f = float(s)
        except ValueError:
            return None
        if math.isnan(f) or math.isinf(f):
            return None
    if decimals is not None:
        return round(f, decimals)
    return f


def parse_duration_seconds(val: Any) -> Optional[float]:
    """Parse durations like '1:05:30', '42:15', '42:15.4', or numeric seconds."""
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return safe_float(val, 1)
    s = str(val).strip()
    if not s or s in {"--", "—", "N/A"}:
        return None
    if ":" not in s:
        return safe_float(s, 1)
    parts = s.split(":")
    try:
        nums = [float(p) for p in parts]
    except ValueError:
        return None
    if len(nums) == 2:
        return round(nums[0] * 60.0 + nums[1], 1)
    if len(nums) == 3:
        return round(nums[0] * 3600.0 + nums[1] * 60.0 + nums[2], 1)
    return None


def parse_pace_sec_per_km(val: Any, unit: str = "km") -> Optional[float]:
    """Parse pace like '5:32', '5:32 /km', or numeric seconds."""
    if val is None:
        return None
    if isinstance(val, (int, float)):
        sec = safe_float(val, 1)
    else:
        s = str(val).strip()
        if not s or s in {"--", "—", "N/A"}:
            return None
        s = re.sub(r"\s*/\s*(km|mi|公里|英里).*$", "", s, flags=re.IGNORECASE)
        sec = parse_duration_seconds(s)
    if sec is None or sec <= 0:
        return None
    if unit == "mi":
        sec = sec / 1.609344
    return round(sec, 1)


def format_pace(sec_per_km: Optional[float]) -> str:
    if sec_per_km is None or sec_per_km <= 0:
        return "—"
    total_sec = int(round(sec_per_km))
    mins, secs = divmod(total_sec, 60)
    return f"{mins}:{secs:02d} /km"


def format_duration_hms(seconds: Optional[float]) -> str:
    if seconds is None or seconds < 0:
        return "—"
    total = int(round(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def fmt_num(val: Optional[float], decimals: int = 1, suffix: str = "") -> str:
    if val is None:
        return "—"
    if decimals == 0:
        return f"{int(round(val))}{suffix}"
    return f"{val:.{decimals}f}{suffix}"


def parse_iso_datetime(ts: Optional[str]) -> Optional[dt.datetime]:
    if not ts:
        return None
    s = str(ts).strip()
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    # Handle Garmin space separator like '2026-03-30 07:05:00'
    if " " in s and "T" not in s and re.match(r"^\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}", s):
        s = s.replace(" ", "T", 1)
    try:
        return dt.datetime.fromisoformat(s)
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M:%S", "%Y-%m-%d"):
            try:
                return dt.datetime.strptime(s, fmt)
            except ValueError:
                continue
    return None


def parse_date_str(val: Optional[str]) -> Optional[dt.date]:
    if not val:
        return None
    s = str(val).strip()
    m = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})", s)
    if m:
        try:
            return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    parsed = parse_iso_datetime(s)
    return parsed.date() if parsed else None


def is_running_type(type_str: Optional[str]) -> bool:
    if not type_str:
        return True
    low = str(type_str).strip().lower()
    if any(ex in low for ex in NON_RUNNING_EXCLUSIONS):
        return False
    return any(kw in low for kw in RUNNING_TYPE_KEYWORDS)


def normalize_activity(raw: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    act = strip_sensitive_fields(raw)
    act_type = act.get("activity_type") or act.get("activityType") or "running"
    if isinstance(act_type, dict):
        act_type = act_type.get("typeKey") or "running"
    if not is_running_type(str(act_type)):
        return None

    start_local = act.get("start_time_local") or act.get("startTimeLocal")
    start_gmt = act.get("start_time_gmt") or act.get("startTimeGMT")
    date_obj = parse_date_str(act.get("date")) or parse_date_str(start_local) or parse_date_str(start_gmt)
    if date_obj is None:
        return None

    dist_km = safe_float(act.get("distance_km"), 3)
    dist_m = safe_float(act.get("distance_m"), 1)
    if dist_km is None and dist_m is not None:
        dist_km = round(dist_m / 1000.0, 3)
    elif dist_m is None and dist_km is not None:
        dist_m = round(dist_km * 1000.0, 1)

    dur_sec = safe_float(act.get("duration_sec"), 1)
    if dur_sec is None:
        dur_sec = safe_float(act.get("duration"), 1)
    moving_sec = safe_float(act.get("moving_duration_sec"), 1)
    if moving_sec is None:
        moving_sec = safe_float(act.get("movingDuration"), 1)

    pace_sec = safe_float(act.get("avg_pace_sec_per_km"), 1)
    if pace_sec is None and dist_km and dist_km > 0 and dur_sec and dur_sec > 0:
        pace_sec = round(dur_sec / dist_km, 1)

    avg_hr = safe_float(act.get("avg_hr") or act.get("averageHR"), 0)
    max_hr = safe_float(act.get("max_hr") or act.get("maxHR"), 0)
    cadence = safe_float(act.get("avg_cadence_spm") or act.get("averageRunningCadenceInStepsPerMinute"), 0)
    elev = safe_float(act.get("elevation_gain_m") or act.get("elevationGain"), 1)
    calories = safe_float(act.get("calories"), 0)
    aerobic_te = safe_float(act.get("aerobic_te") or act.get("aerobicTrainingEffect"), 2)
    anaerobic_te = safe_float(act.get("anaerobic_te") or act.get("anaerobicTrainingEffect"), 2)

    hr_zones = act.get("hr_zones_sec")
    if isinstance(hr_zones, dict):
        hr_zones = {f"z{i}": safe_float(hr_zones.get(f"z{i}"), 1) or 0.0 for i in range(1, 6)}
    else:
        hr_zones = None

    laps_clean = []
    if isinstance(act.get("laps"), list):
        for idx, lap in enumerate(act["laps"], start=1):
            if not isinstance(lap, dict):
                continue
            l_dist = safe_float(lap.get("distance_m"), 1)
            l_dur = safe_float(lap.get("duration_sec"), 1)
            l_pace = (
                round(l_dur / (l_dist / 1000.0), 1)
                if l_dist and l_dist > 0 and l_dur and l_dur > 0
                else None
            )
            laps_clean.append(
                {
                    "lap_index": int(lap.get("lap_index") or idx),
                    "distance_m": l_dist,
                    "duration_sec": l_dur,
                    "avg_pace_sec_per_km": l_pace,
                    "avg_hr": safe_float(lap.get("avg_hr"), 0),
                    "avg_cadence_spm": safe_float(lap.get("avg_cadence_spm"), 0),
                }
            )

    act_id = act.get("activity_id") or act.get("activityId")
    act_id_str = str(act_id).strip() if act_id not in (None, "") else None

    return {
        "activity_id": act_id_str,
        "activity_name": str(act.get("activity_name") or act.get("activityName") or "Running"),
        "activity_type": str(act_type),
        "start_time_local": start_local,
        "start_time_gmt": start_gmt,
        "date": date_obj.isoformat(),
        "duration_sec": dur_sec,
        "moving_duration_sec": moving_sec,
        "distance_m": dist_m,
        "distance_km": dist_km,
        "avg_pace_sec_per_km": pace_sec,
        "avg_hr": avg_hr,
        "max_hr": max_hr,
        "avg_cadence_spm": cadence,
        "elevation_gain_m": elev,
        "calories": calories,
        "aerobic_te": aerobic_te,
        "anaerobic_te": anaerobic_te,
        "hr_zones_sec": hr_zones,
        "laps": laps_clean,
    }


def deduplicate_activities(activities: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen: Dict[str, Dict[str, Any]] = {}
    for act in activities:
        act_id = act.get("activity_id")
        if act_id:
            key = f"id:{act_id}"
        else:
            ts = act.get("start_time_local") or act.get("start_time_gmt") or act.get("date") or ""
            dt_obj = parse_iso_datetime(ts)
            ts_key = dt_obj.strftime("%Y-%m-%dT%H:%M") if dt_obj else str(ts)[:16]
            dist_key = round(act.get("distance_km") or 0.0, 2)
            key = f"ts:{ts_key}|{dist_key}"

        if key not in seen:
            seen[key] = act
        else:
            # Prefer record with richer details (HR zones / laps)
            existing = seen[key]
            if not existing.get("hr_zones_sec") and act.get("hr_zones_sec"):
                existing["hr_zones_sec"] = act["hr_zones_sec"]
            if not existing.get("laps") and act.get("laps"):
                existing["laps"] = act["laps"]

    return sorted(
        seen.values(),
        key=lambda x: (x.get("date") or "", x.get("start_time_local") or ""),
    )


def deduplicate_recovery(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    by_date: Dict[str, Dict[str, Any]] = {}
    fields = (
        "resting_hr",
        "hrv_overnight_ms",
        "hrv_7d_avg_ms",
        "hrv_status",
        "sleep_hours",
        "sleep_score",
        "body_battery_high",
        "body_battery_low",
        "stress_avg",
        "training_readiness",
    )
    for raw in rows:
        cleaned = strip_sensitive_fields(raw)
        d = parse_date_str(cleaned.get("date") or cleaned.get("calendarDate"))
        if not d:
            continue
        d_str = d.isoformat()
        if d_str not in by_date:
            by_date[d_str] = {"date": d_str, **{f: None for f in fields}}
        target = by_date[d_str]
        for f in fields:
            val = cleaned.get(f)
            if val is not None and val != "":
                target[f] = val if f == "hrv_status" else safe_float(val, 2 if f == "sleep_hours" else 1)
    return [by_date[k] for k in sorted(by_date.keys())]


def load_json_input(path: Path) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any], List[str], str]:
    with path.open("r", encoding="utf-8") as fh:
        data = strip_sensitive_fields(json.load(fh))

    warnings = list(data.get("warnings") or [])
    profile = data.get("athlete_profile") or {}
    source = str(data.get("source") or "garmin_json")
    if data.get("region"):
        source = f"{source} ({data['region']})"

    raw_acts = data.get("activities") if isinstance(data, dict) else data
    if not isinstance(raw_acts, list):
        raw_acts = []
    acts = [a for a in (normalize_activity(x) for x in raw_acts if isinstance(x, dict)) if a is not None]

    raw_rec = data.get("recovery_daily") if isinstance(data, dict) else []
    rec = deduplicate_recovery(raw_rec) if isinstance(raw_rec, list) else []
    return deduplicate_activities(acts), rec, profile, warnings, source


CSV_COLUMN_ALIASES: Dict[str, Tuple[str, ...]] = {
    "activity_type": ("Activity Type", "活动类型", "Type"),
    "date": ("Date", "日期", "Start Time", "开始时间"),
    "title": ("Title", "标题", "Activity Name", "活动名称"),
    "distance": ("Distance", "距离", "Distance (km)", "距离 (公里)"),
    "calories": ("Calories", "卡路里"),
    "time": ("Time", "时间", "Duration", "持续时间", "Moving Time", "移动时间"),
    "avg_hr": ("Avg HR", "平均心率"),
    "max_hr": ("Max HR", "最高心率", "最大心率"),
    "avg_pace": ("Avg Pace", "平均配速"),
    "total_ascent": ("Total Ascent", "总爬升", "Elev Gain", "海拔爬升"),
    "avg_cadence": ("Avg Run Cadence", "平均步频", "平均跑步步频"),
    "aerobic_te": ("Aerobic TE", "有氧训练效果", "有氧效果"),
}


def find_csv_col(headers: List[str], canonical: str) -> Optional[str]:
    aliases = CSV_COLUMN_ALIASES.get(canonical, ())
    lower_map = {h.strip().lower(): h for h in headers}
    for alias in aliases:
        if alias.lower() in lower_map:
            return lower_map[alias.lower()]
    # Substring fallback for headers like "Distance (mi)" or "距离 (km)"
    for alias in aliases:
        al = alias.lower()
        for h_low, h_orig in lower_map.items():
            if h_low.startswith(al):
                return h_orig
    return None


def load_csv_input(path: Path, distance_unit: str = "auto") -> Tuple[List[Dict[str, Any]], List[str]]:
    warnings: List[str] = []
    acts: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            raise ValueError(f"Empty or invalid CSV header in {path}")
        headers = list(reader.fieldnames)

        col_map = {k: find_csv_col(headers, k) for k in CSV_COLUMN_ALIASES}
        dist_col = col_map.get("distance")
        pace_col = col_map.get("avg_pace")

        inferred_unit = distance_unit
        if inferred_unit == "auto":
            header_text = f"{dist_col or ''} {pace_col or ''}".lower()
            if "(mi" in header_text or "英里" in header_text:
                inferred_unit = "mi"
            else:
                inferred_unit = "km"

        for row in reader:
            act_type = row.get(col_map["activity_type"]) if col_map.get("activity_type") else "running"
            if not is_running_type(act_type):
                continue

            date_raw = row.get(col_map["date"]) if col_map.get("date") else None
            dt_obj = parse_iso_datetime(date_raw)
            d_obj = dt_obj.date() if dt_obj else parse_date_str(date_raw)
            if not d_obj:
                continue

            dist_val = safe_float(row.get(dist_col)) if dist_col else None
            if dist_val is not None and inferred_unit == "mi":
                dist_km = round(dist_val * 1.609344, 3)
            else:
                dist_km = round(dist_val, 3) if dist_val is not None else None

            dur_sec = parse_duration_seconds(row.get(col_map["time"])) if col_map.get("time") else None
            pace_sec = parse_pace_sec_per_km(row.get(pace_col), unit=inferred_unit) if pace_col else None
            if pace_sec is None and dist_km and dist_km > 0 and dur_sec and dur_sec > 0:
                pace_sec = round(dur_sec / dist_km, 1)

            norm = normalize_activity(
                {
                    "activity_name": (row.get(col_map["title"]) if col_map.get("title") else None) or "Running",
                    "activity_type": act_type or "running",
                    "start_time_local": dt_obj.isoformat() if dt_obj else d_obj.isoformat(),
                    "date": d_obj.isoformat(),
                    "distance_km": dist_km,
                    "duration_sec": dur_sec,
                    "avg_pace_sec_per_km": pace_sec,
                    "avg_hr": row.get(col_map["avg_hr"]) if col_map.get("avg_hr") else None,
                    "max_hr": row.get(col_map["max_hr"]) if col_map.get("max_hr") else None,
                    "avg_cadence_spm": row.get(col_map["avg_cadence"]) if col_map.get("avg_cadence") else None,
                    "elevation_gain_m": row.get(col_map["total_ascent"]) if col_map.get("total_ascent") else None,
                    "calories": row.get(col_map["calories"]) if col_map.get("calories") else None,
                    "aerobic_te": row.get(col_map["aerobic_te"]) if col_map.get("aerobic_te") else None,
                }
            )
            if norm:
                acts.append(norm)

    warnings.append("CSV export does not include daily RHR, HRV, sleep, or HR zone time breakdowns.")
    return deduplicate_activities(acts), warnings


def _tcx_local_name(tag: str) -> str:
    return tag.split("}", 1)[1] if "}" in tag else tag


def parse_tz_offset(offset_str: Optional[str]) -> Optional[dt.timezone]:
    if not offset_str:
        return None
    s = offset_str.strip()
    if s.upper() in ("Z", "UTC"):
        return dt.timezone.utc
    m = re.match(r"^([+-])(\d{1,2}):?(\d{2})$", s)
    if not m:
        raise ValueError(f"Invalid --tz-offset '{offset_str}'. Expected format like +08:00 or -05:00.")
    sign = 1 if m.group(1) == "+" else -1
    hours, mins = int(m.group(2)), int(m.group(3))
    if hours > 23 or mins > 59:
        raise ValueError(f"Out-of-range --tz-offset '{offset_str}'.")
    return dt.timezone(dt.timedelta(hours=sign * hours, minutes=sign * mins))


def load_tcx_input(path: Path, tz_offset: Optional[dt.timezone] = None) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Parse a single TCX file, stripping all GPS Position/Latitude/Longitude nodes."""
    warnings: List[str] = []
    tree = ET.parse(path)
    root = tree.getroot()

    activities: List[Dict[str, Any]] = []

    for elem in root.iter():
        if _tcx_local_name(elem.tag) != "Activity":
            continue
        sport = elem.attrib.get("Sport", "Running")
        if not is_running_type(sport):
            continue

        start_id: Optional[str] = None
        laps: List[Dict[str, Any]] = []
        total_dist_m = 0.0
        total_dur_sec = 0.0
        total_cal = 0.0
        hr_weighted_sum = 0.0
        hr_weight_dur = 0.0
        max_hr = 0.0
        cad_weighted_sum = 0.0
        cad_weight_dur = 0.0
        elev_gain = 0.0
        prev_alt: Optional[float] = None

        lap_idx = 0
        for child in elem:
            cname = _tcx_local_name(child.tag)
            if cname == "Id" and child.text:
                start_id = child.text.strip()
            elif cname == "Lap":
                lap_idx += 1
                lap_start = child.attrib.get("StartTime")
                if not start_id and lap_start:
                    start_id = lap_start

                l_dur = 0.0
                l_dist = 0.0
                l_cal = 0.0
                l_avg_hr: Optional[float] = None
                l_max_hr: Optional[float] = None
                l_ext_cad: Optional[float] = None
                l_hr_samples: List[float] = []
                l_cad_samples: List[float] = []

                for lchild in child:
                    lc = _tcx_local_name(lchild.tag)
                    if lc == "TotalTimeSeconds" and lchild.text:
                        l_dur = safe_float(lchild.text) or 0.0
                    elif lc == "DistanceMeters" and lchild.text:
                        l_dist = safe_float(lchild.text) or 0.0
                    elif lc == "Calories" and lchild.text:
                        l_cal = safe_float(lchild.text) or 0.0
                    elif lc == "AverageHeartRateBpm":
                        for sub in lchild:
                            if _tcx_local_name(sub.tag) == "Value" and sub.text:
                                l_avg_hr = safe_float(sub.text, 0)
                    elif lc == "MaximumHeartRateBpm":
                        for sub in lchild:
                            if _tcx_local_name(sub.tag) == "Value" and sub.text:
                                l_max_hr = safe_float(sub.text, 0)
                    elif lc == "Extensions":
                        for ext in lchild.iter():
                            if _tcx_local_name(ext.tag) == "AvgRunCadence" and ext.text:
                                rc = safe_float(ext.text)
                                if rc and rc > 0:
                                    l_ext_cad = round(rc * 2.0 if rc < 130 else rc, 0)
                    elif lc == "Track":
                        for tp in lchild:
                            if _tcx_local_name(tp.tag) != "Trackpoint":
                                continue
                            # Intentionally ignore <Position> (LatitudeDegrees/LongitudeDegrees)
                            for tp_child in tp:
                                tpn = _tcx_local_name(tp_child.tag)
                                if tpn == "AltitudeMeters" and tp_child.text:
                                    alt = safe_float(tp_child.text)
                                    if alt is not None:
                                        if prev_alt is not None and alt > prev_alt:
                                            elev_gain += alt - prev_alt
                                        prev_alt = alt
                                elif tpn == "HeartRateBpm":
                                    for sub in tp_child:
                                        if _tcx_local_name(sub.tag) == "Value" and sub.text:
                                            v = safe_float(sub.text)
                                            if v and v > 0:
                                                l_hr_samples.append(v)
                                elif tpn == "Cadence" and tp_child.text:
                                    c = safe_float(tp_child.text)
                                    if c and c > 0:
                                        # TCX cycling/running cadence is often single-foot RPM; convert < 130 to SPM
                                        l_cad_samples.append(c * 2.0 if c < 130 else c)
                                elif tpn == "Extensions":
                                    for ext in tp_child.iter():
                                        if _tcx_local_name(ext.tag) == "RunCadence" and ext.text:
                                            rc = safe_float(ext.text)
                                            if rc and rc > 0:
                                                l_cad_samples.append(rc * 2.0 if rc < 130 else rc)

                if l_avg_hr is None and l_hr_samples:
                    l_avg_hr = round(sum(l_hr_samples) / len(l_hr_samples), 0)
                if l_max_hr is None and l_hr_samples:
                    l_max_hr = round(max(l_hr_samples), 0)
                l_avg_cad = (
                    l_ext_cad
                    if l_ext_cad is not None
                    else (round(sum(l_cad_samples) / len(l_cad_samples), 0) if l_cad_samples else None)
                )

                total_dist_m += l_dist
                total_dur_sec += l_dur
                total_cal += l_cal
                if l_avg_hr and l_dur > 0:
                    hr_weighted_sum += l_avg_hr * l_dur
                    hr_weight_dur += l_dur
                if l_max_hr and l_max_hr > max_hr:
                    max_hr = l_max_hr
                if l_avg_cad and l_dur > 0:
                    cad_weighted_sum += l_avg_cad * l_dur
                    cad_weight_dur += l_dur

                laps.append(
                    {
                        "lap_index": lap_idx,
                        "distance_m": round(l_dist, 1),
                        "duration_sec": round(l_dur, 1),
                        "avg_hr": l_avg_hr,
                        "avg_cadence_spm": l_avg_cad,
                    }
                )

        dt_obj = parse_iso_datetime(start_id)
        start_gmt = start_id if (dt_obj and dt_obj.tzinfo is not None and dt_obj.utcoffset() == dt.timedelta(0)) else None
        if dt_obj and dt_obj.tzinfo is not None and tz_offset is not None:
            dt_local = dt_obj.astimezone(tz_offset)
            start_local = dt_local.isoformat()
            date_str = dt_local.date().isoformat()
        else:
            start_local = start_id
            date_str = dt_obj.date().isoformat() if dt_obj else dt.date.today().isoformat()
        avg_hr = round(hr_weighted_sum / hr_weight_dur, 0) if hr_weight_dur > 0 else None
        avg_cad = round(cad_weighted_sum / cad_weight_dur, 0) if cad_weight_dur > 0 else None

        norm = normalize_activity(
            {
                "activity_name": f"{sport} (TCX)",
                "activity_type": sport.lower(),
                "start_time_local": start_local,
                "start_time_gmt": start_gmt,
                "date": date_str,
                "distance_m": round(total_dist_m, 1),
                "duration_sec": round(total_dur_sec, 1),
                "avg_hr": avg_hr,
                "max_hr": max_hr if max_hr > 0 else None,
                "avg_cadence_spm": avg_cad,
                "elevation_gain_m": round(elev_gain, 1) if prev_alt is not None else None,
                "calories": round(total_cal, 0) if total_cal > 0 else None,
                "laps": laps,
            }
        )
        if norm:
            activities.append(norm)

    warnings.append("TCX single-run summary (GPS coordinates stripped; daily recovery metrics not included).")
    return deduplicate_activities(activities), warnings


def compute_ef(act: Dict[str, Any]) -> Optional[float]:
    dur = act.get("duration_sec")
    dist_m = act.get("distance_m")
    hr = act.get("avg_hr")
    if not dur or dur < 900 or not dist_m or dist_m <= 0 or not hr or hr <= 0:
        return None
    speed_m_per_min = dist_m / (dur / 60.0)
    return round(speed_m_per_min / hr, 3)


def compute_weekly_series(
    activities: List[Dict[str, Any]], as_of: dt.date, weeks: int
) -> List[Dict[str, Any]]:
    # Monday of the week containing as_of
    current_monday = as_of - dt.timedelta(days=as_of.weekday())
    start_monday = current_monday - dt.timedelta(days=(weeks - 1) * 7)

    buckets: List[Dict[str, Any]] = []
    bucket_map: Dict[dt.date, Dict[str, Any]] = {}
    for i in range(weeks):
        wk_start = start_monday + dt.timedelta(days=i * 7)
        wk_end = wk_start + dt.timedelta(days=6)
        iso_year, iso_week, _ = wk_start.isocalendar()
        entry = {
            "week_label": f"{iso_year}-W{iso_week:02d}",
            "week_start": wk_start.isoformat(),
            "week_end": wk_end.isoformat(),
            "is_partial_week": (wk_start == current_monday and as_of < wk_end),
            "runs": 0,
            "distance_km": 0.0,
            "duration_min": 0.0,
            "longest_run_km": 0.0,
            "avg_pace_sec_per_km": None,
            "avg_hr": None,
            "aerobic_efficiency": None,
            "wow_distance_delta_pct": None,
            "_dur_with_dist_sec": 0.0,
            "_dist_with_dur_km": 0.0,
            "_hr_sum": 0.0,
            "_hr_dur": 0.0,
            "_ef_sum": 0.0,
            "_ef_dur": 0.0,
        }
        buckets.append(entry)
        bucket_map[wk_start] = entry

    for act in activities:
        d = parse_date_str(act.get("date"))
        if not d or d > as_of:
            continue
        wk_start = d - dt.timedelta(days=d.weekday())
        b = bucket_map.get(wk_start)
        if not b:
            continue
        b["runs"] += 1
        dist_km = act.get("distance_km") or 0.0
        dur_sec = act.get("duration_sec") or 0.0
        b["distance_km"] += dist_km
        b["duration_min"] += dur_sec / 60.0
        if dist_km > b["longest_run_km"]:
            b["longest_run_km"] = dist_km
        if dist_km > 0 and dur_sec > 0:
            b["_dist_with_dur_km"] += dist_km
            b["_dur_with_dist_sec"] += dur_sec
        if act.get("avg_hr") and dur_sec > 0:
            b["_hr_sum"] += act["avg_hr"] * dur_sec
            b["_hr_dur"] += dur_sec
        ef = compute_ef(act)
        if ef is not None and dur_sec > 0:
            b["_ef_sum"] += ef * dur_sec
            b["_ef_dur"] += dur_sec

    prev_dist: Optional[float] = None
    for b in buckets:
        b["distance_km"] = round(b["distance_km"], 2)
        b["duration_min"] = round(b["duration_min"], 1)
        b["longest_run_km"] = round(b["longest_run_km"], 2)
        if b["_dist_with_dur_km"] > 0 and b["_dur_with_dist_sec"] > 0:
            b["avg_pace_sec_per_km"] = round(b["_dur_with_dist_sec"] / b["_dist_with_dur_km"], 1)
        if b["_hr_dur"] > 0:
            b["avg_hr"] = round(b["_hr_sum"] / b["_hr_dur"], 0)
        if b["_ef_dur"] > 0:
            b["aerobic_efficiency"] = round(b["_ef_sum"] / b["_ef_dur"], 3)
        if prev_dist is not None and prev_dist > 0:
            b["wow_distance_delta_pct"] = round(((b["distance_km"] - prev_dist) / prev_dist) * 100.0, 1)
        prev_dist = b["distance_km"]
        for k in list(b.keys()):
            if k.startswith("_"):
                del b[k]

    return buckets


def compute_monthly_series(
    activities: List[Dict[str, Any]], as_of: dt.date, months: int = 12
) -> List[Dict[str, Any]]:
    # Build chronological list of last `months` YYYY-MM buckets ending at as_of's month
    ym_list: List[Tuple[int, int]] = []
    y, m = as_of.year, as_of.month
    for _ in range(months):
        ym_list.append((y, m))
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    ym_list.reverse()

    buckets: List[Dict[str, Any]] = []
    bucket_map: Dict[str, Dict[str, Any]] = {}
    for yr, mo in ym_list:
        key = f"{yr:04d}-{mo:02d}"
        entry = {
            "month": key,
            "runs": 0,
            "distance_km": 0.0,
            "duration_hours": 0.0,
            "longest_run_km": 0.0,
            "avg_pace_sec_per_km": None,
            "avg_hr": None,
            "_dur_with_dist_sec": 0.0,
            "_dist_with_dur_km": 0.0,
            "_hr_sum": 0.0,
            "_hr_dur": 0.0,
        }
        buckets.append(entry)
        bucket_map[key] = entry

    for act in activities:
        d = parse_date_str(act.get("date"))
        if not d or d > as_of:
            continue
        b = bucket_map.get(f"{d.year:04d}-{d.month:02d}")
        if not b:
            continue
        b["runs"] += 1
        dist_km = act.get("distance_km") or 0.0
        dur_sec = act.get("duration_sec") or 0.0
        b["distance_km"] += dist_km
        b["duration_hours"] += dur_sec / 3600.0
        if dist_km > b["longest_run_km"]:
            b["longest_run_km"] = dist_km
        if dist_km > 0 and dur_sec > 0:
            b["_dist_with_dur_km"] += dist_km
            b["_dur_with_dist_sec"] += dur_sec
        if act.get("avg_hr") and dur_sec > 0:
            b["_hr_sum"] += act["avg_hr"] * dur_sec
            b["_hr_dur"] += dur_sec

    for b in buckets:
        b["distance_km"] = round(b["distance_km"], 2)
        b["duration_hours"] = round(b["duration_hours"], 2)
        b["longest_run_km"] = round(b["longest_run_km"], 2)
        if b["_dist_with_dur_km"] > 0 and b["_dur_with_dist_sec"] > 0:
            b["avg_pace_sec_per_km"] = round(b["_dur_with_dist_sec"] / b["_dist_with_dur_km"], 1)
        if b["_hr_dur"] > 0:
            b["avg_hr"] = round(b["_hr_sum"] / b["_hr_dur"], 0)
        for k in list(b.keys()):
            if k.startswith("_"):
                del b[k]

    return buckets


def compute_acwr(activities: List[Dict[str, Any]], as_of: dt.date) -> Dict[str, Any]:
    start_7d = as_of - dt.timedelta(days=6)
    prev_7d_start = as_of - dt.timedelta(days=13)
    prev_7d_end = as_of - dt.timedelta(days=7)
    start_28d = as_of - dt.timedelta(days=27)

    dist_7d = 0.0
    dur_7d = 0.0
    runs_7d = 0
    dist_prev_7d = 0.0
    dist_28d = 0.0
    dur_28d = 0.0
    runs_28d = 0

    for act in activities:
        d = parse_date_str(act.get("date"))
        if not d or d > as_of:
            continue
        dist = act.get("distance_km") or 0.0
        dur_min = (act.get("duration_sec") or 0.0) / 60.0
        if start_7d <= d <= as_of:
            dist_7d += dist
            dur_7d += dur_min
            runs_7d += 1
        if prev_7d_start <= d <= prev_7d_end:
            dist_prev_7d += dist
        if start_28d <= d <= as_of:
            dist_28d += dist
            dur_28d += dur_min
            runs_28d += 1

    chronic_dist_wk = dist_28d / 4.0
    chronic_dur_wk = dur_28d / 4.0
    acwr_dist = round(dist_7d / chronic_dist_wk, 2) if chronic_dist_wk > 0 else None
    acwr_dur = round(dur_7d / chronic_dur_wk, 2) if chronic_dur_wk > 0 else None

    return {
        "window_7d": f"{start_7d.isoformat()}..{as_of.isoformat()}",
        "window_28d": f"{start_28d.isoformat()}..{as_of.isoformat()}",
        "runs_7d": runs_7d,
        "runs_28d": runs_28d,
        "acute_distance_km_7d": round(dist_7d, 2),
        "prev_7d_distance_km": round(dist_prev_7d, 2),
        "chronic_distance_weekly_avg_28d_km": round(chronic_dist_wk, 2),
        "acwr_distance": acwr_dist,
        "acute_duration_min_7d": round(dur_7d, 1),
        "chronic_duration_weekly_avg_28d_min": round(chronic_dur_wk, 1),
        "acwr_duration": acwr_dur,
    }


def compute_intensity_distribution(
    activities: List[Dict[str, Any]],
    as_of: dt.date,
    profile: Dict[str, Any],
    max_hr_override: Optional[int] = None,
) -> Dict[str, Any]:
    start_90d = as_of - dt.timedelta(days=89)
    relevant = [
        a for a in activities if (d := parse_date_str(a.get("date"))) and start_90d <= d <= as_of
    ]

    # Method 1: Measured per-activity HR zones
    zone_totals = {"z1": 0.0, "z2": 0.0, "z3": 0.0, "z4": 0.0, "z5": 0.0}
    runs_with_zones = 0
    for act in relevant:
        hz = act.get("hr_zones_sec")
        if isinstance(hz, dict) and sum(hz.values()) > 0:
            runs_with_zones += 1
            for k in zone_totals:
                zone_totals[k] += float(hz.get(k) or 0.0)

    total_zone_sec = sum(zone_totals.values())
    if total_zone_sec > 0:
        easy_sec = zone_totals["z1"] + zone_totals["z2"]
        mod_sec = zone_totals["z3"]
        hard_sec = zone_totals["z4"] + zone_totals["z5"]
        return {
            "source": "measured_hr_zones",
            "runs_covered": runs_with_zones,
            "total_runs_in_window": len(relevant),
            "easy_pct": round(easy_sec / total_zone_sec * 100.0, 1),
            "moderate_pct": round(mod_sec / total_zone_sec * 100.0, 1),
            "hard_pct": round(hard_sec / total_zone_sec * 100.0, 1),
            "zones_sec": {k: round(v, 1) for k, v in zone_totals.items()},
        }

    # Method 2: Estimate from activity avg_hr vs max_hr
    est_max_hr: Optional[float] = float(max_hr_override) if max_hr_override else None
    if est_max_hr is None and profile.get("lactate_threshold_hr"):
        est_max_hr = float(profile["lactate_threshold_hr"]) / 0.89
    if est_max_hr is None:
        observed_max = [a["max_hr"] for a in relevant if a.get("max_hr") and a["max_hr"] >= 145]
        if observed_max:
            est_max_hr = float(max(observed_max))

    if est_max_hr and est_max_hr > 120:
        easy_sec = 0.0
        mod_sec = 0.0
        hard_sec = 0.0
        covered = 0
        for act in relevant:
            hr = act.get("avg_hr")
            dur = act.get("duration_sec") or 0.0
            if not hr or dur <= 0:
                continue
            covered += 1
            ratio = hr / est_max_hr
            if ratio <= 0.78:
                easy_sec += dur
            elif ratio <= 0.87:
                mod_sec += dur
            else:
                hard_sec += dur
        tot = easy_sec + mod_sec + hard_sec
        if tot > 0:
            return {
                "source": "estimated_from_activity_avg_hr",
                "reference_max_hr": round(est_max_hr, 0),
                "runs_covered": covered,
                "total_runs_in_window": len(relevant),
                "easy_pct": round(easy_sec / tot * 100.0, 1),
                "moderate_pct": round(mod_sec / tot * 100.0, 1),
                "hard_pct": round(hard_sec / tot * 100.0, 1),
                "zones_sec": None,
            }

    return {
        "source": "unavailable",
        "runs_covered": 0,
        "total_runs_in_window": len(relevant),
        "easy_pct": None,
        "moderate_pct": None,
        "hard_pct": None,
        "zones_sec": None,
    }


def compute_ef_trend(activities: List[Dict[str, Any]], as_of: dt.date) -> Dict[str, Any]:
    recent_start = as_of - dt.timedelta(days=27)
    base_start = as_of - dt.timedelta(days=89)

    recent_efs: List[float] = []
    base_efs: List[float] = []
    series: List[Dict[str, Any]] = []

    for act in activities:
        d = parse_date_str(act.get("date"))
        if not d or d > as_of or d < base_start:
            continue
        ef = compute_ef(act)
        if ef is None:
            continue
        series.append(
            {
                "date": d.isoformat(),
                "ef": ef,
                "avg_hr": act.get("avg_hr"),
                "avg_pace_sec_per_km": act.get("avg_pace_sec_per_km"),
            }
        )
        if d >= recent_start:
            recent_efs.append(ef)
        else:
            base_efs.append(ef)

    recent_avg = round(sum(recent_efs) / len(recent_efs), 3) if recent_efs else None
    base_avg = round(sum(base_efs) / len(base_efs), 3) if base_efs else None
    delta_pct = (
        round(((recent_avg - base_avg) / base_avg) * 100.0, 1)
        if recent_avg is not None and base_avg is not None and base_avg > 0
        else None
    )

    return {
        "qualifying_runs": len(series),
        "recent_28d_ef_avg": recent_avg,
        "prior_62d_ef_avg": base_avg,
        "ef_delta_pct": delta_pct,
        "series": series[-20:],  # Keep recent 20 points for compact charting
    }


def compute_recovery_baselines(recovery: List[Dict[str, Any]], as_of: dt.date) -> Dict[str, Any]:
    metrics = (
        ("resting_hr", 1),
        ("hrv_overnight_ms", 1),
        ("sleep_hours", 2),
        ("sleep_score", 1),
        ("stress_avg", 1),
        ("body_battery_high", 1),
        ("training_readiness", 1),
    )

    start_7d = as_of - dt.timedelta(days=6)
    start_28d = as_of - dt.timedelta(days=27)
    start_90d = as_of - dt.timedelta(days=89)
    start_365d = as_of - dt.timedelta(days=364)

    filtered = [
        (d, row)
        for row in recovery
        if (d := parse_date_str(row.get("date"))) is not None and start_365d <= d <= as_of
    ]
    filtered.sort(key=lambda item: item[0])

    summary: Dict[str, Any] = {}
    for key, decimals in metrics:
        vals_7d = [row[key] for d, row in filtered if d >= start_7d and row.get(key) is not None]
        vals_prior_21d = [
            row[key] for d, row in filtered if start_28d <= d < start_7d and row.get(key) is not None
        ]
        vals_28d = [row[key] for d, row in filtered if d >= start_28d and row.get(key) is not None]
        vals_90d = [row[key] for d, row in filtered if d >= start_90d and row.get(key) is not None]
        vals_365d = [row[key] for _, row in filtered if row.get(key) is not None]
        latest_pair = next(
            ((d.isoformat(), row[key]) for d, row in reversed(filtered) if row.get(key) is not None),
            (None, None),
        )

        avg_7d = round(sum(vals_7d) / len(vals_7d), decimals) if vals_7d else None
        avg_prior_21d = round(sum(vals_prior_21d) / len(vals_prior_21d), decimals) if vals_prior_21d else None
        avg_28d = round(sum(vals_28d) / len(vals_28d), decimals) if vals_28d else None
        avg_90d = round(sum(vals_90d) / len(vals_90d), decimals) if vals_90d else None
        avg_365d = round(sum(vals_365d) / len(vals_365d), decimals) if vals_365d else None

        delta_28d = round(avg_7d - avg_28d, decimals) if avg_7d is not None and avg_28d is not None else None
        delta_28d_pct = (
            round(((avg_7d - avg_28d) / avg_28d) * 100.0, 1)
            if avg_7d is not None and avg_28d is not None and avg_28d > 0
            else None
        )
        delta_prior_21d = (
            round(avg_7d - avg_prior_21d, decimals)
            if avg_7d is not None and avg_prior_21d is not None
            else None
        )
        delta_prior_21d_pct = (
            round(((avg_7d - avg_prior_21d) / avg_prior_21d) * 100.0, 1)
            if avg_7d is not None and avg_prior_21d is not None and avg_prior_21d > 0
            else None
        )
        delta_90d = round(avg_7d - avg_90d, decimals) if avg_7d is not None and avg_90d is not None else None

        summary[key] = {
            "latest": latest_pair[1],
            "latest_date": latest_pair[0],
            "avg_7d": avg_7d,
            "n_7d": len(vals_7d),
            "avg_prior_21d": avg_prior_21d,
            "avg_28d": avg_28d,
            "n_28d": len(vals_28d),
            "avg_90d": avg_90d,
            "n_90d": len(vals_90d),
            "avg_365d": avg_365d,
            "n_365d": len(vals_365d),
            "delta_7d_vs_prior_21d": delta_prior_21d,
            "delta_7d_vs_prior_21d_pct": delta_prior_21d_pct,
            "delta_7d_vs_28d": delta_28d,
            "delta_7d_vs_28d_pct": delta_28d_pct,
            "delta_7d_vs_90d": delta_90d,
        }

    return summary


def evaluate_safety_flags(
    acwr: Dict[str, Any], recovery_summary: Dict[str, Any], intensity: Dict[str, Any]
) -> List[Dict[str, str]]:
    flags: List[Dict[str, str]] = []

    acwr_dist = acwr.get("acwr_distance")
    if acwr_dist is not None:
        if acwr_dist > 1.50:
            flags.append(
                {
                    "level": "HIGH",
                    "code": "ACWR_SPIKE",
                    "message": f"7d/28d distance ACWR is {acwr_dist:.2f} (> 1.50). Cut intensity and reduce volume.",
                }
            )
        elif acwr_dist > 1.30:
            flags.append(
                {
                    "level": "CAUTION",
                    "code": "ACWR_ELEVATED",
                    "message": f"7d/28d distance ACWR is {acwr_dist:.2f} (> 1.30). Hold volume steady before adding load.",
                }
            )

    rhr_delta = recovery_summary.get("resting_hr", {}).get("delta_7d_vs_28d")
    hrv_delta_pct = recovery_summary.get("hrv_overnight_ms", {}).get("delta_7d_vs_28d_pct")

    if rhr_delta is not None and rhr_delta >= 5.0 and hrv_delta_pct is not None and hrv_delta_pct <= -15.0:
        flags.append(
            {
                "level": "HIGH",
                "code": "AUTONOMIC_FATIGUE",
                "message": f"7d RHR +{rhr_delta:.1f} bpm paired with HRV {hrv_delta_pct:.1f}% vs 28d baseline. Switch to easy/rest.",
            }
        )
    else:
        if rhr_delta is not None and rhr_delta >= 4.0:
            flags.append(
                {
                    "level": "CAUTION",
                    "code": "RHR_ELEVATED",
                    "message": f"7d resting HR is +{rhr_delta:.1f} bpm above 28d baseline.",
                }
            )
        if hrv_delta_pct is not None and hrv_delta_pct <= -15.0:
            flags.append(
                {
                    "level": "CAUTION",
                    "code": "HRV_SUPPRESSED",
                    "message": f"7d overnight HRV is {hrv_delta_pct:.1f}% below 28d baseline.",
                }
            )

    sleep_7d = recovery_summary.get("sleep_hours", {}).get("avg_7d")
    if sleep_7d is not None and sleep_7d < 6.0:
        flags.append(
            {
                "level": "CAUTION",
                "code": "SLEEP_DEFICIT",
                "message": f"7d sleep average is {sleep_7d:.2f} h (< 6.0 h). Avoid high-intensity intervals.",
            }
        )

    easy_pct = intensity.get("easy_pct")
    if easy_pct is not None and easy_pct < 65.0:
        flags.append(
            {
                "level": "CAUTION",
                "code": "INTENSITY_IMBALANCE",
                "message": f"Easy Z1-Z2 share is {easy_pct:.1f}% (< 65%); shift more volume toward easy aerobic running.",
            }
        )

    return flags


def compute_body_metrics(
    profile: Dict[str, Any],
    as_of: dt.date,
    height_cm_override: Optional[float] = None,
    weight_kg_override: Optional[float] = None,
    weight_date_override: Optional[str] = None,
    stale_days_threshold: int = 30,
) -> Dict[str, Any]:
    """Evaluate height, weight freshness (<= 30 days), BMI, and whether to ask the runner."""
    height_cm = safe_float(profile.get("height_cm"), 1)
    height_source = "garmin_profile" if height_cm is not None else None
    if height_cm_override is not None and 80.0 <= height_cm_override <= 250.0:
        height_cm = round(float(height_cm_override), 1)
        height_source = "user_self_reported"

    weight_kg = safe_float(profile.get("weight_kg"), 2)
    weight_date_str = profile.get("weight_date")
    weight_source = profile.get("weight_source") or ("garmin_weigh_in" if weight_kg is not None and weight_date_str else None)

    if weight_kg_override is not None and 20.0 <= weight_kg_override <= 300.0:
        weight_kg = round(float(weight_kg_override), 2)
        weight_date_str = weight_date_override or as_of.isoformat()
        weight_source = "user_self_reported"

    weight_date_obj = parse_date_str(weight_date_str)
    weight_age_days: Optional[int] = None
    if weight_date_obj is not None:
        weight_age_days = max(0, (as_of - weight_date_obj).days)

    weight_is_stale = (
        weight_kg is None
        or weight_date_obj is None
        or (weight_age_days is not None and weight_age_days > stale_days_threshold)
    )
    needs_height = height_cm is None
    needs_user_input = needs_height or weight_is_stale

    reasons: List[str] = []
    if needs_height:
        reasons.append("height missing in Garmin data")
    if weight_kg is None:
        reasons.append("weight missing in Garmin data")
    elif weight_date_obj is None:
        reasons.append("only undated static profile weight found (unknown recency)")
    elif weight_age_days is not None and weight_age_days > stale_days_threshold:
        reasons.append(f"latest Garmin weight ({weight_date_obj.isoformat()}) is {weight_age_days} days old (> {stale_days_threshold} days)")

    bmi: Optional[float] = None
    if height_cm is not None and height_cm > 0 and weight_kg is not None and weight_kg > 0:
        h_m = height_cm / 100.0
        bmi = round(weight_kg / (h_m * h_m), 1)

    return {
        "height_cm": height_cm,
        "height_source": height_source,
        "weight_kg": weight_kg,
        "weight_date": weight_date_obj.isoformat() if weight_date_obj else None,
        "weight_age_days": weight_age_days,
        "weight_source": weight_source,
        "bmi": bmi,
        "stale_threshold_days": stale_days_threshold,
        "weight_is_stale": weight_is_stale,
        "needs_user_height_weight": needs_user_input,
        "prompt_reason": "; ".join(reasons) if reasons else None,
    }


def build_analysis(
    activities: List[Dict[str, Any]],
    recovery: List[Dict[str, Any]],
    profile: Dict[str, Any],
    warnings: List[str],
    source: str,
    weeks: int = 12,
    as_of_str: Optional[str] = None,
    max_hr_override: Optional[int] = None,
    include_laps: bool = False,
    height_cm_override: Optional[float] = None,
    weight_kg_override: Optional[float] = None,
    weight_date_override: Optional[str] = None,
) -> Dict[str, Any]:
    all_dates: List[dt.date] = []
    for a in activities:
        if d := parse_date_str(a.get("date")):
            all_dates.append(d)
    for r in recovery:
        if d := parse_date_str(r.get("date")):
            all_dates.append(d)

    if as_of_str:
        as_of = parse_date_str(as_of_str)
        if not as_of:
            raise ValueError(f"Invalid --as-of date: {as_of_str}")
    elif all_dates:
        as_of = max(all_dates)
    else:
        as_of = dt.date.today()

    window_start_90d = as_of - dt.timedelta(days=89)
    window_start_365d = as_of - dt.timedelta(days=364)
    in_window_acts = [
        a for a in activities if (d := parse_date_str(a.get("date"))) is not None and d <= as_of
    ]
    acts_90d = [
        a for a in in_window_acts if (d := parse_date_str(a.get("date"))) is not None and d >= window_start_90d
    ]
    acts_365d = [
        a for a in in_window_acts if (d := parse_date_str(a.get("date"))) is not None and d >= window_start_365d
    ]

    def _summarize_runs(run_list: List[Dict[str, Any]]) -> Dict[str, Any]:
        tot_dist = round(sum(a.get("distance_km") or 0.0 for a in run_list), 2)
        tot_dur_sec = sum(a.get("duration_sec") or 0.0 for a in run_list)
        tot_dur_hrs = round(tot_dur_sec / 3600.0, 2)
        longest = round(max((a.get("distance_km") or 0.0 for a in run_list), default=0.0), 2)
        pace = round(tot_dur_sec / tot_dist, 1) if tot_dist > 0 and tot_dur_sec > 0 else None
        hr_list = [a for a in run_list if a.get("avg_hr") and (a.get("duration_sec") or 0) > 0]
        hr_avg = (
            round(
                sum(a["avg_hr"] * a["duration_sec"] for a in hr_list)
                / sum(a["duration_sec"] for a in hr_list),
                0,
            )
            if hr_list
            else None
        )
        return {
            "total_runs": len(run_list),
            "total_distance_km": tot_dist,
            "total_duration_hours": tot_dur_hrs,
            "longest_run_km": longest,
            "avg_pace_sec_per_km": pace,
            "avg_hr": hr_avg,
        }

    summary_90d = _summarize_runs(acts_90d)
    summary_365d = _summarize_runs(acts_365d)
    summary_365d["avg_monthly_distance_km"] = round(summary_365d["total_distance_km"] / 12.0, 1)

    monthly = compute_monthly_series(in_window_acts, as_of=as_of, months=12)
    weekly = compute_weekly_series(in_window_acts, as_of=as_of, weeks=weeks)
    acwr = compute_acwr(in_window_acts, as_of=as_of)
    intensity = compute_intensity_distribution(in_window_acts, as_of=as_of, profile=profile, max_hr_override=max_hr_override)
    ef_trend = compute_ef_trend(in_window_acts, as_of=as_of)
    rec_summary = compute_recovery_baselines(recovery, as_of=as_of)
    body_metrics = compute_body_metrics(
        profile=profile,
        as_of=as_of,
        height_cm_override=height_cm_override,
        weight_kg_override=weight_kg_override,
        weight_date_override=weight_date_override,
    )
    safety_flags = evaluate_safety_flags(acwr, rec_summary, intensity)

    recent_runs = []
    for a in acts_365d[-15:]:
        entry = {k: v for k, v in a.items() if k != "laps"}
        if include_laps:
            entry["laps"] = a.get("laps", [])
        recent_runs.append(entry)

    recent_recovery = [
        row
        for row in recovery
        if (d := parse_date_str(row.get("date"))) is not None and window_start_365d <= d <= as_of
    ][-30:]

    return strip_sensitive_fields(
        {
            "schema_version": "1.1",
            "generated_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
            "source": source,
            "as_of_date": as_of.isoformat(),
            "date_range_365d": {"start": window_start_365d.isoformat(), "end": as_of.isoformat()},
            "date_range_90d": {"start": window_start_90d.isoformat(), "end": as_of.isoformat()},
            "warnings": warnings,
            "athlete_profile": {
                "vo2max_running": profile.get("vo2max_running"),
                "lactate_threshold_hr": profile.get("lactate_threshold_hr"),
                "lactate_threshold_pace_sec_per_km": profile.get("lactate_threshold_pace_sec_per_km"),
                "training_status": profile.get("training_status"),
                "acute_load": profile.get("acute_load"),
                "chronic_load": profile.get("chronic_load"),
                "load_ratio": profile.get("load_ratio"),
                "height_cm": body_metrics["height_cm"],
                "weight_kg": body_metrics["weight_kg"],
                "weight_date": body_metrics["weight_date"],
            },
            "body_metrics": body_metrics,
            "summary_365d": summary_365d,
            "summary_90d": summary_90d,
            "acwr": acwr,
            "intensity_distribution": intensity,
            "aerobic_efficiency": ef_trend,
            "monthly_breakdown": monthly,
            "weekly_breakdown": weekly,
            "recovery_summary": rec_summary,
            "recent_recovery": recent_recovery,
            "safety_flags": safety_flags,
            "recent_activities": recent_runs,
        }
    )


def render_markdown_summary(analysis: Dict[str, Any], include_laps: bool = False) -> str:
    s365 = analysis.get("summary_365d") or {}
    s90 = analysis["summary_90d"]
    acwr = analysis["acwr"]
    inten = analysis["intensity_distribution"]
    ef = analysis["aerobic_efficiency"]
    prof = analysis["athlete_profile"]
    rec = analysis["recovery_summary"]
    flags = analysis["safety_flags"]

    dr_365 = analysis.get("date_range_365d") or analysis["date_range_90d"]
    lines: List[str] = [
        f"# Garmin Running Analysis ({dr_365['start']} to {analysis['as_of_date']})",
        "",
        f"- **Source**: {analysis['source']}",
    ]
    if s365:
        lines.append(
            f"- **1-Year (365d) Totals**: {s365['total_runs']} runs | {fmt_num(s365['total_distance_km'], 2, ' km')} "
            f"(~{fmt_num(s365.get('avg_monthly_distance_km'), 1, ' km/mo')}) | {fmt_num(s365['total_duration_hours'], 2, ' h')} | "
            f"Longest {fmt_num(s365['longest_run_km'], 2, ' km')} | Avg Pace {format_pace(s365['avg_pace_sec_per_km'])} | Avg HR {fmt_num(s365['avg_hr'], 0, ' bpm')}"
        )
    lines.extend(
        [
            f"- **Recent 90-Day Totals**: {s90['total_runs']} runs | {fmt_num(s90['total_distance_km'], 2, ' km')} | {fmt_num(s90['total_duration_hours'], 2, ' h')} | Longest {fmt_num(s90['longest_run_km'], 2, ' km')} | Avg Pace {format_pace(s90['avg_pace_sec_per_km'])} | Avg HR {fmt_num(s90['avg_hr'], 0, ' bpm')}",
            f"- **Profile**: VO2 Max {fmt_num(prof.get('vo2max_running'), 1)} | LTHR {fmt_num(prof.get('lactate_threshold_hr'), 0, ' bpm')} | LT Pace {format_pace(prof.get('lactate_threshold_pace_sec_per_km'))} | Status {prof.get('training_status') or '—'}",
            f"- **ACWR (7d vs 28d)**: Distance {fmt_num(acwr['acwr_distance'], 2)} ({fmt_num(acwr['acute_distance_km_7d'], 1, ' km')} vs {fmt_num(acwr['chronic_distance_weekly_avg_28d_km'], 1, ' km/wk')}) | Duration {fmt_num(acwr['acwr_duration'], 2)}",
            f"- **Intensity ({inten['source']})**: Easy {fmt_num(inten['easy_pct'], 1, '%')} | Moderate {fmt_num(inten['moderate_pct'], 1, '%')} | Hard {fmt_num(inten['hard_pct'], 1, '%')}",
            f"- **Aerobic Efficiency (EF)**: Recent 28d {fmt_num(ef['recent_28d_ef_avg'], 3)} vs Prior {fmt_num(ef['prior_62d_ef_avg'], 3)} (Delta {fmt_num(ef['ef_delta_pct'], 1, '%')})",
        ]
    )
    bm = analysis.get("body_metrics") or {}
    if bm:
        w_note = f" (date: {bm['weight_date']}, {bm['weight_age_days']}d ago)" if bm.get("weight_date") else " (undated)"
        status_note = f"ACTION REQUIRED — ask runner for current height & weight ({bm['prompt_reason']})" if bm.get("needs_user_height_weight") else "Up to date (<= 30 days)"
        lines.append(
            f"- **Body Metrics**: Height {fmt_num(bm.get('height_cm'), 1, ' cm')} | Weight {fmt_num(bm.get('weight_kg'), 1, ' kg')}{w_note if bm.get('weight_kg') is not None else ''} | BMI {fmt_num(bm.get('bmi'), 1)} | Status: {status_note}"
        )
    lines.append("")

    if flags:
        lines.append("## Safety Flags")
        for f in flags:
            lines.append(f"- **[{f['level']}] {f['code']}**: {f['message']}")
        lines.append("")

    if analysis.get("warnings"):
        lines.append("## Data Warnings")
        for w in analysis["warnings"]:
            lines.append(f"- {w}")
        lines.append("")

    monthly_rows = analysis.get("monthly_breakdown") or []
    if any(m.get("runs", 0) > 0 for m in monthly_rows):
        lines.append("## 12-Month Volume History")
        lines.append("| Month | Runs | Distance (km) | Duration (h) | Longest (km) | Avg Pace | Avg HR |")
        lines.append("| :--- | ---: | ---: | ---: | ---: | ---: | ---: |")
        for m in monthly_rows:
            lines.append(
                f"| {m['month']} | {m['runs']} | {m['distance_km']:.2f} | "
                f"{m['duration_hours']:.2f} | {m['longest_run_km']:.2f} | "
                f"{format_pace(m['avg_pace_sec_per_km'])} | {fmt_num(m['avg_hr'], 0)} |"
            )
        lines.append("")

    lines.append("## Weekly Breakdown")
    lines.append("| Week | Start | Runs | Distance (km) | Duration (min) | Longest (km) | Avg Pace | Avg HR | EF | WoW % |")
    lines.append("| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for w in analysis["weekly_breakdown"]:
        tag = f"{w['week_label']}*" if w.get("is_partial_week") else w["week_label"]
        wow = f"{w['wow_distance_delta_pct']:+.1f}%" if w["wow_distance_delta_pct"] is not None else "—"
        lines.append(
            f"| {tag} | {w['week_start']} | {w['runs']} | {w['distance_km']:.2f} | "
            f"{w['duration_min']:.1f} | {w['longest_run_km']:.2f} | {format_pace(w['avg_pace_sec_per_km'])} | "
            f"{fmt_num(w['avg_hr'], 0)} | {fmt_num(w['aerobic_efficiency'], 3)} | {wow} |"
        )
    lines.append("")

    lines.append("## Recovery Baselines (7d vs 28d / 90d / 365d)")
    lines.append("| Metric | Latest | 7d Avg | 28d Avg | 90d Avg | 365d Avg | 7d vs 28d |")
    lines.append("| :--- | ---: | ---: | ---: | ---: | ---: | ---: |")
    rec_labels = (
        ("resting_hr", "Resting HR (bpm)", 1),
        ("hrv_overnight_ms", "Overnight HRV (ms)", 1),
        ("sleep_hours", "Sleep Duration (h)", 2),
        ("sleep_score", "Sleep Score", 1),
        ("stress_avg", "Stress Avg", 1),
        ("body_battery_high", "Body Battery High", 1),
        ("training_readiness", "Training Readiness", 1),
    )
    for key, label, dec in rec_labels:
        r = rec[key]
        delta = (
            f"{r['delta_7d_vs_28d']:+.{dec}f}"
            if r["delta_7d_vs_28d"] is not None
            else "—"
        )
        lines.append(
            f"| {label} | {fmt_num(r['latest'], dec)} | {fmt_num(r['avg_7d'], dec)} | "
            f"{fmt_num(r['avg_28d'], dec)} | {fmt_num(r['avg_90d'], dec)} | "
            f"{fmt_num(r.get('avg_365d'), dec)} | {delta} |"
        )
    lines.append("")

    if include_laps and analysis.get("recent_activities"):
        lines.append("## Lap Breakdown (Recent Activities)")
        for act in analysis["recent_activities"]:
            laps = act.get("laps") or []
            if not laps:
                continue
            lines.append(f"### {act['date']} — {act['activity_name']} ({fmt_num(act.get('distance_km'), 2, ' km')})")
            lines.append("| Lap | Distance (m) | Duration | Avg Pace | Avg HR | Cadence (spm) |")
            lines.append("| ---: | ---: | ---: | ---: | ---: | ---: |")
            for lap in laps:
                lines.append(
                    f"| {lap['lap_index']} | {fmt_num(lap.get('distance_m'), 1)} | "
                    f"{format_duration_hms(lap.get('duration_sec'))} | "
                    f"{format_pace(lap.get('avg_pace_sec_per_km'))} | "
                    f"{fmt_num(lap.get('avg_hr'), 0)} | {fmt_num(lap.get('avg_cadence_spm'), 0)} |"
                )
            lines.append("")

    return "\n".join(lines)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Analyze Garmin Connect JSON, Activities CSV (EN/CN), or TCX running data."
    )
    parser.add_argument("--input", required=True, help="Path to Garmin JSON, CSV, or TCX file")
    parser.add_argument(
        "--input-type",
        choices=("auto", "json", "csv", "tcx"),
        default="auto",
        help="Input file format (default: auto-detect by extension)",
    )
    parser.add_argument(
        "--recovery-json",
        help="Optional JSON file containing recovery_daily[] to merge with CSV/TCX input",
    )
    parser.add_argument(
        "--distance-unit",
        choices=("auto", "km", "mi"),
        default="auto",
        help="CSV distance/pace unit (default: auto)",
    )
    parser.add_argument("--weeks", type=int, default=12, help="Number of weeks in breakdown (default: 12)")
    parser.add_argument("--as-of", help="Reference date YYYY-MM-DD (default: latest activity/recovery date)")
    parser.add_argument("--tz-offset", help="Optional local timezone offset for UTC TCX timestamps (e.g. +08:00, -05:00)")
    parser.add_argument("--max-hr", type=int, help="Optional athlete max HR for zone estimation fallback")
    parser.add_argument("--height-cm", type=float, help="Optional user-reported current height in cm (overrides missing Garmin height)")
    parser.add_argument("--weight-kg", type=float, help="Optional user-reported current weight in kg (overrides missing/stale >30d Garmin weight)")
    parser.add_argument("--weight-date", help="Optional date YYYY-MM-DD for --weight-kg (default: as-of date)")
    parser.add_argument("--laps", action="store_true", help="Include per-lap breakdown when available")
    parser.add_argument("--out-json", help="Write structured analysis JSON to path")
    parser.add_argument("--out-md", help="Write Markdown summary to path")
    parser.add_argument("--json", action="store_true", help="Print JSON to stdout instead of Markdown")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    in_path = Path(args.input)
    if not in_path.exists():
        print(f"Error: input file not found: {in_path}", file=sys.stderr)
        return 1

    fmt = args.input_type
    if fmt == "auto":
        ext = in_path.suffix.lower()
        if ext == ".json":
            fmt = "json"
        elif ext == ".csv":
            fmt = "csv"
        elif ext == ".tcx":
            fmt = "tcx"
        else:
            print(f"Error: unsupported extension '{ext}'. Use --input-type json|csv|tcx.", file=sys.stderr)
            return 1

    try:
        if fmt == "json":
            activities, recovery, profile, warnings, source = load_json_input(in_path)
        elif fmt == "csv":
            activities, warnings = load_csv_input(in_path, distance_unit=args.distance_unit)
            recovery, profile, source = [], {}, "garmin_csv_export"
        else:
            tz_offset = parse_tz_offset(args.tz_offset)
            activities, warnings = load_tcx_input(in_path, tz_offset=tz_offset)
            recovery, profile, source = [], {}, "garmin_tcx_export"

        if args.recovery_json:
            rec_path = Path(args.recovery_json)
            if not rec_path.exists():
                print(f"Error: recovery JSON not found: {rec_path}", file=sys.stderr)
                return 1
            _, extra_rec, extra_prof, extra_warn, _ = load_json_input(rec_path)
            recovery = deduplicate_recovery(recovery + extra_rec)
            for k, v in extra_prof.items():
                if profile.get(k) is None and v is not None:
                    profile[k] = v
            warnings.extend(extra_warn)

        analysis = build_analysis(
            activities=activities,
            recovery=recovery,
            profile=profile,
            warnings=warnings,
            source=source,
            weeks=max(1, min(52, args.weeks)),
            as_of_str=args.as_of,
            max_hr_override=args.max_hr,
            include_laps=args.laps,
            height_cm_override=args.height_cm,
            weight_kg_override=args.weight_kg,
            weight_date_override=args.weight_date,
        )
    except Exception as exc:
        print(f"Error analyzing {in_path}: {exc}", file=sys.stderr)
        return 1

    md_text = render_markdown_summary(analysis, include_laps=args.laps)

    if args.out_json:
        out_j = Path(args.out_json)
        out_j.parent.mkdir(parents=True, exist_ok=True)
        out_j.write_text(json.dumps(analysis, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if args.out_md:
        out_m = Path(args.out_md)
        out_m.parent.mkdir(parents=True, exist_ok=True)
        out_m.write_text(md_text + "\n", encoding="utf-8")

    if not args.out_json and not args.out_md:
        if args.json:
            print(json.dumps(analysis, indent=2, ensure_ascii=False))
        else:
            print(md_text)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
