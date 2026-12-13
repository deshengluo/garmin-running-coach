#!/usr/bin/env python3
"""
Garmin Running Coach — Official Garmin Connect Personal API Collector (Pure Python 3 Stdlib)

Fetches up to 1 year (365 days by default) of running activities and recovery telemetry
using Garmin's official read-only Personal API Key (no browser DevTools or password required):
  - Global: https://personal.connectapi.garmin.com
  - China:  https://personal.connectapi.garmin.cn

Key generation URLs (create a read-only Personal API Key in 30 seconds):
  - Global: https://connect.garmin.com/app/settings/personalApiToken
  - China:  https://connect.garmin.cn/app/settings/personalApiToken

Typical usage:
  - Onboarding (1-year baseline):  --days 365 --analyze
  - Daily morning readiness check: --days 14  --details-limit 5 --analyze

Privacy & Safety Guarantees:
  - Read-only API calls only (POST token exchange + GET data endpoints).
  - Never prints or writes your API Key or Bearer Token to files or logs.
  - Recursively strips GPS coordinates, polylines, locations, and credentials.
  - Splits recovery queries into 28-day chunks to respect API window limits.
  - Gracefully records unavailable endpoints in warnings[] without crashing.
"""

from __future__ import annotations

import argparse
import datetime as dt
import getpass
import json
import os
import re
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

REGION_BASE_URLS: Dict[str, str] = {
    "global": "https://personal.connectapi.garmin.com",
    "cn": "https://personal.connectapi.garmin.cn",
}

TOKEN_EXCHANGE_PATH = "/personalapitoken-service/personal-api/personal-api-key/token"

SENSITIVE_KEY_RE = re.compile(
    r"^(lat|lon|lng|latitude|longitude|startlatitude|startlongitude|"
    r"endlatitude|endlongitude|locationname|geopoint|geopolylinedto|"
    r"polyline|encodedpolyline|address|street|city|state|country|"
    r"postalcode|zipcode|email|phonenumber|userprofilename|fullname|"
    r"username|password|token|cookie|sessionid|apikey|api_key|authorization)$",
    re.IGNORECASE,
)

