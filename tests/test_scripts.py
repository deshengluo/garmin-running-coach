#!/usr/bin/env python3
"""Comprehensive stdlib unit tests for garmin-running-coach scripts."""

from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = (
    Path(__file__).resolve().parent.parent
    / "skills"
    / "garmin-running-coach"
    / "scripts"
)
sys.path.insert(0, str(SCRIPTS_DIR))

import analyze_runner  # noqa: E402
import export_garmin_workouts  # noqa: E402
import fetch_garmin  # noqa: E402
import render_report  # noqa: E402
import update_logs  # noqa: E402


class TestAnalyzeRunner(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp = Path(self.tmpdir.name)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_json_gps_stripping_dedup_and_missing_fields(self) -> None:
        payload = {
            "source": "garmin_connect_web",
            "region": "cn",
            "warnings": ["hrv_daily: HTTP_404"],
            "athlete_profile": {"vo2max_running": 47.2},
            "activities": [
                {
                    "activity_id": "101",
                    "activity_name": "Synthetic Easy",
                    "activity_type": "running",
                    "start_time_local": "2026-03-29T07:10:00+08:00",
                    "date": "2026-03-29",
                    "duration_sec": 2400,
                    "distance_m": 8000,
                    "avg_hr": 144,
                    "max_hr": 156,
                    "startLatitude": 31.2304,
                    "startLongitude": 121.4737,
                    "locationName": "Secret Park",
                    "geoPolylineDTO": {"polyline": "abc"},
                    "hr_zones_sec": {"z1": 400, "z2": 1700, "z3": 300, "z4": 0, "z5": 0},
                },
                # Duplicate by activity_id should be deduplicated
                {
                    "activity_id": "101",
                    "activity_name": "Synthetic Easy Duplicate",
                    "activity_type": "running",
                    "start_time_local": "2026-03-29T07:10:00+08:00",
                    "date": "2026-03-29",
                    "duration_sec": 2400,
                    "distance_m": 8000,
                    "avg_hr": 144,
                },
                # Non-running activity must be excluded
                {
                    "activity_id": "102",
                    "activity_name": "Bike Commute",
                    "activity_type": "cycling",
                    "date": "2026-03-28",
                    "duration_sec": 1800,
                    "distance_m": 10000,
                },
            ],
            "recovery_daily": [
                {
                    "date": "2026-03-29",
                    "resting_hr": 52,
                    "hrv_overnight_ms": None,
                    "sleep_hours": 7.5,
                    "latitude": 31.23,
                }
            ],
        }
        p = self.tmp / "garmin.json"
        p.write_text(json.dumps(payload), encoding="utf-8")

        acts, rec, prof, warns, source = analyze_runner.load_json_input(p)
        self.assertEqual(len(acts), 1)
        self.assertEqual(acts[0]["activity_id"], "101")
        self.assertEqual(len(rec), 1)
        self.assertIn("hrv_daily: HTTP_404", warns)
        self.assertIn("cn", source)

        analysis = analyze_runner.build_analysis(acts, rec, prof, warns, source, as_of_str="2026-03-29")
        dumped = json.dumps(analysis)
        for forbidden in ("31.2304", "121.4737", "Secret Park", "geoPolylineDTO", "startLatitude", "latitude"):
            self.assertNotIn(forbidden, dumped)

        self.assertEqual(analysis["summary_90d"]["total_runs"], 1)
        self.assertEqual(analysis["summary_90d"]["total_distance_km"], 8.0)
        self.assertEqual(analysis["summary_365d"]["total_runs"], 1)
        self.assertEqual(len(analysis["monthly_breakdown"]), 12)
        self.assertIsNone(analysis["recovery_summary"]["hrv_overnight_ms"]["latest"])
        self.assertEqual(analysis["recovery_summary"]["resting_hr"]["avg_365d"], 52.0)

        md = analyze_runner.render_markdown_summary(analysis)
        self.assertIn("| Overnight HRV (ms) | — |", md)
        self.assertIn("1-Year (365d) Totals", md)
        self.assertIn("12-Month Volume History", md)

    def test_english_and_chinese_csv_parsing(self) -> None:
        en_csv = self.tmp / "en.csv"
        en_csv.write_text(
            "Activity Type,Date,Title,Distance,Calories,Time,Avg HR,Max HR,Avg Pace,Total Ascent,Avg Run Cadence\n"
            "Running,2026-03-20 07:00:00,Morning Easy,8.50,510,48:10,142,155,5:40,35,176\n"
            "Cycling,2026-03-21 08:00:00,Ride,25.00,600,1:00:00,130,150,--,120,--\n"
            "Trail Running,2026-03-25 06:45:00,Hill Run,10.00,640,1:00:00,152,170,6:00,220,172\n",
            encoding="utf-8-sig",
        )
        acts_en, warns_en = analyze_runner.load_csv_input(en_csv)
        self.assertEqual(len(acts_en), 2)
        self.assertAlmostEqual(acts_en[0]["distance_km"], 8.5)
        self.assertEqual(acts_en[1]["avg_pace_sec_per_km"], 360.0)
        self.assertTrue(warns_en)

        cn_csv = self.tmp / "cn.csv"
        cn_csv.write_text(
            "活动类型,日期,标题,距离,卡路里,时间,平均心率,最高心率,平均配速,总爬升,平均步频\n"
            "跑步,2026-03-22 07:15:00,有氧慢跑,6.00,360,34:00,140,150,5:40,20,174\n"
            "步行,2026-03-23 19:00:00,散步,3.00,120,35:00,98,110,--,5,--\n",
            encoding="utf-8-sig",
        )
        acts_cn, _ = analyze_runner.load_csv_input(cn_csv)
        self.assertEqual(len(acts_cn), 1)
        self.assertEqual(acts_cn[0]["distance_km"], 6.0)
        self.assertEqual(acts_cn[0]["avg_hr"], 140.0)

    def test_tcx_parsing_strips_gps_and_computes_laps(self) -> None:
        tcx = self.tmp / "run.tcx"
        tcx.write_text(
            """<?xml version="1.0" encoding="UTF-8"?>
<TrainingCenterDatabase xmlns="http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2">
  <Activities>
    <Activity Sport="Running">
      <Id>2026-03-28T07:00:00Z</Id>
      <Lap StartTime="2026-03-28T07:00:00Z">
        <TotalTimeSeconds>300</TotalTimeSeconds>
        <DistanceMeters>1000</DistanceMeters>
        <Calories>65</Calories>
        <AverageHeartRateBpm><Value>140</Value></AverageHeartRateBpm>
        <MaximumHeartRateBpm><Value>148</Value></MaximumHeartRateBpm>
        <Track>
          <Trackpoint>
            <Time>2026-03-28T07:00:00Z</Time>
            <Position><LatitudeDegrees>39.9042</LatitudeDegrees><LongitudeDegrees>116.4074</LongitudeDegrees></Position>
            <AltitudeMeters>42.0</AltitudeMeters>
            <HeartRateBpm><Value>138</Value></HeartRateBpm>
            <Cadence>88</Cadence>
          </Trackpoint>
          <Trackpoint>
            <Time>2026-03-28T07:05:00Z</Time>
            <Position><LatitudeDegrees>39.9142</LatitudeDegrees><LongitudeDegrees>116.4174</LongitudeDegrees></Position>
            <AltitudeMeters>50.0</AltitudeMeters>
            <HeartRateBpm><Value>142</Value></HeartRateBpm>
            <Cadence>89</Cadence>
          </Trackpoint>
        </Track>
      </Lap>
      <Lap StartTime="2026-03-28T07:05:00Z">
        <TotalTimeSeconds>900</TotalTimeSeconds>
        <DistanceMeters>3000</DistanceMeters>
        <Calories>195</Calories>
        <AverageHeartRateBpm><Value>146</Value></AverageHeartRateBpm>
        <MaximumHeartRateBpm><Value>154</Value></MaximumHeartRateBpm>
      </Lap>
    </Activity>
  </Activities>
</TrainingCenterDatabase>""",
            encoding="utf-8",
        )
        acts, _ = analyze_runner.load_tcx_input(tcx)
        self.assertEqual(len(acts), 1)
        act = acts[0]
        self.assertEqual(act["distance_km"], 4.0)
        self.assertEqual(act["duration_sec"], 1200.0)
        self.assertEqual(act["elevation_gain_m"], 8.0)
        self.assertEqual(len(act["laps"]), 2)

        analysis = analyze_runner.build_analysis(acts, [], {}, [], "garmin_tcx_export", include_laps=True)
        md = analyze_runner.render_markdown_summary(analysis, include_laps=True)
        combined = json.dumps(analysis) + md
        for secret in ("39.9042", "116.4074", "LatitudeDegrees", "LongitudeDegrees"):
            self.assertNotIn(secret, combined)
        self.assertIn("Lap Breakdown", md)

    def test_acwr_ef_recovery_and_safety_flags(self) -> None:
        # Include 1 baseline run prior to 28d window for EF delta, plus 4 weeks in 28d window:
        # weeks -3,-2,-1 at 10 km/wk; current 7d at 25 km -> chronic=(10+10+10+25)/4=13.75 -> ACWR=25/13.75=1.82 (>1.50)
        acts = [
            {"activity_id": "0", "activity_type": "running", "date": "2026-02-15", "duration_sec": 3600, "distance_m": 10000, "avg_hr": 156, "max_hr": 168},
            {"activity_id": "1", "activity_type": "running", "date": "2026-03-04", "duration_sec": 3600, "distance_m": 10000, "avg_hr": 150, "max_hr": 165},
            {"activity_id": "2", "activity_type": "running", "date": "2026-03-11", "duration_sec": 3600, "distance_m": 10000, "avg_hr": 148, "max_hr": 165},
            {"activity_id": "3", "activity_type": "running", "date": "2026-03-18", "duration_sec": 3600, "distance_m": 10000, "avg_hr": 145, "max_hr": 165},
            {"activity_id": "4", "activity_type": "running", "date": "2026-03-26", "duration_sec": 4500, "distance_m": 12500, "avg_hr": 142, "max_hr": 165},
            {"activity_id": "5", "activity_type": "running", "date": "2026-03-29", "duration_sec": 4500, "distance_m": 12500, "avg_hr": 142, "max_hr": 165},
        ]
        norm_acts = [a for a in (analyze_runner.normalize_activity(x) for x in acts) if a]

        # Recovery: baseline RHR 50 / HRV 60 / Sleep 7.5, last 7d RHR 57 (+5.25 vs 28d) / HRV 46 (-23%) / Sleep 5.5
        rec = []
        for day_offset in range(28):
            d = f"2026-03-{day_offset + 3:02d}"
            is_recent = day_offset >= 21
            rec.append(
                {
                    "date": d,
                    "resting_hr": 57 if is_recent else 50,
                    "hrv_overnight_ms": 46 if is_recent else 60,
                    "sleep_hours": 5.5 if is_recent else 7.5,
                }
            )
        norm_rec = analyze_runner.deduplicate_recovery(rec)
        analysis = analyze_runner.build_analysis(
            norm_acts, norm_rec, {}, [], "synthetic", weeks=6, as_of_str="2026-03-30"
        )

        self.assertAlmostEqual(analysis["acwr"]["acute_distance_km_7d"], 25.0)
        self.assertAlmostEqual(analysis["acwr"]["chronic_distance_weekly_avg_28d_km"], 13.75)
        self.assertAlmostEqual(analysis["acwr"]["acwr_distance"], 1.82)
        self.assertIsNotNone(analysis["aerobic_efficiency"]["ef_delta_pct"])
        self.assertGreater(analysis["aerobic_efficiency"]["ef_delta_pct"], 0)

        flag_codes = {f["code"] for f in analysis["safety_flags"]}
        self.assertIn("ACWR_SPIKE", flag_codes)
        self.assertIn("AUTONOMIC_FATIGUE", flag_codes)
        self.assertIn("SLEEP_DEFICIT", flag_codes)
        self.assertIn("recent_recovery", analysis)
        self.assertEqual(len(analysis["recent_recovery"]), 28)
        self.assertAlmostEqual(analysis["recovery_summary"]["resting_hr"]["avg_prior_21d"], 50.0)
        self.assertAlmostEqual(analysis["recovery_summary"]["resting_hr"]["delta_7d_vs_prior_21d"], 7.0)

    def test_tcx_lap_extension_cadence_tz_offset_and_non_running_filter(self) -> None:
        self.assertFalse(analyze_runner.is_running_type("track_cycling"))
        self.assertFalse(analyze_runner.is_running_type("treadmill_walking"))
        self.assertFalse(analyze_runner.is_running_type("elliptical"))
        self.assertTrue(analyze_runner.is_running_type("trail_running"))

        tcx = self.tmp / "late_utc.tcx"
        tcx.write_text(
            """<?xml version="1.0" encoding="UTF-8"?>
<TrainingCenterDatabase xmlns="http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2">
  <Activities>
    <Activity Sport="Running">
      <Id>2026-03-28T23:30:00Z</Id>
      <Lap StartTime="2026-03-28T23:30:00Z">
        <TotalTimeSeconds>600</TotalTimeSeconds>
        <DistanceMeters>2000</DistanceMeters>
        <AverageHeartRateBpm><Value>145</Value></AverageHeartRateBpm>
        <Extensions><LX><AvgRunCadence>89</AvgRunCadence></LX></Extensions>
      </Lap>
    </Activity>
  </Activities>
</TrainingCenterDatabase>""",
            encoding="utf-8",
        )
        tz = analyze_runner.parse_tz_offset("+08:00")
        acts, _ = analyze_runner.load_tcx_input(tcx, tz_offset=tz)
        self.assertEqual(len(acts), 1)
        self.assertEqual(acts[0]["date"], "2026-03-29")
        self.assertEqual(acts[0]["avg_cadence_spm"], 178.0)
        self.assertEqual(acts[0]["start_time_gmt"], "2026-03-28T23:30:00Z")

    def test_height_weight_freshness_gate_and_user_override(self) -> None:
        import datetime as dt

        as_of = dt.date(2026, 4, 15)
        # Missing height & stale weight (45 days old) -> must ask runner
        bm_stale = analyze_runner.compute_body_metrics(
            {"height_cm": None, "weight_kg": 72.0, "weight_date": "2026-03-01", "weight_source": "garmin_weigh_in"},
            as_of=as_of,
        )
        self.assertTrue(bm_stale["weight_is_stale"])
        self.assertTrue(bm_stale["needs_user_height_weight"])
        self.assertEqual(bm_stale["weight_age_days"], 45)
        self.assertIn("45 days old", bm_stale["prompt_reason"])

        # Fresh weight (10 days old) + height present -> no prompt needed & BMI computed
        bm_fresh = analyze_runner.compute_body_metrics(
            {"height_cm": 175.0, "weight_kg": 70.0, "weight_date": "2026-04-05", "weight_source": "garmin_weigh_in"},
            as_of=as_of,
        )
        self.assertFalse(bm_fresh["weight_is_stale"])
        self.assertFalse(bm_fresh["needs_user_height_weight"])
        self.assertEqual(bm_fresh["bmi"], 22.9)

        # User-supplied current height & weight clears prompt and marks self-reported
        bm_override = analyze_runner.compute_body_metrics(
            {"height_cm": None, "weight_kg": 72.0, "weight_date": "2026-01-01"},
            as_of=as_of,
            height_cm_override=170.0,
            weight_kg_override=66.5,
        )
        self.assertFalse(bm_override["needs_user_height_weight"])
        self.assertEqual(bm_override["height_source"], "user_self_reported")
        self.assertEqual(bm_override["weight_source"], "user_self_reported")
        self.assertEqual(bm_override["weight_date"], "2026-04-15")
        self.assertEqual(bm_override["bmi"], 23.0)


class TestRenderReport(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp = Path(self.tmpdir.name)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_html_xss_escape_svg_ics_and_csv(self) -> None:
        examples_dir = SCRIPTS_DIR.parent / "examples"
        analysis = json.loads((examples_dir / "sample-analysis.json").read_text(encoding="utf-8"))
        plan = json.loads((examples_dir / "sample-plan.json").read_text(encoding="utf-8"))

        # Inject XSS probe into plan title and session title
        plan["plan_title"] = '<script>alert("xss")</script> 10K Plan'
        plan["sessions"][1]["title"] = 'Easy <img src=x onerror=alert(1)> Run'

        html_out = render_report.render_html_report(analysis, plan)
        self.assertIn("<!DOCTYPE html>", html_out)
        self.assertIn("<svg ", html_out)
        self.assertNotIn("<script>alert", html_out)
        self.assertNotIn("<img src=x", html_out)
        self.assertIn("&lt;script&gt;alert", html_out)

        ics_default = render_report.render_ics(plan, include_rest=False)
        self.assertIn("BEGIN:VCALENDAR", ics_default)
        self.assertNotIn("SUMMARY:Rest & Mobility", ics_default)
        self.assertIn("DTSTART;VALUE=DATE:20260407", ics_default)

        ics_with_rest = render_report.render_ics(plan, include_rest=True)
        self.assertIn("SUMMARY:Rest & Mobility", ics_with_rest)

        csv_out = self.tmp / "plan.csv"
        render_report.write_plan_csv(plan, csv_out)
        with csv_out.open("r", encoding="utf-8-sig") as fh:
            rows = list(csv.DictReader(fh))
        self.assertEqual(len(rows), len(plan["sessions"]))

    def test_ef_chart_handles_nulls_and_ics_folds_long_utf8_lines(self) -> None:
        html_snip = render_report.svg_ef_trend_chart(
            {
                "series": [
                    {"date": "2026-03-01", "ef": None, "avg_hr": 145},
                    {"date": "2026-03-10", "ef": 1.21, "avg_hr": 144},
                    {"date": "2026-03-20", "ef": 1.24, "avg_hr": 143},
                ]
            }
        )
        self.assertIn("<polyline", html_snip)

        long_plan = {
            "plan_title": "有氧基础与乳酸阈值提升训练计划（含长标题用于验证 RFC 5545 字节折行规范）",
            "safety_status": {"downgrade_rule": "睡眠不足6小时或晨脉升高超过5次/分钟时自动降级为轻松跑30分钟"},
            "sessions": [
                {
                    "week": 1,
                    "date": "2026-04-07",
                    "session_type": "Threshold",
                    "title": "热身2公里 + 3组6分钟乳酸阈值跑（组间慢跑2分钟）+ 冷身2公里",
                    "target_distance_km": 9.0,
                    "target_duration_min": 50,
                    "pace_target": "4:35-4:45 /km",
                    "hr_rpe_target": "165-172 bpm / RPE 7",
                    "purpose": "提升乳酸清除能力与10公里巡航配速稳定性",
                    "status": "Recommended",
                }
            ],
        }
        ics_text = render_report.render_ics(long_plan)
        for line in ics_text.split("\r\n"):
            if line:
                self.assertLessEqual(len(line.encode("utf-8")), 75)


class TestUpdateLogs(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.ws = Path(self.tmpdir.name) / "ws"

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_init_dedup_in_place_feedback_and_recovery_upsert(self) -> None:
        update_logs.init_workspace(self.ws)
        self.assertTrue((self.ws / "current-status.md").exists())
        self.assertTrue((self.ws / "running-log.csv").exists())
        self.assertTrue((self.ws / "recovery-log.csv").exists())

        # Log run twice with same activity_id -> must stay 1 row (no duplicate mileage)
        rc1 = update_logs.main(
            [
                "log-run",
                "--workspace", str(self.ws),
                "--date", "2026-04-07",
                "--start-time", "2026-04-07T07:00:00+08:00",
                "--activity-id", "55501",
                "--type", "Easy",
                "--distance-km", "7.0",
                "--duration-min", "40.0",
                "--avg-pace", "5:43",
                "--avg-hr", "142",
                "--rpe", "4",
                "--in-run-feeling", "Smooth",
            ]
        )
        self.assertEqual(rc1, 0)

        rc2 = update_logs.main(
            [
                "log-run",
                "--workspace", str(self.ws),
                "--date", "2026-04-07",
                "--start-time", "2026-04-07T07:00:00+08:00",
                "--activity-id", "55501",
                "--distance-km", "7.0",
            ]
        )
        self.assertEqual(rc2, 0)

        # Update delayed 24h feedback in-place
        rc3 = update_logs.main(
            [
                "update-feedback",
                "--workspace", str(self.ws),
                "--activity-id", "55501",
                "--delayed-24h", "Calves fresh next morning",
                "--notes", "Ready for Threshold",
            ]
        )
        self.assertEqual(rc3, 0)

        with (self.ws / "running-log.csv").open("r", encoding="utf-8-sig") as fh:
            run_rows = list(csv.DictReader(fh))
        self.assertEqual(len(run_rows), 1)
        self.assertEqual(run_rows[0]["distance_km"], "7.0")
        self.assertEqual(run_rows[0]["delayed_24h_feedback"], "Calves fresh next morning")
        self.assertEqual(run_rows[0]["notes"], "Ready for Threshold")

        # Recovery upsert by date -> stays 1 row
        update_logs.main(
            [
                "log-recovery",
                "--workspace", str(self.ws),
                "--date", "2026-04-08",
                "--rhr", "51",
                "--hrv", "60",
                "--sleep-hours", "7.6",
            ]
        )
        update_logs.main(
            [
                "log-recovery",
                "--workspace", str(self.ws),
                "--date", "2026-04-08",
                "--subjective-fatigue", "Low (2/10)",
                "--plan-adjustment", "Proceed as planned",
            ]
        )
        with (self.ws / "recovery-log.csv").open("r", encoding="utf-8-sig") as fh:
            rec_rows = list(csv.DictReader(fh))
        self.assertEqual(len(rec_rows), 1)
        self.assertEqual(rec_rows[0]["resting_hr"], "51")
        self.assertEqual(rec_rows[0]["subjective_fatigue"], "Low (2/10)")

        # Update current-status.md
        update_logs.main(
            [
                "set-status",
                "--workspace", str(self.ws),
                "--phase", "Phase 1 Base",
                "--readiness", "GREEN",
                "--next-session", "2026-04-09 Threshold 8 km",
                "--next-state", "Scheduled on Garmin Web",
                "--updated-at", "2026-04-08",
            ]
        )
        status_text = (self.ws / "current-status.md").read_text(encoding="utf-8")
        self.assertIn("Scheduled on Garmin Web", status_text)
        self.assertIn("2026-04-09 Threshold 8 km", status_text)

    def test_import_recovery_from_analysis_json(self) -> None:
        examples_dir = SCRIPTS_DIR.parent / "examples"
        sample_analysis = examples_dir / "sample-analysis.json"
        rc = update_logs.main(
            [
                "log-recovery",
                "--workspace", str(self.ws),
                "--from-analysis", str(sample_analysis),
            ]
        )
        self.assertEqual(rc, 0)
        with (self.ws / "recovery-log.csv").open("r", encoding="utf-8-sig") as fh:
            rec_rows = list(csv.DictReader(fh))
        self.assertEqual(len(rec_rows), 1)
        self.assertEqual(rec_rows[0]["date"], "2026-03-31")
        self.assertEqual(rec_rows[0]["resting_hr"], "51.0")
        self.assertEqual(rec_rows[0]["hrv_ms"], "60.0")


class TestFetchGarminPersonalApi(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp = Path(self.tmpdir.name)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_date_chunks_and_token_parsing(self) -> None:
        import datetime as dt

        chunks = fetch_garmin.iter_date_chunks(dt.date(2026, 1, 1), dt.date(2026, 3, 31), max_days=28)
        self.assertEqual(len(chunks), 4)
        self.assertEqual(chunks[0], ("2026-01-01", "2026-01-28"))
        self.assertEqual(chunks[-1][1], "2026-03-31")

        chunks_365 = fetch_garmin.iter_date_chunks(dt.date(2025, 4, 1), dt.date(2026, 3, 31), max_days=28)
        self.assertEqual(len(chunks_365), 14)
        self.assertEqual(chunks_365[0][0], "2025-04-01")
        self.assertEqual(chunks_365[-1][1], "2026-03-31")

        # Raw JWT text response (Garmin Personal API default)
        self.assertEqual(fetch_garmin.parse_token_response("eyJhbGciOiJIUzI1NiJ9.payload.sig\n"), "eyJhbGciOiJIUzI1NiJ9.payload.sig")
        # JSON object fallback
        self.assertEqual(fetch_garmin.parse_token_response('{"access_token": "tok_abc"}'), "tok_abc")
        # JSON string literal fallback
        self.assertEqual(fetch_garmin.parse_token_response('"jwt_quoted"'), "jwt_quoted")

    def test_personal_api_collector_auto_region_gps_strip_and_analyze(self) -> None:
        import datetime as dt

        fake_api_key = "gpk_test_secret_123456"
        fake_jwt = "eyJhbGciOiJIUzI1NiJ9.fake_bearer_token.sig"
        calls: list[tuple[str, str]] = []

        def fake_http(method: str, url: str, headers: dict, timeout: int):
            calls.append((method, url))
            # Auto-region test: global returns 401, cn succeeds with raw JWT text
            if method == "POST" and "personal.connectapi.garmin.com" in url:
                return 401, "Unauthorized"
            if method == "POST" and "personal.connectapi.garmin.cn" in url:
                self.assertEqual(headers.get("Authorization"), f"ApiKey {fake_api_key}")
                return 200, fake_jwt

            self.assertEqual(headers.get("Authorization"), f"Bearer {fake_jwt}")
            if "/activitylist-service/activities/search/activities" in url:
                return 200, json.dumps(
                    [
                        {
                            "activityId": 8801,
                            "activityName": "Morning Easy",
                            "activityType": {"typeKey": "running"},
                            "startTimeLocal": "2026-03-29 07:10:00",
                            "duration": 2400,
                            "distance": 8000,
                            "averageHR": 144,
                            "maxHR": 156,
                            "startLatitude": 31.2304,
                            "startLongitude": 121.4737,
                            "locationName": "Hidden Home Park",
                        },
                        {
                            "activityId": 8802,
                            "activityName": "Track Bike",
                            "activityType": {"typeKey": "track_cycling"},
                            "startTimeLocal": "2026-03-28 08:00:00",
                            "duration": 1800,
                            "distance": 15000,
                        },
                        {
                            "activityId": 8803,
                            "activityName": "Too Old Run",
                            "activityType": {"typeKey": "running"},
                            "startTimeLocal": "2025-10-01 07:00:00",
                            "duration": 1800,
                            "distance": 5000,
                        },
                    ]
                )
            if "/hrTimeInZones" in url:
                return 200, json.dumps([{"zoneNumber": 2, "secsInZone": 2000}, {"zoneNumber": 3, "secsInZone": 400}])
            if "/splits" in url:
                return 404, "Not Found"
            if "/usersummary-service/v2/dailysummaries" in url:
                return 200, json.dumps(
                    [{"calendarDate": "2026-03-29", "restingHeartRate": 50, "averageStressLevel": 22, "bodyBatteryHighestValue": 91, "bodyBatteryLowestValue": 38}]
                )
            if "/hrv-service/hrv/daily/" in url:
                return 200, json.dumps({"hrvSummaries": [{"calendarDate": "2026-03-29", "lastNightAvg": 64, "weeklyAvg": 62, "status": "BALANCED"}]})
            if "/sleep-service/sleep/dailySleepSummariesByDate" in url:
                return 200, json.dumps([{"calendarDate": "2026-03-29", "sleepTimeSeconds": 27000, "sleepScores": {"overall": {"value": 84}}}])
            if "/userprofile-service/userprofile/settings" in url:
                return 200, json.dumps({"userData": {"height": 172.0, "weight": 71000.0}})
            if "/weight-service/weight/range/" in url:
                return 200, json.dumps(
                    {"dailyWeightSummaries": [{"summaryDate": "2026-03-20", "latestWeight": {"calendarDate": "2026-03-20", "weight": 69500.0}}]}
                )
            if "/metrics-service/metrics/maxmet/daily/" in url:
                return 200, json.dumps([{"generic": {"vo2MaxPreciseValue": 49.3}}])
            return 404, "Not Found"

        collector = fetch_garmin.GarminPersonalApiCollector(
            api_key=fake_api_key, region="auto", http_func=fake_http, sleep_sec=0.0
        )
        # Default collect window is 365 days; test custom 30d window and 365d window including older run
        payload = collector.collect(days=30, end_date=dt.date(2026, 3, 30), details_limit=5)
        self.assertEqual(payload["source"], "garmin_personal_api")
        self.assertEqual(payload["region"], "cn")
        self.assertEqual(len(payload["activities"]), 1)
        self.assertEqual(payload["activities"][0]["activity_id"], "8801")

        # 1-year window includes the 2025-10-01 run too
        collector_1y = fetch_garmin.GarminPersonalApiCollector(
            api_key=fake_api_key, region="auto", http_func=fake_http, sleep_sec=0.0
        )
        payload_1y = collector_1y.collect(days=365, recovery_days=28, end_date=dt.date(2026, 3, 30), details_limit=5)
        self.assertEqual(len(payload_1y["activities"]), 2)
        self.assertEqual(payload["activities"][0]["hr_zones_sec"]["z2"], 2000.0)
        self.assertEqual(payload["athlete_profile"]["vo2max_running"], 49.3)
        self.assertEqual(payload["athlete_profile"]["height_cm"], 172.0)
        self.assertEqual(payload["athlete_profile"]["weight_kg"], 69.5)
        self.assertEqual(payload["athlete_profile"]["weight_date"], "2026-03-20")
        self.assertEqual(len(payload["recovery_daily"]), 1)
        self.assertEqual(payload["recovery_daily"][0]["resting_hr"], 50.0)
        self.assertEqual(payload["recovery_daily"][0]["hrv_overnight_ms"], 64.0)
        self.assertEqual(payload["recovery_daily"][0]["sleep_hours"], 7.5)
        self.assertEqual(payload["recovery_daily"][0]["body_battery_high"], 91.0)

        dumped = json.dumps(payload)
        for forbidden in (fake_api_key, fake_jwt, "31.2304", "121.4737", "Hidden Home Park"):
            self.assertNotIn(forbidden, dumped)

        # Feed exported JSON directly into analyze_runner.py end-to-end
        raw_path = self.tmp / "garmin-export.json"
        raw_path.write_text(dumped, encoding="utf-8")
        out_json = self.tmp / "analysis.json"
        out_md = self.tmp / "analysis.md"
        rc = analyze_runner.main(["--input", str(raw_path), "--out-json", str(out_json), "--out-md", str(out_md)])
        self.assertEqual(rc, 0)
        self.assertTrue(out_json.exists() and out_md.exists())
        analysis = json.loads(out_json.read_text(encoding="utf-8"))
        self.assertEqual(analysis["summary_90d"]["total_runs"], 1)
        self.assertEqual(analysis["recovery_summary"]["hrv_overnight_ms"]["latest"], 64.0)
        self.assertFalse(analysis["body_metrics"]["needs_user_height_weight"])
        self.assertEqual(analysis["body_metrics"]["bmi"], 23.5)

        # Render detailed HTML situation analysis from freshly built analysis
        html_detail = render_report.render_html_report(
            analysis,
            {
                "plan_title": "3-Week Adaptive Plan",
                "assessment_summary": "Solid aerobic base.",
                "fact_layers": {"measured": "69.5 kg", "self_reported": "No pain", "inferred": "Ready"},
                "key_limiters": ["Keep easy runs easy"],
                "sessions": [],
            },
        )
        self.assertIn("12-Month Volume History", html_detail)
        self.assertIn("Recovery &amp; Sleep Baselines", html_detail)
        self.assertIn("Detailed Situation Diagnosis", html_detail)
        self.assertIn("69.5 kg", html_detail)
        self.assertIn("23.5", html_detail)

        # Auto-detect Chinese HTML output when plan contains Chinese text or language='zh'
        html_zh = render_report.render_html_report(
            analysis,
            {
                "plan_title": "未来 3 周自适应跑步训练方案",
                "language": "zh",
                "assessment_summary": "近 1 年耐力基础稳健，适合进入 3 周有氧进阶周期。",
                "fact_layers": {"measured": "69.5 kg", "self_reported": "无伤痛", "inferred": "状态良好"},
                "key_limiters": ["轻松跑严格控心率"],
                "sessions": [],
            },
        )
        self.assertIn('<html lang="zh-CN">', html_zh)
        self.assertIn("当前情况详细分析", html_zh)
        self.assertIn("近 12 个月月跑量历史", html_zh)
        self.assertIn("恢复与睡眠基线对比", html_zh)
        self.assertIn("身高", html_zh)
        self.assertIn("体重", html_zh)


class TestExportGarminWorkouts(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp = Path(self.tmpdir.name)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_export_bundle_skips_rest_builds_steps_and_parses_targets(self) -> None:
        examples_dir = SCRIPTS_DIR.parent / "examples"
        out_json = self.tmp / "garmin-workouts.json"
        out_md = self.tmp / "preview.md"
        rc = export_garmin_workouts.main(
            [
                "--plan", str(examples_dir / "sample-plan.json"),
                "--out-json", str(out_json),
                "--out-md", str(out_md),
            ]
        )
        self.assertEqual(rc, 0)
        bundle = json.loads(out_json.read_text(encoding="utf-8"))
        # sample-plan.json has 6 sessions: 2 Rest + 4 runs
        self.assertEqual(bundle["workout_count"], 4)
        self.assertEqual(bundle["skipped_rest_days"], 2)

        # Threshold run (8 km) should auto-expand into warmup + main interval + cooldown
        threshold = next(w for w in bundle["workouts"] if w["session_type"] == "Threshold")
        steps = threshold["workout_payload"]["workoutSegments"][0]["workoutSteps"]
        self.assertEqual(len(steps), 3)
        self.assertEqual(steps[0]["stepType"]["stepTypeKey"], "warmup")
        self.assertEqual(steps[1]["stepType"]["stepTypeKey"], "interval")
        self.assertEqual(steps[1]["targetType"]["workoutTargetTypeKey"], "heart.rate.zone")
        self.assertEqual(steps[1]["targetValueOne"], 165.0)
        self.assertEqual(steps[1]["targetValueTwo"], 172.0)
        self.assertEqual(steps[2]["stepType"]["stepTypeKey"], "cooldown")

        # Pace mode parses min/km into m/s (slower m/s, faster m/s)
        p_lo, p_hi = export_garmin_workouts.parse_pace_range_mps("5:40-6:00 /km")
        self.assertAlmostEqual(p_lo, round(1000.0 / 360.0, 4))
        self.assertAlmostEqual(p_hi, round(1000.0 / 340.0, 4))

        md = out_md.read_text(encoding="utf-8")
        self.assertIn("2026-04-09", md)
        self.assertNotIn("2026-04-06", md)  # Rest day excluded


if __name__ == "__main__":
    unittest.main()