NON_RUNNING_RE = re.compile(
    r"(cycling|biking|walking|walk|hiking|hike|swimming|swim|rowing|elliptical|stair|skiing|skating|strength|yoga)",
    re.IGNORECASE,
)
RUNNING_RE = re.compile(
    r"(running|ultra_run|virtual_run|obstacle_run|trail_run|treadmill_run|track_run|indoor_run|street_run)",
    re.IGNORECASE,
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


def redact_secrets(text: str, secrets: List[str]) -> str:
    out = text
    for sec in secrets:
        if sec and len(sec) >= 6:
            out = out.replace(sec, "[REDACTED]")
    return out


def safe_num(val: Any, decimals: Optional[int] = None) -> Optional[float]:
    if val is None or val == "":
        return None
    try:
        n = float(val)
    except (TypeError, ValueError):
        return None
    if n != n or n in (float("inf"), float("-inf")):
        return None
    return round(n, decimals) if decimals is not None else n


def parse_date_prefix(ts: Any) -> Optional[str]:
    if not ts or not isinstance(ts, str):
        return None
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", ts.strip())
    return m.group(1) if m else None


def is_running_activity(act: Dict[str, Any]) -> bool:
    act_type = act.get("activityType")
    if isinstance(act_type, dict):
        type_key = str(act_type.get("typeKey") or "")
    else:
        type_key = str(act_type or act.get("activityTypeKey") or "")
    low = type_key.strip().lower()
    if not low:
        return False
    if NON_RUNNING_RE.search(low):
        return False
    return low == "run" or bool(RUNNING_RE.search(low))


def iter_date_chunks(start_date: dt.date, end_date: dt.date, max_days: int = 28) -> List[Tuple[str, str]]:
    """Split [start_date, end_date] inclusive into non-overlapping chunks of <= max_days."""
    if start_date > end_date:
        return []
    chunks: List[Tuple[str, str]] = []
    cursor = start_date
    step = max(1, max_days)
    while cursor <= end_date:
        chunk_end = min(end_date, cursor + dt.timedelta(days=step - 1))
        chunks.append((cursor.isoformat(), chunk_end.isoformat()))
        cursor = chunk_end + dt.timedelta(days=1)
    return chunks


def parse_token_response(body_text: str) -> str:
    """Parse Garmin Personal API token exchange response (raw JWT text or JSON fallback)."""
    raw = body_text.strip()
    if not raw:
        raise ValueError("Empty token response from Garmin Personal API.")
    if raw.startswith("{"):
        try:
            obj = json.loads(raw)
            for key in ("access_token", "accessToken", "token", "jwt"):
                val = obj.get(key)
                if isinstance(val, str) and val.strip():
                    return val.strip()
        except json.JSONDecodeError:
            pass
    # Strip surrounding quotes if returned as a JSON string literal
    if len(raw) >= 2 and raw[0] == '"' and raw[-1] == '"':
        try:
            unquoted = json.loads(raw)
            if isinstance(unquoted, str) and unquoted.strip():
                return unquoted.strip()
        except json.JSONDecodeError:
            pass
    return raw


class GarminHttpError(RuntimeError):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def _http_via_curl(method: str, url: str, headers: Dict[str, str], timeout: int) -> Tuple[int, str]:
    """Fallback HTTP call using system curl with headers passed via stdin (-K -) so secrets never appear in argv."""
    cfg_lines = []
    for k, v in headers.items():
        safe_v = str(v).replace("\\", "\\\\").replace('"', '\\"').replace("\r", "").replace("\n", "")
        cfg_lines.append(f'header = "{k}: {safe_v}"')
    cfg = "\n".join(cfg_lines) + "\n"
    cmd = ["curl", "-sS", "-X", method, "--max-time", str(timeout), "-w", "\n%{http_code}", "-K", "-", url]
    proc = subprocess.run(cmd, input=cfg, text=True, capture_output=True, timeout=timeout + 5)
    if proc.returncode != 0:
        raise RuntimeError(f"curl failed (exit {proc.returncode}): {proc.stderr.strip()}")
    if "\n" not in proc.stdout:
        raise RuntimeError("Unexpected curl response format.")
    body, code_str = proc.stdout.rsplit("\n", 1)
    return int(code_str.strip()), body


def default_http_request(method: str, url: str, headers: Dict[str, str], timeout: int = 25) -> Tuple[int, str]:
    """Perform HTTP request via urllib, automatically falling back to system curl on macOS SSL cert issues."""
    req = urllib.request.Request(url=url, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return int(resp.status), resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
        return int(exc.code), body
    except urllib.error.URLError as exc:
        reason = exc.reason
        if isinstance(reason, ssl.SSLCertVerificationError) or "CERTIFICATE_VERIFY_FAILED" in str(reason):
            return _http_via_curl(method, url, headers, timeout)
        raise RuntimeError(f"Network error: {reason}") from exc


HttpFunc = Callable[[str, str, Dict[str, str], int], Tuple[int, str]]


class GarminPersonalApiCollector:
    """Read-only collector for Garmin Connect Personal API."""

    def __init__(
        self,
        api_key: str,
        region: str = "auto",
        http_func: HttpFunc = default_http_request,
        timeout: int = 25,
        sleep_sec: float = 0.08,
    ) -> None:
        self.api_key = api_key.strip()
        if not self.api_key:
            raise ValueError("Garmin Personal API Key is empty.")
        self.requested_region = region
        self.http_func = http_func
        self.timeout = timeout
        self.sleep_sec = sleep_sec
        self.region: Optional[str] = None
        self.base_url: Optional[str] = None
        self.bearer_token: Optional[str] = None
        self.warnings: List[str] = []

    def _secrets(self) -> List[str]:
        return [s for s in (self.api_key, self.bearer_token or "") if s]

    def authenticate(self) -> Tuple[str, str]:
        candidates = ["global", "cn"] if self.requested_region == "auto" else [self.requested_region]
        errors: List[str] = []
        for reg in candidates:
            base = REGION_BASE_URLS[reg]
            url = f"{base}{TOKEN_EXCHANGE_PATH}"
            headers = {
                "Authorization": f"ApiKey {self.api_key}",
                "Accept": "text/plain, application/json, */*",
                "User-Agent": "garmin-running-coach/1.1",
            }
            try:
                status, body = self.http_func("POST", url, headers, self.timeout)
            except Exception as exc:
                errors.append(f"{reg}: {redact_secrets(str(exc), self._secrets())}")
                continue
            if 200 <= status < 300:
                token = parse_token_response(body)
                self.region = reg
                self.base_url = base
                self.bearer_token = token
                return reg, token
            errors.append(f"{reg}: HTTP_{status}")

        raise GarminHttpError(
            401,
            "Failed to exchange Garmin Personal API Key for access token ("
            + "; ".join(errors)
            + "). Verify your key, expiration date, and --region (global vs cn).",
        )

    def _get_json(self, path: str, label: str) -> Any:
        if not self.base_url or not self.bearer_token:
            self.authenticate()
        url = f"{self.base_url}{path}"
        headers = {
            "Authorization": f"Bearer {self.bearer_token}",
            "Accept": "application/json, text/plain, */*",
            "User-Agent": "garmin-running-coach/1.1",
        }
        try:
            status, body = self.http_func("GET", url, headers, self.timeout)
        except Exception as exc:
            self.warnings.append(f"{label}: {redact_secrets(str(exc), self._secrets())}")
            return None

        if status == 401:
            raise GarminHttpError(401, f"{label}: AUTH_REQUIRED:401")
        if status == 429:
            self.warnings.append(f"{label}: RATE_LIMITED:429")
            return None
        if not (200 <= status < 300):
            self.warnings.append(f"{label}: HTTP_{status}")
            return None
        if not body.strip():
            return None
        try:
            return strip_sensitive_fields(json.loads(body))
        except json.JSONDecodeError:
            self.warnings.append(f"{label}: INVALID_JSON")
            return None

    def _get_first_ok(self, candidate_paths: List[str], label: str) -> Any:
        if not self.base_url or not self.bearer_token:
            self.authenticate()
        last_err = "unavailable"
        for path in candidate_paths:
            url = f"{self.base_url}{path}"
            headers = {
                "Authorization": f"Bearer {self.bearer_token}",
                "Accept": "application/json, text/plain, */*",
                "User-Agent": "garmin-running-coach/1.1",
            }
            try:
                status, body = self.http_func("GET", url, headers, self.timeout)
            except Exception as exc:
                last_err = redact_secrets(str(exc), self._secrets())
                continue
            if status == 429:
                self.warnings.append(f"{label}: RATE_LIMITED:429")
                return None
            if 200 <= status < 300 and body.strip():
                try:
                    return strip_sensitive_fields(json.loads(body))
                except json.JSONDecodeError:
                    last_err = "INVALID_JSON"
                    continue
            last_err = f"HTTP_{status}"
        self.warnings.append(f"{label}: {last_err}")
        return None

    def collect(
        self,
        days: int = 365,
        recovery_days: Optional[int] = None,
        end_date: Optional[dt.date] = None,
        details_limit: int = 25,
    ) -> Dict[str, Any]:
        self.authenticate()
        window_days = max(7, min(730, int(days)))
        rec_window_days = (
            max(7, min(window_days, int(recovery_days)))
            if recovery_days is not None
            else window_days
        )
        end_d = end_date or dt.date.today()
        start_d = end_d - dt.timedelta(days=window_days - 1)
        rec_start_d = end_d - dt.timedelta(days=rec_window_days - 1)
        start_str = start_d.isoformat()
        end_str = end_d.isoformat()

        # 1. Running activities (paginated up to 1000 records, client-side window enforcement & dedup)
        raw_activities: List[Dict[str, Any]] = []
        page_size = 50
        for start_idx in range(0, 1000, page_size):
            q = urllib.parse.urlencode(
                {"start": start_idx, "limit": page_size, "startDate": start_str, "endDate": end_str}
            )
            page = self._get_json(
                f"/activitylist-service/activities/search/activities?{q}",
                f"activities_page_{start_idx}",
            )
            if not isinstance(page, list) or not page:
                break
            oldest_date: Optional[str] = None
            for item in page:
                if not isinstance(item, dict):
                    continue
                d = parse_date_prefix(item.get("startTimeLocal")) or parse_date_prefix(item.get("startTimeGMT"))
                if d and (oldest_date is None or d < oldest_date):
                    oldest_date = d
                if not d or (start_str <= d <= end_str):
                    raw_activities.append(item)
            if len(page) < page_size or (oldest_date is not None and oldest_date < start_str):
                break
            if self.sleep_sec > 0:
                time.sleep(self.sleep_sec)

        activity_map: Dict[str, Dict[str, Any]] = {}
        for act in raw_activities:
            if not is_running_activity(act):
                continue
            act_id = str(act["activityId"]) if act.get("activityId") not in (None, "") else None
            dist_m = safe_num(act.get("distance"), 1)
            dur_sec = safe_num(act.get("duration"), 1)
            start_local = act.get("startTimeLocal")
            dedup_key = act_id or f"{start_local or 'unknown'}_{dist_m or 0}"
            if dedup_key in activity_map:
                continue

            avg_pace = (
                safe_num(dur_sec / (dist_m / 1000.0), 1)
                if dist_m and dist_m > 0 and dur_sec and dur_sec > 0
                else None
            )
            act_type = act.get("activityType")
            type_key = act_type.get("typeKey") if isinstance(act_type, dict) else (act_type or "running")

            activity_map[dedup_key] = {
                "activity_id": act_id,
                "activity_name": str(act.get("activityName") or "Running"),
                "activity_type": str(type_key or "running"),
                "start_time_local": start_local,
                "start_time_gmt": act.get("startTimeGMT"),
                "date": parse_date_prefix(start_local) or parse_date_prefix(act.get("startTimeGMT")),
                "duration_sec": dur_sec,
                "moving_duration_sec": safe_num(act.get("movingDuration"), 1),
                "distance_m": dist_m,
                "distance_km": safe_num(dist_m / 1000.0, 3) if dist_m is not None else None,
                "avg_pace_sec_per_km": avg_pace,
                "avg_hr": safe_num(act.get("averageHR"), 0),
                "max_hr": safe_num(act.get("maxHR"), 0),
                "avg_cadence_spm": safe_num(act.get("averageRunningCadenceInStepsPerMinute"), 0),
                "elevation_gain_m": safe_num(act.get("elevationGain"), 1),
                "calories": safe_num(act.get("calories"), 0),
                "aerobic_te": safe_num(act.get("aerobicTrainingEffect"), 2),
                "anaerobic_te": safe_num(act.get("anaerobicTrainingEffect"), 2),
                "hr_zones_sec": None,
                "laps": [],
            }

        activities = sorted(
            activity_map.values(),
            key=lambda x: str(x.get("start_time_local") or x.get("date") or ""),
        )

        # 2. Optional per-activity HR zones & splits for newest runs
        cap = max(0, min(100, int(details_limit)))
        if cap > 0:
            recent_with_id = [a for a in reversed(activities) if a.get("activity_id")][:cap]
            zones_supported = True
            splits_supported = True
            for act in recent_with_id:
                aid = act["activity_id"]
                if zones_supported:
                    z_raw = self._get_json(f"/activity-service/activity/{aid}/hrTimeInZones", f"hr_zones_{aid}")
                    if isinstance(z_raw, list):
                        z_map = {f"z{i}": 0.0 for i in range(1, 6)}
                        for z in z_raw:
                            if not isinstance(z, dict):
                                continue
                            zn = safe_num(z.get("zoneNumber"), 0)
                            secs = safe_num(z.get("secsInZone"), 1) or 0.0
                            if zn is not None and 1 <= int(zn) <= 5:
                                z_map[f"z{int(zn)}"] = secs
                        act["hr_zones_sec"] = z_map
                    elif self.warnings and self.warnings[-1].endswith(("HTTP_403", "HTTP_404")):
                        zones_supported = False

                if splits_supported:
                    sp_raw = self._get_json(f"/activity-service/activity/{aid}/splits", f"splits_{aid}")
                    if isinstance(sp_raw, dict) and isinstance(sp_raw.get("lapDTOs"), list):
                        act["laps"] = [
                            {
                                "lap_index": i + 1,
                                "distance_m": safe_num(lap.get("distance"), 1),
                                "duration_sec": safe_num(lap.get("duration"), 1),
                                "avg_hr": safe_num(lap.get("averageHR"), 0),
                                "avg_cadence_spm": safe_num(lap.get("averageRunCadence"), 0),
                            }
                            for i, lap in enumerate(sp_raw["lapDTOs"])
                            if isinstance(lap, dict)
                        ]
                    elif self.warnings and self.warnings[-1].endswith(("HTTP_403", "HTTP_404")):
                        splits_supported = False
                if self.sleep_sec > 0:
                    time.sleep(self.sleep_sec)

        # 3. Daily recovery & profile metrics (chunked in <= 28-day spans; newest chunks first)
        chunks = list(reversed(iter_date_chunks(rec_start_d, end_d, max_days=28)))
        recovery_by_date: Dict[str, Dict[str, Any]] = {}

        def ensure_day(d_str: Optional[str]) -> Optional[Dict[str, Any]]:
            if not d_str:
                return None
            if d_str not in recovery_by_date:
                recovery_by_date[d_str] = {
                    "date": d_str,
                    "resting_hr": None,
                    "hrv_overnight_ms": None,
                    "hrv_7d_avg_ms": None,
                    "hrv_status": None,
                    "sleep_hours": None,
                    "sleep_score": None,
                    "body_battery_high": None,
                    "body_battery_low": None,
                    "stress_avg": None,
                    "training_readiness": None,
                }
            return recovery_by_date[d_str]

        athlete_profile: Dict[str, Any] = {
            "vo2max_running": None,
            "lactate_threshold_hr": None,
            "lactate_threshold_pace_sec_per_km": None,
            "training_status": None,
            "acute_load": None,
            "chronic_load": None,
            "load_ratio": None,
            "height_cm": None,
            "weight_kg": None,
            "weight_date": None,
            "weight_source": None,
        }

        # 2b. User profile settings (height & fallback static weight) + recent weight logs
        prof_settings = self._get_first_ok(
            ["/userprofile-service/userprofile/settings"],
            "user_profile_settings",
        )
        if isinstance(prof_settings, dict):
            ud = prof_settings.get("userData") if isinstance(prof_settings.get("userData"), dict) else prof_settings
            h_raw = safe_num(ud.get("height") or ud.get("heightInCm"), 1)
            if h_raw is not None:
                # Handle meters (e.g. 1.72) vs cm (e.g. 172)
                if 0.8 <= h_raw <= 2.5:
                    athlete_profile["height_cm"] = round(h_raw * 100.0, 1)
                elif 80.0 <= h_raw <= 250.0:
                    athlete_profile["height_cm"] = round(h_raw, 1)
            w_raw = safe_num(ud.get("weight") or ud.get("weightInGrams"), 1)
            if w_raw is not None and w_raw > 0:
                w_kg = round(w_raw / 1000.0, 2) if w_raw > 500 else round(w_raw, 2)
                if 20.0 <= w_kg <= 300.0:
                    athlete_profile["weight_kg"] = w_kg
                    athlete_profile["weight_source"] = "profile_static_undated"

        # Fetch weigh-in history over the window (range endpoint; fallback all endpoint)
        weight_resp = self._get_first_ok(
            [
                f"/weight-service/weight/range/{start_str}/{end_str}",
                f"/weight-service/weight/all/{start_str}/{end_str}",
            ],
            "weight_history",
        )
        weight_entries: List[Tuple[str, float]] = []
        if isinstance(weight_resp, dict):
            candidates: List[Any] = []
            for key in ("dailyWeightSummaries", "dateWeightList", "allWeightMetrics"):
                if isinstance(weight_resp.get(key), list):
                    candidates.extend(weight_resp[key])
            for item in candidates:
                if not isinstance(item, dict):
                    continue
                latest_m = item.get("latestWeight") if isinstance(item.get("latestWeight"), dict) else item
                d_val = (
                    parse_date_prefix(latest_m.get("calendarDate"))
                    or parse_date_prefix(item.get("summaryDate"))
                    or parse_date_prefix(item.get("calendarDate"))
                    or parse_date_prefix(latest_m.get("date"))
                )
                if not d_val:
                    ts_ms = safe_num(latest_m.get("date") or latest_m.get("timestampGMT"))
                    if ts_ms and ts_ms > 1_000_000_000_000:
                        d_val = dt.datetime.fromtimestamp(ts_ms / 1000.0, tz=dt.timezone.utc).date().isoformat()
                w_val = safe_num(latest_m.get("weight") or item.get("minWeight") or item.get("maxWeight"), 1)
                if d_val and w_val is not None and w_val > 0:
                    w_kg = round(w_val / 1000.0, 2) if w_val > 500 else round(w_val, 2)
                    if 20.0 <= w_kg <= 300.0:
                        weight_entries.append((d_val, w_kg))
        elif isinstance(weight_resp, list):
            for item in weight_resp:
                if not isinstance(item, dict):
                    continue
                d_val = parse_date_prefix(item.get("calendarDate") or item.get("summaryDate"))
                w_val = safe_num(item.get("weight"), 1)
                if d_val and w_val is not None and w_val > 0:
                    w_kg = round(w_val / 1000.0, 2) if w_val > 500 else round(w_val, 2)
                    if 20.0 <= w_kg <= 300.0:
                        weight_entries.append((d_val, w_kg))

        if weight_entries:
            weight_entries.sort(key=lambda x: x[0])
            latest_w_date, latest_w_kg = weight_entries[-1]
            athlete_profile["weight_kg"] = latest_w_kg
            athlete_profile["weight_date"] = latest_w_date
            athlete_profile["weight_source"] = "garmin_weigh_in"

        for c_start, c_end in chunks:
            # Daily summaries (RHR, stress, body battery high/low)
            ds_resp = self._get_first_ok(
                [f"/usersummary-service/v2/dailysummaries?startDate={c_start}&endDate={c_end}"],
                f"daily_summaries_{c_start}",
            )
            ds_list = (
                ds_resp
                if isinstance(ds_resp, list)
                else (ds_resp.get("dailySummaries") if isinstance(ds_resp, dict) else [])
            ) or []
            for item in ds_list:
                if not isinstance(item, dict):
                    continue
                row = ensure_day(parse_date_prefix(item.get("calendarDate") or item.get("date")))
                if not row:
                    continue
                rhr = safe_num(item.get("restingHeartRate") or item.get("restingHeartRateInBeatsPerMinute"), 0)
                if rhr is not None and 25 < rhr < 120:
                    row["resting_hr"] = rhr
                stress = safe_num(item.get("averageStressLevel"), 0)
                if stress is not None and stress >= 0:
                    row["stress_avg"] = stress
                bb_hi = safe_num(item.get("bodyBatteryHighestValue") or item.get("highestValue"), 0)
                bb_lo = safe_num(item.get("bodyBatteryLowestValue") or item.get("lowestValue"), 0)
                if bb_hi is not None:
                    row["body_battery_high"] = bb_hi
                if bb_lo is not None:
                    row["body_battery_low"] = bb_lo

            # HRV daily range
            hrv_resp = self._get_first_ok(
                [f"/hrv-service/hrv/daily/{c_start}/{c_end}"],
                f"hrv_daily_{c_start}",
            )
            hrv_list = (
                hrv_resp.get("hrvSummaries")
                if isinstance(hrv_resp, dict)
                else (hrv_resp if isinstance(hrv_resp, list) else [])
            ) or []
            for item in hrv_list:
                if not isinstance(item, dict):
                    continue
                row = ensure_day(parse_date_prefix(item.get("calendarDate")))
                if not row:
                    continue
                row["hrv_overnight_ms"] = safe_num(item.get("lastNightAvg"), 1)
                row["hrv_7d_avg_ms"] = safe_num(item.get("weeklyAvg"), 1)
                row["hrv_status"] = item.get("status")

            # Sleep summaries
            sleep_resp = self._get_first_ok(
                [
                    f"/sleep-service/sleep/dailySleepSummariesByDate?startDate={c_start}&endDate={c_end}",
                    f"/sleep-service/sleep/dailySleep/range/{c_start}/{c_end}",
                ],
                f"sleep_daily_{c_start}",
            )
            sleep_list = (
                sleep_resp
                if isinstance(sleep_resp, list)
                else (
                    sleep_resp.get("dailySleepDTOs")
                    or sleep_resp.get("sleepSummaries")
                    or []
                    if isinstance(sleep_resp, dict)
                    else []
                )
            )
            for item in sleep_list:
                if not isinstance(item, dict):
                    continue
                dto = item.get("dailySleepDTO") if isinstance(item.get("dailySleepDTO"), dict) else item
                row = ensure_day(parse_date_prefix(dto.get("calendarDate") or item.get("calendarDate")))
                if not row:
                    continue
                sleep_sec = safe_num(dto.get("sleepTimeSeconds") or dto.get("durationInSeconds"), 0)
                if sleep_sec is not None and sleep_sec > 0:
                    row["sleep_hours"] = safe_num(sleep_sec / 3600.0, 2)
                scores = dto.get("sleepScores")
                overall = scores.get("overall") if isinstance(scores, dict) else None
                score_val = safe_num(
                    (overall.get("value") if isinstance(overall, dict) else None)
                    or dto.get("sleepScore")
                    or item.get("sleepScore"),
                    0,
                )
                if score_val is not None and score_val > 0:
                    row["sleep_score"] = score_val

            # Stress fallback if missing in daily summaries
            stress_resp = self._get_first_ok(
                [f"/usersummary-service/stats/stress/daily/{c_start}/{c_end}"],
                f"stress_daily_{c_start}",
            )
            if isinstance(stress_resp, list):
                for item in stress_resp:
                    if not isinstance(item, dict):
                        continue
                    row = ensure_day(parse_date_prefix(item.get("calendarDate")))
                    if not row or row["stress_avg"] is not None:
                        continue
                    vals = item.get("values") if isinstance(item.get("values"), dict) else {}
                    sv = safe_num(item.get("overallStressLevel") if item.get("overallStressLevel") is not None else vals.get("overallStressLevel"), 0)
                    if sv is not None and sv >= 0:
                        row["stress_avg"] = sv

            # Body Battery fallback if missing in daily summaries
            bb_resp = self._get_first_ok(
                [f"/wellness-service/wellness/bodyBattery/reports/daily?startDate={c_start}&endDate={c_end}"],
                f"body_battery_{c_start}",
            )
            if isinstance(bb_resp, list):
                for item in bb_resp:
                    if not isinstance(item, dict):
                        continue
                    row = ensure_day(parse_date_prefix(item.get("date") or item.get("calendarDate")))
                    if not row:
                        continue
                    hi = safe_num(item.get("highestValue") or item.get("bodyBatteryHighestValue"), 0)
                    lo = safe_num(item.get("lowestValue") or item.get("bodyBatteryLowestValue"), 0)
                    if (hi is None or lo is None) and isinstance(item.get("bodyBatteryValuesArray"), list):
                        lvls = [
                            v
                            for pair in item["bodyBatteryValuesArray"]
                            if isinstance(pair, list) and len(pair) >= 2
                            if (v := safe_num(pair[1], 0)) is not None and 0 <= v <= 100
                        ]
                        if lvls:
                            if hi is None:
                                hi = max(lvls)
                            if lo is None:
                                lo = min(lvls)
                    if row["body_battery_high"] is None and hi is not None:
                        row["body_battery_high"] = hi
                    if row["body_battery_low"] is None and lo is not None:
                        row["body_battery_low"] = lo

            # VO2 Max (newest chunk first, so capture the first valid value found)
            if athlete_profile["vo2max_running"] is None:
                maxmet_resp = self._get_first_ok(
                    [f"/metrics-service/metrics/maxmet/daily/{c_start}/{c_end}"],
                    f"vo2max_{c_start}",
                )
                if isinstance(maxmet_resp, list):
                    for item in reversed(maxmet_resp):
                        if not isinstance(item, dict):
                            continue
                        g = item.get("generic") if isinstance(item.get("generic"), dict) else item
                        vo2 = safe_num(g.get("vo2MaxPreciseValue") or g.get("vo2MaxValue"), 1)
                        if vo2 is not None and vo2 > 0:
                            athlete_profile["vo2max_running"] = vo2
                            break

            # Stop gracefully if rate limited so we preserve already-collected newest recovery days
            if any(w.endswith("RATE_LIMITED:429") for w in self.warnings[-6:]):
                self.warnings.append(f"rate_limit_stop: stopped older recovery chunks before {c_start}")
                break

            if self.sleep_sec > 0:
                time.sleep(self.sleep_sec)

        recovery_daily = [recovery_by_date[k] for k in sorted(recovery_by_date.keys())]

        return strip_sensitive_fields(
            {
                "schema_version": "1.0",
                "exported_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
                "source": "garmin_personal_api",
                "region": self.region,
                "window_days": window_days,
                "date_range": {"start": start_str, "end": end_str},
                "warnings": self.warnings,
                "athlete_profile": athlete_profile,
                "activities": activities,
                "recovery_daily": recovery_daily,
            }
        )


def resolve_api_key(args: argparse.Namespace) -> str:
    if args.api_key_file:
        p = Path(args.api_key_file)
        if not p.exists():
            raise FileNotFoundError(f"API key file not found: {p}")
        return p.read_text(encoding="utf-8").strip()
    if args.api_key:
        return args.api_key.strip()
    env_key = os.environ.get("GARMIN_PERSONAL_API_KEY", "").strip()
    if env_key:
        return env_key
    if sys.stdin.isatty():
        entered = getpass.getpass("Enter Garmin Personal API Key (input hidden): ").strip()
        if entered:
            return entered
    raise ValueError(
        "No Garmin Personal API Key provided. Set GARMIN_PERSONAL_API_KEY, pass --api-key-file, "
        "or run interactively to enter it securely."
    )


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Fetch up to 1 year (default 365 days) of Garmin Connect running & recovery data via official Personal API Key."
    )
    parser.add_argument(
        "--region",
        choices=("auto", "global", "cn"),
        default="auto",
        help="Garmin Connect region: auto (try global then cn), global (.com), or cn (.cn)",
    )
    parser.add_argument("--days", type=int, default=365, help="Activity lookback window in days (default: 365; use 14 for daily check-ins)")
    parser.add_argument(
        "--recovery-days",
        type=int,
        help="Optional recovery lookback window in days (default: same as --days)",
    )
    parser.add_argument("--end-date", help="Optional end date YYYY-MM-DD (default: today)")
    parser.add_argument(
        "--details-limit",
        type=int,
        default=25,
        help="Max newest runs to fetch HR zones & splits for (default: 25, 0 to skip)",
    )
    parser.add_argument("--workspace", default="runner-workspace", help="Output workspace directory (default: runner-workspace)")
    parser.add_argument("--out", help="Output path for raw sanitized JSON (default: <workspace>/garmin-export.json)")
    parser.add_argument(
        "--analyze",
        action="store_true",
        help="Immediately run analyze_runner.py to produce analysis.json and analysis.md in <workspace>",
    )
    parser.add_argument("--api-key-file", help="Path to a local file containing your Garmin Personal API Key")
    parser.add_argument(
        "--api-key",
        help="Garmin Personal API Key (prefer GARMIN_PERSONAL_API_KEY env var or --api-key-file to avoid shell history)",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    end_d: Optional[dt.date] = None
    if args.end_date:
        try:
            end_d = dt.date.fromisoformat(args.end_date)
        except ValueError:
            print(f"Error: invalid --end-date '{args.end_date}', expected YYYY-MM-DD.", file=sys.stderr)
            return 1

    try:
        api_key = resolve_api_key(args)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    collector = GarminPersonalApiCollector(api_key=api_key, region=args.region)
    try:
        payload = collector.collect(
            days=args.days,
            recovery_days=args.recovery_days,
            end_date=end_d,
            details_limit=args.details_limit,
        )
    except Exception as exc:
        print(f"Error: {redact_secrets(str(exc), [api_key])}", file=sys.stderr)
        return 1

    ws = Path(args.workspace)
    out_path = Path(args.out) if args.out else (ws / "garmin-export.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(
        f"Fetched {len(payload['activities'])} running activities and "
        f"{len(payload['recovery_daily'])} recovery days from Garmin Personal API ({payload['region']}) -> {out_path}"
    )
    if payload["warnings"]:
        print(f"Note: {len(payload['warnings'])} optional endpoint warnings recorded in JSON.", file=sys.stderr)

    if args.analyze:
        scripts_dir = Path(__file__).resolve().parent
        if str(scripts_dir) not in sys.path:
            sys.path.insert(0, str(scripts_dir))
        import analyze_runner  # local stdlib sibling

        out_json = ws / "analysis.json"
        out_md = ws / "analysis.md"
        rc = analyze_runner.main(
            [
                "--input", str(out_path),
                "--out-json", str(out_json),
                "--out-md", str(out_md),
            ]
        )
        if rc != 0:
            return rc
        print(f"Generated analysis -> {out_json} and {out_md}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
