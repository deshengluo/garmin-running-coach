#!/usr/bin/env python3
"""
Garmin Running Coach — Visual HTML Report & Calendar Exporter (Pure Python 3 Stdlib)

Generates:
  1. Self-contained single-file HTML assessment & training report with inline SVG charts
  2. RFC 5545 .ics calendar file for Apple/Google/Outlook Calendar import
  3. UTF-8 BOM .csv training schedule for Excel/Sheets import
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import json
import sys
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional


def esc(val: Any) -> str:
    if val is None or val == "":
        return "—"
    return html.escape(str(val), quote=True)


def fmt_num(val: Optional[float], decimals: int = 1, suffix: str = "") -> str:
    if val is None:
        return "—"
    if decimals == 0:
        return f"{int(round(float(val)))}{suffix}"
    return f"{float(val):.{decimals}f}{suffix}"


def format_pace(sec_per_km: Optional[float]) -> str:
    if sec_per_km is None or sec_per_km <= 0:
        return "—"
    total_sec = int(round(sec_per_km))
    mins, secs = divmod(total_sec, 60)
    return f"{mins}:{secs:02d} /km"


def _has_cjk(obj: Any) -> bool:
    if isinstance(obj, str):
        return any("\u4e00" <= ch <= "\u9fff" for ch in obj)
    if isinstance(obj, dict):
        return any(_has_cjk(v) for v in obj.values())
    if isinstance(obj, list):
        return any(_has_cjk(v) for v in obj)
    return False


def resolve_lang(lang_arg: str, analysis: Optional[Dict[str, Any]], plan: Optional[Dict[str, Any]]) -> str:
    if lang_arg and lang_arg.lower() != "auto":
        return "zh" if lang_arg.lower().startswith("zh") else "en"
    plan_lang = str((plan or {}).get("language") or "").strip().lower()
    if plan_lang.startswith("zh"):
        return "zh"
    if plan_lang.startswith("en"):
        return "en"
    if _has_cjk(plan) or _has_cjk((analysis or {}).get("recent_activities")):
        return "zh"
    return "en"


I18N: Dict[str, Dict[str, str]] = {
    "en": {
        "html_lang": "en",
        "default_title": "Garmin Running Assessment",
        "subtitle": "Self-contained detailed report by garmin-running-coach &bull; Zero GPS coordinates stored &bull; Not medical advice",
        "eyebrow_plan": "ROLLING TRAINING PLAN",
        "goal_label": "Goal",
        "target_date_label": "Target Date",
        "outcome_label": "Outcome",
        "safety_label": "Safety",
        "readiness_label": "Readiness",
        "downgrade_label": "Downgrade Rule",
        "eyebrow_analysis": "CURRENT SITUATION ANALYSIS",
        "to_word": "to",
        "snapshot_h2": "Fitness, Durability &amp; Readiness Snapshot",
        "height_label": "Height",
        "weight_label": "Weight",
        "bmi_label": "BMI",
        "fresh_badge": "Fresh (&le; 30d)",
        "stale_badge": "Needs Current Height/Weight",
        "kpi_1y": "1-Year Volume",
        "kpi_90d": "90d Volume",
        "kpi_pace_hr": "Avg Pace / HR",
        "kpi_acwr": "ACWR (7d / 28d)",
        "kpi_ef": "EF Trend (28d)",
        "kpi_rhr_hrv": "7d RHR / HRV",
        "kpi_sleep": "7d Sleep Avg",
        "runs_word": "runs",
        "longest_word": "Longest",
        "avg_hr_word": "Avg HR",
        "delta_prior": "Delta vs prior",
        "base_28d": "28d Base",
        "base_28_365": "28d / 365d Base",
        "flags_h3": "Active Safety Flags",
        "diag_h2": "Detailed Situation Diagnosis &amp; Fact Layering",
        "col_fact_layer": "Fact Layer",
        "col_key_obs": "Key Observations",
        "layer_measured": "Measured (Garmin)",
        "layer_self": "Self-Reported (Runner)",
        "layer_inferred": "Inferred (Coach)",
        "limiters_h3": "Key Limiters &amp; Next 3-Week Priorities",
        "monthly_h2": "12-Month Volume History (1-Year Durability)",
        "weekly_chart_h2": "12-Week Volume &amp; Longest Run",
        "intensity_h2": "Intensity Distribution",
        "ef_h2": "Aerobic Efficiency (EF) Trend",
        "rec_table_h2": "Recovery &amp; Sleep Baselines (7d vs 28d / 90d / 365d)",
        "weekly_table_h2": "Weekly Load Breakdown",
        "zones_h2": "Dual-Anchor Training Zones",
        "plan_prog_h2": "Planned Weekly Progression",
        "schedule_h2": "Daily Training Schedule",
        "col_month": "Month",
        "col_week": "Week",
        "col_wk": "Wk",
        "col_start": "Start",
        "col_date": "Date",
        "col_day": "Day",
        "col_type": "Type",
        "col_workout": "Workout",
        "col_runs": "Runs",
        "col_dist_km": "Distance (km)",
        "col_dist": "Dist",
        "col_dur_h": "Duration (h)",
        "col_dur_min": "Duration (min)",
        "col_time": "Time",
        "col_longest_km": "Longest (km)",
        "col_avg_pace": "Avg Pace",
        "col_pace": "Pace",
        "col_avg_hr": "Avg HR",
        "col_hr_rpe": "HR / RPE",
        "col_ef": "EF",
        "col_wow": "WoW",
        "col_metric": "Metric",
        "col_latest": "Latest",
        "col_7d": "7d Avg",
        "col_28d": "28d Avg",
        "col_90d": "90d Avg",
        "col_365d": "365d Avg",
        "col_7v28": "7d vs 28d",
        "col_zone": "Zone",
        "col_pace_anchor": "Pace Anchor",
        "col_hr_anchor": "HR Anchor",
        "col_rpe": "RPE",
        "col_purpose": "Purpose",
        "col_status": "Status",
        "leg_monthly": "Monthly Distance (km)",
        "leg_weekly": "Weekly Distance (km)",
        "leg_longest": "Longest Run (km)",
        "leg_easy_target": "80% Easy Target",
        "leg_easy": "Easy (Z1-Z2)",
        "leg_mod": "Moderate (Z3)",
        "leg_hard": "Hard (Z4-Z5)",
        "leg_build": "Build Week (km)",
        "leg_cutback": "Cutback / Taper Week",
        "no_weekly": "No weekly volume data available.",
        "no_ef": "Need at least 2 qualifying runs (>= 15 min with HR) to plot Aerobic Efficiency trend.",
        "no_intensity": "Intensity distribution unavailable (no HR zone or max HR telemetry).",
        "rec_rhr": "Resting HR (bpm)",
        "rec_hrv": "Overnight HRV (ms)",
        "rec_sleep_h": "Sleep Duration (h)",
        "rec_sleep_s": "Sleep Score",
        "rec_stress": "Stress Avg",
        "rec_bb": "Body Battery High",
        "rec_tr": "Training Readiness",
        "footer_gen": "Generated on",
    },
    "zh": {
        "html_lang": "zh-CN",
        "default_title": "佳明跑步当前情况评估报告",
        "subtitle": "由 garmin-running-coach 生成的单文件详细分析文档 &bull; 零 GPS 坐标存储 &bull; 非医疗诊断建议",
        "eyebrow_plan": "滚动推荐训练计划",
        "goal_label": "目标",
        "target_date_label": "目标日期",
        "outcome_label": "预期目标",
        "safety_label": "安全状态",
        "readiness_label": "准备度评估",
        "downgrade_label": "灵活降级规则",
        "eyebrow_analysis": "当前情况详细分析",
        "to_word": "至",
        "snapshot_h2": "耐力底子、负荷与恢复总览",
        "height_label": "身高",
        "weight_label": "体重",
        "bmi_label": "BMI",
        "fresh_badge": "30 天内有效",
        "stale_badge": "需补充当前身高体重",
        "kpi_1y": "近 1 年总跑量",
        "kpi_90d": "近 90 天跑量",
        "kpi_pace_hr": "均配速 / 均心率",
        "kpi_acwr": "急慢性负荷比 (ACWR)",
        "kpi_ef": "有氧效率 EF (28天)",
        "kpi_rhr_hrv": "7天静息心率 / HRV",
        "kpi_sleep": "7天平均睡眠",
        "runs_word": "次跑",
        "longest_word": "最长",
        "avg_hr_word": "均心",
        "delta_prior": "较前期变化",
        "base_28d": "28天基线",
        "base_28_365": "28天 / 365天基线",
        "flags_h3": "当前安全红旗提醒",
        "diag_h2": "当前情况深度诊断与事实分层",
        "col_fact_layer": "信息分层",
        "col_key_obs": "核心观察",
        "layer_measured": "佳明实测数据",
        "layer_self": "跑者自述反馈",
        "layer_inferred": "教练综合推断",
        "limiters_h3": "主要限制因素与未来 3 周重点",
        "monthly_h2": "近 12 个月月跑量历史（1 年耐力底子）",
        "weekly_chart_h2": "近 12 周周跑量与最长单次趋势",
        "intensity_h2": "训练强度分布",
        "ef_h2": "有氧效率 (EF) 趋势",
        "rec_table_h2": "恢复与睡眠基线对比（7天 vs 28 / 90 / 365天）",
        "weekly_table_h2": "近 12 周负荷明细",
        "zones_h2": "双锚定训练区间（配速 + 心率 / RPE）",
        "plan_prog_h2": "推荐计划周跑量规划",
        "schedule_h2": "逐日训练课表",
        "col_month": "月份",
        "col_week": "周次",
        "col_wk": "周",
        "col_start": "起始日期",
        "col_date": "日期",
        "col_day": "星期",
        "col_type": "类型",
        "col_workout": "训练内容",
        "col_runs": "次数",
        "col_dist_km": "距离 (km)",
        "col_dist": "距离",
        "col_dur_h": "时长 (h)",
        "col_dur_min": "时长 (min)",
        "col_time": "时长",
        "col_longest_km": "最长单次 (km)",
        "col_avg_pace": "均配速",
        "col_pace": "配速锚点",
        "col_avg_hr": "均心率",
        "col_hr_rpe": "心率 / RPE 锚点",
        "col_ef": "有氧效率",
        "col_wow": "周环比",
        "col_metric": "指标",
        "col_latest": "最新值",
        "col_7d": "7天均值",
        "col_28d": "28天均值",
        "col_90d": "90天均值",
        "col_365d": "365天均值",
        "col_7v28": "7天 vs 28天",
        "col_zone": "区间",
        "col_pace_anchor": "配速锚点",
        "col_hr_anchor": "心率锚点",
        "col_rpe": "体感 RPE",
        "col_purpose": "训练目的",
        "col_status": "状态",
        "leg_monthly": "月跑量 (km)",
        "leg_weekly": "周跑量 (km)",
        "leg_longest": "最长单次 (km)",
        "leg_easy_target": "80% 轻松跑参考线",
        "leg_easy": "轻松 (Z1-Z2)",
        "leg_mod": "中等 (Z3)",
        "leg_hard": "高强度 (Z4-Z5)",
        "leg_build": "进阶周 (km)",
        "leg_cutback": "减量 / 恢复周",
        "no_weekly": "暂无周跑量数据。",
        "no_ef": "至少需要 2 次 >= 15 分钟且含心率的跑步记录才能绘制有氧效率趋势。",
        "no_intensity": "暂无强度分布数据（缺少心率区间或最大心率记录）。",
        "rec_rhr": "静息心率 (bpm)",
        "rec_hrv": "夜间 HRV (ms)",
        "rec_sleep_h": "睡眠时长 (h)",
        "rec_sleep_s": "睡眠得分",
        "rec_stress": "平均压力",
        "rec_bb": "最高身体电量",
        "rec_tr": "训练准备度",
        "footer_gen": "生成时间",
    },
}


def svg_monthly_volume_chart(monthly: List[Dict[str, Any]], t: Dict[str, str]) -> str:
    if not monthly or not any(float(x.get("distance_km") or 0) > 0 for x in monthly):
        return ""

    w, h = 760, 230
    pad_l, pad_r, pad_t, pad_b = 50, 20, 24, 48
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b

    max_dist = max([float(x.get("distance_km") or 0) for x in monthly] + [20.0])
    y_max = max(20.0, ((int(max_dist) // 20) + 1) * 20)

    n = len(monthly)
    slot_w = plot_w / max(1, n)
    bar_w = max(12.0, min(38.0, slot_w * 0.58))

    parts: List[str] = [
        f'<svg viewBox="0 0 {w} {h}" class="chart-svg" role="img" aria-label="12-Month Running Volume">',
    ]
    for i in range(5):
        val = y_max * (i / 4.0)
        y = pad_t + plot_h - (plot_h * (i / 4.0))
        parts.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{w - pad_r}" y2="{y:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
        parts.append(f'<text x="{pad_l - 8}" y="{y + 4:.1f}" text-anchor="end" font-size="11" fill="#64748b">{val:.0f}</text>')

    for idx, item in enumerate(monthly):
        dist = float(item.get("distance_km") or 0.0)
        cx = pad_l + slot_w * (idx + 0.5)
        bar_h = (dist / y_max) * plot_h
        bx = cx - bar_w / 2.0
        by = pad_t + plot_h - bar_h
        parts.append(
            f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bar_h:.1f}" rx="4" fill="#0ea5e9">'
            f'<title>{esc(item.get("month"))}: {dist:.1f} km ({int(item.get("runs") or 0)} runs, longest {float(item.get("longest_run_km") or 0):.1f} km)</title></rect>'
        )
        if dist > 0:
            parts.append(f'<text x="{cx:.1f}" y="{max(14.0, by - 5):.1f}" text-anchor="middle" font-size="10" fill="#0369a1">{dist:.0f}</text>')
        m_lbl = str(item.get("month") or "")
        short_m = m_lbl[2:] if len(m_lbl) == 7 else m_lbl
        parts.append(f'<text x="{cx:.1f}" y="{pad_t + plot_h + 18}" text-anchor="middle" font-size="10" fill="#475569">{esc(short_m)}</text>')

    parts.append(
        f'<rect x="{pad_l}" y="{h - 14}" width="10" height="10" rx="2" fill="#0ea5e9"/>'
        f'<text x="{pad_l + 15}" y="{h - 5}" font-size="11" fill="#475569">{t["leg_monthly"]}</text>'
    )
    parts.append("</svg>")
    return "\n".join(parts)


def svg_weekly_volume_chart(weekly: List[Dict[str, Any]], t: Dict[str, str]) -> str:
    if not weekly:
        return f'<p class="muted">{t["no_weekly"]}</p>'

    w, h = 760, 260
    pad_l, pad_r, pad_t, pad_b = 50, 20, 24, 52
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b

    max_dist = max([float(x.get("distance_km") or 0) for x in weekly] + [10.0])
    y_max = max(10.0, ((int(max_dist) // 10) + 1) * 10)

    n = len(weekly)
    slot_w = plot_w / max(1, n)
    bar_w = max(10.0, min(36.0, slot_w * 0.58))

    parts: List[str] = [
        f'<svg viewBox="0 0 {w} {h}" class="chart-svg" role="img" aria-label="Weekly Running Volume">',
    ]

    # Grid lines
    for i in range(5):
        val = y_max * (i / 4.0)
        y = pad_t + plot_h - (plot_h * (i / 4.0))
        parts.append(
            f'<line x1="{pad_l}" y1="{y:.1f}" x2="{w - pad_r}" y2="{y:.1f}" stroke="#e2e8f0" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{pad_l - 8}" y="{y + 4:.1f}" text-anchor="end" font-size="11" fill="#64748b">{val:.0f}</text>'
        )

    long_pts: List[str] = []
    for idx, item in enumerate(weekly):
        dist = float(item.get("distance_km") or 0.0)
        longest = float(item.get("longest_run_km") or 0.0)
        cx = pad_l + slot_w * (idx + 0.5)
        bar_h = (dist / y_max) * plot_h
        bx = cx - bar_w / 2.0
        by = pad_t + plot_h - bar_h
        fill = "#93c5fd" if item.get("is_partial_week") else "#2563eb"

        parts.append(
            f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bar_h:.1f}" rx="4" fill="{fill}">'
            f'<title>{esc(item.get("week_label"))}: {dist:.1f} km ({int(item.get("runs") or 0)} runs)</title></rect>'
        )
        if dist > 0:
            parts.append(
                f'<text x="{cx:.1f}" y="{max(14.0, by - 5):.1f}" text-anchor="middle" font-size="10" fill="#1e3a8a">{dist:.0f}</text>'
            )

        ly = pad_t + plot_h - (longest / y_max) * plot_h
        long_pts.append(f"{cx:.1f},{ly:.1f}")

        lbl = str(item.get("week_label") or "")
        short_lbl = lbl.split("-")[-1] if "-" in lbl else lbl
        parts.append(
            f'<text x="{cx:.1f}" y="{pad_t + plot_h + 18}" text-anchor="middle" font-size="11" fill="#475569">{esc(short_lbl)}</text>'
        )

    if len(long_pts) >= 2:
        parts.append(
            f'<polyline fill="none" stroke="#f97316" stroke-width="2.2" points="{" ".join(long_pts)}"/>'
        )
    for pt in long_pts:
        px, py = pt.split(",")
        parts.append(f'<circle cx="{px}" cy="{py}" r="3.2" fill="#f97316" stroke="#ffffff" stroke-width="1"/>')

    # Legend
    parts.append(
        f'<rect x="{pad_l}" y="{h - 16}" width="10" height="10" rx="2" fill="#2563eb"/>'
        f'<text x="{pad_l + 15}" y="{h - 7}" font-size="11" fill="#475569">{t["leg_weekly"]}</text>'
        f'<circle cx="{pad_l + 165}" cy="{h - 11}" r="4" fill="#f97316"/>'
        f'<text x="{pad_l + 174}" y="{h - 7}" font-size="11" fill="#475569">{t["leg_longest"]}</text>'
    )
    parts.append("</svg>")
    return "\n".join(parts)


def svg_ef_trend_chart(ef_data: Dict[str, Any], t: Optional[Dict[str, str]] = None) -> str:
    tr = t or I18N["en"]
    raw_series = ef_data.get("series") or []
    series = [p for p in raw_series if isinstance(p, dict) and p.get("ef") is not None]
    if len(series) < 2:
        return f'<p class="muted">{tr["no_ef"]}</p>'

    w, h = 760, 210
    pad_l, pad_r, pad_t, pad_b = 54, 20, 20, 38
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b

    vals = [float(p["ef"]) for p in series]
    v_min = min(vals)
    v_max = max(vals)
    pad = max(0.05, (v_max - v_min) * 0.2)
    y_min = max(0.0, v_min - pad)
    y_max = v_max + pad
    span = max(0.01, y_max - y_min)

    parts = [f'<svg viewBox="0 0 {w} {h}" class="chart-svg" role="img" aria-label="Aerobic Efficiency Trend">']
    for i in range(4):
        v = y_min + span * (i / 3.0)
        y = pad_t + plot_h - (plot_h * (i / 3.0))
        parts.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{w - pad_r}" y2="{y:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
        parts.append(f'<text x="{pad_l - 8}" y="{y + 4:.1f}" text-anchor="end" font-size="11" fill="#64748b">{v:.2f}</text>')

    pts: List[str] = []
    n = len(series)
    for idx, p in enumerate(series):
        ef = float(p["ef"])
        x = pad_l + (plot_w * idx / max(1, n - 1))
        y = pad_t + plot_h - ((ef - y_min) / span) * plot_h
        pts.append(f"{x:.1f},{y:.1f}")
        if idx == 0 or idx == n - 1 or idx == n // 2:
            parts.append(
                f'<text x="{x:.1f}" y="{h - 10}" text-anchor="middle" font-size="10" fill="#64748b">{esc(p.get("date"))}</text>'
            )

    parts.append(f'<polyline fill="none" stroke="#0d9488" stroke-width="2.5" points="{" ".join(pts)}"/>')
    for idx, pt in enumerate(pts):
        px, py = pt.split(",")
        p = series[idx]
        parts.append(
            f'<circle cx="{px}" cy="{py}" r="3.6" fill="#0d9488" stroke="#fff" stroke-width="1.2">'
            f'<title>{esc(p.get("date"))}: EF {p.get("ef")} (HR {p.get("avg_hr")})</title></circle>'
        )
    parts.append("</svg>")
    return "\n".join(parts)


def svg_intensity_bar(intensity: Dict[str, Any], t: Dict[str, str]) -> str:
    easy = intensity.get("easy_pct")
    mod = intensity.get("moderate_pct")
    hard = intensity.get("hard_pct")
    if easy is None or mod is None or hard is None:
        return f'<p class="muted">{t["no_intensity"]}</p>'

    w, h = 760, 74
    bar_x, bar_y, bar_w, bar_h = 10, 12, 740, 26
    ew = bar_w * (float(easy) / 100.0)
    mw = bar_w * (float(mod) / 100.0)
    hw = max(0.0, bar_w - ew - mw)
    marker_80 = bar_x + bar_w * 0.80

    return "\n".join(
        [
            f'<svg viewBox="0 0 {w} {h}" class="chart-svg" role="img" aria-label="Intensity Distribution">',
            f'<rect x="{bar_x}" y="{bar_y}" width="{ew:.1f}" height="{bar_h}" fill="#22c55e" rx="3"/>',
            f'<rect x="{bar_x + ew:.1f}" y="{bar_y}" width="{mw:.1f}" height="{bar_h}" fill="#f59e0b"/>',
            f'<rect x="{bar_x + ew + mw:.1f}" y="{bar_y}" width="{hw:.1f}" height="{bar_h}" fill="#ef4444" rx="3"/>',
            f'<line x1="{marker_80:.1f}" y1="{bar_y - 4}" x2="{marker_80:.1f}" y2="{bar_y + bar_h + 4}" stroke="#0f172a" stroke-width="1.5" stroke-dasharray="4 2"/>',
            f'<text x="{marker_80:.1f}" y="{bar_y + bar_h + 18}" text-anchor="middle" font-size="11" fill="#0f172a">{t["leg_easy_target"]}</text>',
            f'<text x="10" y="64" font-size="12" fill="#166534">{t["leg_easy"]}: {easy:.1f}%</text>',
            f'<text x="200" y="64" font-size="12" fill="#92400e">{t["leg_mod"]}: {mod:.1f}%</text>',
            f'<text x="410" y="64" font-size="12" fill="#991b1b">{t["leg_hard"]}: {hard:.1f}%</text>',
            "</svg>",
        ]
    )


def svg_plan_progression_chart(weekly_summary: List[Dict[str, Any]], t: Dict[str, str]) -> str:
    if not weekly_summary:
        return ""
    w, h = 760, 210
    pad_l, pad_r, pad_t, pad_b = 50, 20, 22, 46
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b
    max_d = max([float(x.get("target_distance_km") or 0) for x in weekly_summary] + [10.0])
    y_max = max(10.0, ((int(max_d) // 10) + 1) * 10)
    n = len(weekly_summary)
    slot_w = plot_w / max(1, n)
    bar_w = max(12.0, min(42.0, slot_w * 0.56))

    parts = [f'<svg viewBox="0 0 {w} {h}" class="chart-svg" role="img" aria-label="Planned Weekly Distance">']
    for i in range(4):
        val = y_max * (i / 3.0)
        y = pad_t + plot_h - (plot_h * (i / 3.0))
        parts.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{w - pad_r}" y2="{y:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
        parts.append(f'<text x="{pad_l - 8}" y="{y + 4:.1f}" text-anchor="end" font-size="11" fill="#64748b">{val:.0f}</text>')

    for idx, item in enumerate(weekly_summary):
        dist = float(item.get("target_distance_km") or 0.0)
        cx = pad_l + slot_w * (idx + 0.5)
        bh = (dist / y_max) * plot_h
        bx = cx - bar_w / 2.0
        by = pad_t + plot_h - bh
        color = "#10b981" if item.get("is_cutback") else "#4f46e5"
        parts.append(
            f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="4" fill="{color}">'
            f'<title>W{esc(item.get("week"))}: {dist:.1f} km — {esc(item.get("key_workout"))}</title></rect>'
        )
        parts.append(f'<text x="{cx:.1f}" y="{max(14.0, by - 5):.1f}" text-anchor="middle" font-size="10" fill="#1e1b4b">{dist:.0f}</text>')
        parts.append(f'<text x="{cx:.1f}" y="{pad_t + plot_h + 18}" text-anchor="middle" font-size="11" fill="#475569">W{esc(item.get("week"))}</text>')

    parts.append(
        f'<rect x="{pad_l}" y="{h - 14}" width="10" height="10" rx="2" fill="#4f46e5"/>'
        f'<text x="{pad_l + 15}" y="{h - 5}" font-size="11" fill="#475569">{t["leg_build"]}</text>'
        f'<rect x="{pad_l + 135}" y="{h - 14}" width="10" height="10" rx="2" fill="#10b981"/>'
        f'<text x="{pad_l + 150}" y="{h - 5}" font-size="11" fill="#475569">{t["leg_cutback"]}</text>'
    )
    parts.append("</svg>")
    return "\n".join(parts)


def render_html_report(
    analysis: Optional[Dict[str, Any]],
    plan: Optional[Dict[str, Any]],
    lang: str = "auto",
) -> str:
    resolved_lang = resolve_lang(lang, analysis, plan)
    t = I18N[resolved_lang]

    title = (
        (plan or {}).get("plan_title")
        or f"{t['default_title']} ({(analysis or {}).get('as_of_date', '')})"
    )

    sections: List[str] = []

    if plan:
        goal = plan.get("goal") or {}
        safety = plan.get("safety_status") or {}
        lvl = str(safety.get("level") or "GREEN").upper()
        badge_cls = "badge-green" if lvl == "GREEN" else ("badge-red" if lvl in ("RED", "HIGH") else "badge-amber")
        sections.append(
            f"""
            <section class="card">
              <div class="row-between">
                <div>
                  <span class="eyebrow">{t["eyebrow_plan"]}</span>
                  <h2>{esc(plan.get("plan_title"))}</h2>
                  <p class="muted">{t["goal_label"]}: {esc(goal.get("event"))} &bull; {t["target_date_label"]}: {esc(goal.get("target_date"))} &bull; {t["outcome_label"]}: {esc(goal.get("target_outcome"))}</p>
                </div>
                <span class="badge {badge_cls}">{t["safety_label"]}: {esc(lvl)}</span>
              </div>
              <p><strong>{t["readiness_label"]}:</strong> {esc(safety.get("summary"))}</p>
              <p><strong>{t["downgrade_label"]}:</strong> {esc(safety.get("downgrade_rule"))}</p>
            </section>
            """
        )

    if analysis:
        s365 = analysis.get("summary_365d") or {}
        s90 = analysis.get("summary_90d") or {}
        acwr = analysis.get("acwr") or {}
        ef = analysis.get("aerobic_efficiency") or {}
        rec = analysis.get("recovery_summary") or {}
        rhr = rec.get("resting_hr") or {}
        hrv = rec.get("hrv_overnight_ms") or {}
        slp = rec.get("sleep_hours") or {}
        prof = analysis.get("athlete_profile") or {}
        bm = analysis.get("body_metrics") or {}
        flags = analysis.get("safety_flags") or []
        dr = analysis.get("date_range_365d") or analysis.get("date_range_90d") or {}

        flag_html = ""
        if flags:
            items = "".join(
                f'<li><span class="tag tag-{esc(f.get("level", "CAUTION").lower())}">{esc(f.get("level"))}</span> <strong>{esc(f.get("code"))}:</strong> {esc(f.get("message"))}</li>'
                for f in flags
            )
            flag_html = f'<div class="alert"><h3>{t["flags_h3"]}</h3><ul>{items}</ul></div>'

        body_html = ""
        if bm:
            w_date_label = f" ({esc(bm.get('weight_date'))})" if bm.get("weight_date") else ""
            bm_badge = (
                f'<span class="tag tag-caution">{t["stale_badge"]}: {esc(bm.get("prompt_reason"))}</span>'
                if bm.get("needs_user_height_weight")
                else f'<span class="tag tag-ok">{t["fresh_badge"]}</span>'
            )
            body_html = (
                f'<div class="meta-bar">'
                f'<span><strong>{t["height_label"]}:</strong> {fmt_num(bm.get("height_cm"), 1, " cm")} ({esc(bm.get("height_source"))})</span>'
                f'<span><strong>{t["weight_label"]}:</strong> {fmt_num(bm.get("weight_kg"), 1, " kg")}{w_date_label} ({esc(bm.get("weight_source"))})</span>'
                f'<span><strong>{t["bmi_label"]}:</strong> {fmt_num(bm.get("bmi"), 1)}</span>'
                f'{bm_badge}</div>'
            )

        kpi_1y = ""
        if s365:
            kpi_1y = (
                f'<div class="kpi"><div class="kpi-label">{t["kpi_1y"]}</div>'
                f'<div class="kpi-val">{fmt_num(s365.get("total_distance_km"), 1, " km")}</div>'
                f'<div class="kpi-sub">{esc(s365.get("total_runs"))} {t["runs_word"]} &bull; ~{fmt_num(s365.get("avg_monthly_distance_km"), 1, " km/mo")} &bull; {t["longest_word"]} {fmt_num(s365.get("longest_run_km"), 1, " km")}</div></div>'
            )

        sections.append(
            f"""
            <section class="card">
              <span class="eyebrow">{t["eyebrow_analysis"]} ({esc(dr.get("start"))} {t["to_word"]} {esc(analysis.get("as_of_date"))})</span>
              <h2>{t["snapshot_h2"]}</h2>
              {body_html}
              <div class="kpi-grid">
                {kpi_1y}
                <div class="kpi"><div class="kpi-label">{t["kpi_90d"]}</div><div class="kpi-val">{fmt_num(s90.get("total_distance_km"), 1, " km")}</div><div class="kpi-sub">{esc(s90.get("total_runs"))} {t["runs_word"]} &bull; {t["longest_word"]} {fmt_num(s90.get("longest_run_km"), 1, " km")}</div></div>
                <div class="kpi"><div class="kpi-label">{t["kpi_pace_hr"]}</div><div class="kpi-val">{esc(format_pace(s90.get("avg_pace_sec_per_km")))}</div><div class="kpi-sub">{t["avg_hr_word"]} {fmt_num(s90.get("avg_hr"), 0, " bpm")} &bull; VO2 Max {fmt_num(prof.get("vo2max_running"), 1)}</div></div>
                <div class="kpi"><div class="kpi-label">{t["kpi_acwr"]}</div><div class="kpi-val">{fmt_num(acwr.get("acwr_distance"), 2)}</div><div class="kpi-sub">7d: {fmt_num(acwr.get("acute_distance_km_7d"), 1, " km")} vs {fmt_num(acwr.get("chronic_distance_weekly_avg_28d_km"), 1, " km/wk")}</div></div>
                <div class="kpi"><div class="kpi-label">{t["kpi_ef"]}</div><div class="kpi-val">{fmt_num(ef.get("recent_28d_ef_avg"), 3)}</div><div class="kpi-sub">{t["delta_prior"]}: {fmt_num(ef.get("ef_delta_pct"), 1, "%")}</div></div>
                <div class="kpi"><div class="kpi-label">{t["kpi_rhr_hrv"]}</div><div class="kpi-val">{fmt_num(rhr.get("avg_7d"), 1, " bpm")} / {fmt_num(hrv.get("avg_7d"), 1, " ms")}</div><div class="kpi-sub">{t["base_28d"]}: {fmt_num(rhr.get("avg_28d"), 1)} / {fmt_num(hrv.get("avg_28d"), 1)}</div></div>
                <div class="kpi"><div class="kpi-label">{t["kpi_sleep"]}</div><div class="kpi-val">{fmt_num(slp.get("avg_7d"), 2, " h")}</div><div class="kpi-sub">{t["base_28_365"]}: {fmt_num(slp.get("avg_28d"), 2, " h")} / {fmt_num(slp.get("avg_365d"), 2, " h")}</div></div>
              </div>
              {flag_html}
            </section>
            """
        )

        # Optional narrative fact layering & key limiters from plan JSON
        if plan and (plan.get("assessment_summary") or plan.get("fact_layers") or plan.get("key_limiters")):
            fl = plan.get("fact_layers") or {}
            limiters = plan.get("key_limiters") or []
            fl_html = ""
            if fl:
                fl_html = (
                    f'<div class="table-wrap"><table><thead><tr><th>{t["col_fact_layer"]}</th><th>{t["col_key_obs"]}</th></tr></thead><tbody>'
                    f'<tr><td><strong>{t["layer_measured"]}</strong></td><td>{esc(fl.get("measured"))}</td></tr>'
                    f'<tr><td><strong>{t["layer_self"]}</strong></td><td>{esc(fl.get("self_reported"))}</td></tr>'
                    f'<tr><td><strong>{t["layer_inferred"]}</strong></td><td>{esc(fl.get("inferred"))}</td></tr>'
                    '</tbody></table></div>'
                )
            lim_html = (
                f"<h3>{t['limiters_h3']}</h3><ul>"
                + "".join(f"<li>{esc(x)}</li>" for x in limiters)
                + "</ul>"
                if limiters
                else ""
            )
            sum_html = f'<p>{esc(plan.get("assessment_summary"))}</p>' if plan.get("assessment_summary") else ""
            sections.append(
                f"""
                <section class="card">
                  <h2>{t["diag_h2"]}</h2>
                  {sum_html}
                  {fl_html}
                  {lim_html}
                </section>
                """
            )

        monthly = analysis.get("monthly_breakdown") or []
        monthly_svg = svg_monthly_volume_chart(monthly, t)
        if monthly_svg:
            m_rows = "".join(
                f"<tr><td>{esc(m.get('month'))}</td>"
                f"<td class='num'>{esc(m.get('runs'))}</td>"
                f"<td class='num'>{fmt_num(m.get('distance_km'), 2)}</td>"
                f"<td class='num'>{fmt_num(m.get('duration_hours'), 2)}</td>"
                f"<td class='num'>{fmt_num(m.get('longest_run_km'), 2)}</td>"
                f"<td class='num'>{esc(format_pace(m.get('avg_pace_sec_per_km')))}</td>"
                f"<td class='num'>{fmt_num(m.get('avg_hr'), 0)}</td></tr>"
                for m in monthly
            )
            sections.append(
                f"""
                <section class="card">
                  <h2>{t["monthly_h2"]}</h2>
                  {monthly_svg}
                  <div class="table-wrap" style="margin-top:14px;">
                    <table>
                      <thead><tr><th>{t["col_month"]}</th><th class="num">{t["col_runs"]}</th><th class="num">{t["col_dist_km"]}</th><th class="num">{t["col_dur_h"]}</th><th class="num">{t["col_longest_km"]}</th><th class="num">{t["col_avg_pace"]}</th><th class="num">{t["col_avg_hr"]}</th></tr></thead>
                      <tbody>{m_rows}</tbody>
                    </table>
                  </div>
                </section>
                """
            )

        sections.append(
            f"""
            <section class="card">
              <h2>{t["weekly_chart_h2"]}</h2>
              {svg_weekly_volume_chart(analysis.get("weekly_breakdown") or [], t)}
            </section>

            <section class="card">
              <h2>{t["intensity_h2"]} ({esc((analysis.get("intensity_distribution") or {}).get("source"))})</h2>
              {svg_intensity_bar(analysis.get("intensity_distribution") or {}, t)}
            </section>

            <section class="card">
              <h2>{t["ef_h2"]}</h2>
              {svg_ef_trend_chart(ef, t)}
            </section>
            """
        )

        # Detailed recovery baseline comparison table (7d vs 28d / 90d / 365d)
        rec_labels = (
            ("resting_hr", t["rec_rhr"], 1),
            ("hrv_overnight_ms", t["rec_hrv"], 1),
            ("sleep_hours", t["rec_sleep_h"], 2),
            ("sleep_score", t["rec_sleep_s"], 1),
            ("stress_avg", t["rec_stress"], 1),
            ("body_battery_high", t["rec_bb"], 1),
            ("training_readiness", t["rec_tr"], 1),
        )
        rec_rows = []
        for key, label, dec in rec_labels:
            r = rec.get(key) or {}
            d28 = r.get("delta_7d_vs_28d")
            delta_str = f"{d28:+.{dec}f}" if d28 is not None else "—"
            rec_rows.append(
                f"<tr><td>{esc(label)}</td>"
                f"<td class='num'>{fmt_num(r.get('latest'), dec)}</td>"
                f"<td class='num'>{fmt_num(r.get('avg_7d'), dec)}</td>"
                f"<td class='num'>{fmt_num(r.get('avg_28d'), dec)}</td>"
                f"<td class='num'>{fmt_num(r.get('avg_90d'), dec)}</td>"
                f"<td class='num'>{fmt_num(r.get('avg_365d'), dec)}</td>"
                f"<td class='num'>{esc(delta_str)}</td></tr>"
            )
        sections.append(
            f"""
            <section class="card">
              <h2>{t["rec_table_h2"]}</h2>
              <div class="table-wrap">
                <table>
                  <thead><tr><th>{t["col_metric"]}</th><th class="num">{t["col_latest"]}</th><th class="num">{t["col_7d"]}</th><th class="num">{t["col_28d"]}</th><th class="num">{t["col_90d"]}</th><th class="num">{t["col_365d"]}</th><th class="num">{t["col_7v28"]}</th></tr></thead>
                  <tbody>{''.join(rec_rows)}</tbody>
                </table>
              </div>
            </section>
            """
        )

        # Weekly table
        wk_rows = []
        for w in analysis.get("weekly_breakdown") or []:
            wow = f'{w["wow_distance_delta_pct"]:+.1f}%' if w.get("wow_distance_delta_pct") is not None else "—"
            wk_rows.append(
                f"<tr><td>{esc(w.get('week_label'))}{'*' if w.get('is_partial_week') else ''}</td>"
                f"<td>{esc(w.get('week_start'))}</td>"
                f"<td class='num'>{esc(w.get('runs'))}</td>"
                f"<td class='num'>{fmt_num(w.get('distance_km'), 2)}</td>"
                f"<td class='num'>{fmt_num(w.get('duration_min'), 1)}</td>"
                f"<td class='num'>{fmt_num(w.get('longest_run_km'), 2)}</td>"
                f"<td class='num'>{esc(format_pace(w.get('avg_pace_sec_per_km')))}</td>"
                f"<td class='num'>{fmt_num(w.get('avg_hr'), 0)}</td>"
                f"<td class='num'>{fmt_num(w.get('aerobic_efficiency'), 3)}</td>"
                f"<td class='num'>{esc(wow)}</td></tr>"
            )
        sections.append(
            f"""
            <section class="card">
              <h2>{t["weekly_table_h2"]}</h2>
              <div class="table-wrap">
                <table>
                  <thead><tr><th>{t["col_week"]}</th><th>{t["col_start"]}</th><th class="num">{t["col_runs"]}</th><th class="num">{t["col_dist_km"]}</th><th class="num">{t["col_dur_min"]}</th><th class="num">{t["col_longest_km"]}</th><th class="num">{t["col_avg_pace"]}</th><th class="num">{t["col_avg_hr"]}</th><th class="num">{t["col_ef"]}</th><th class="num">{t["col_wow"]}</th></tr></thead>
                  <tbody>{''.join(wk_rows)}</tbody>
                </table>
              </div>
            </section>
            """
        )

    if plan:
        zones = plan.get("training_zones") or []
        if zones:
            z_rows = "".join(
                f"<tr><td><strong>{esc(z.get('zone'))}</strong></td><td>{esc(z.get('pace'))}</td><td>{esc(z.get('hr'))}</td><td>{esc(z.get('rpe'))}</td><td>{esc(z.get('purpose'))}</td></tr>"
                for z in zones
            )
            sections.append(
                f"""
                <section class="card">
                  <h2>{t["zones_h2"]}</h2>
                  <div class="table-wrap">
                    <table>
                      <thead><tr><th>{t["col_zone"]}</th><th>{t["col_pace_anchor"]}</th><th>{t["col_hr_anchor"]}</th><th>{t["col_rpe"]}</th><th>{t["col_purpose"]}</th></tr></thead>
                      <tbody>{z_rows}</tbody>
                    </table>
                  </div>
                </section>
                """
            )

        wk_sum = plan.get("weekly_summary") or []
        if wk_sum:
            sections.append(
                f"""
                <section class="card">
                  <h2>{t["plan_prog_h2"]}</h2>
                  {svg_plan_progression_chart(wk_sum, t)}
                </section>
                """
            )

        sessions = plan.get("sessions") or []
        if sessions:
            s_rows = "".join(
                f"<tr><td>W{esc(s.get('week'))}</td><td>{esc(s.get('date'))}</td><td>{esc(s.get('day_of_week'))}</td>"
                f"<td><span class='pill'>{esc(s.get('session_type'))}</span></td>"
                f"<td><strong>{esc(s.get('title'))}</strong><div class='muted small'>{esc(s.get('purpose'))}</div></td>"
                f"<td class='num'>{fmt_num(s.get('target_distance_km'), 1, ' km') if s.get('target_distance_km') else '—'}</td>"
                f"<td class='num'>{fmt_num(s.get('target_duration_min'), 0, ' min') if s.get('target_duration_min') else '—'}</td>"
                f"<td>{esc(s.get('pace_target'))}</td><td>{esc(s.get('hr_rpe_target'))}</td><td>{esc(s.get('status'))}</td></tr>"
                for s in sessions
            )
            sections.append(
                f"""
                <section class="card">
                  <h2>{t["schedule_h2"]}</h2>
                  <div class="table-wrap">
                    <table>
                      <thead><tr><th>{t["col_wk"]}</th><th>{t["col_date"]}</th><th>{t["col_day"]}</th><th>{t["col_type"]}</th><th>{t["col_workout"]}</th><th class="num">{t["col_dist"]}</th><th class="num">{t["col_time"]}</th><th>{t["col_pace"]}</th><th>{t["col_hr_rpe"]}</th><th>{t["col_status"]}</th></tr></thead>
                      <tbody>{s_rows}</tbody>
                    </table>
                  </div>
                </section>
                """
            )

    return f"""<!DOCTYPE html>
<html lang="{t["html_lang"]}">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>{esc(title)}</title>
  <style>
    :root {{ --bg: #f8fafc; --card: #ffffff; --ink: #0f172a; --muted: #64748b; --border: #e2e8f0; }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", "Segoe UI", Roboto, sans-serif; background: var(--bg); color: var(--ink); line-height: 1.5; }}
    .container {{ max-width: 1060px; margin: 0 auto; padding: 24px 16px 48px; }}
    header {{ margin-bottom: 20px; }}
    header h1 {{ margin: 0 0 4px; font-size: 1.65rem; }}
    .card {{ background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 20px; margin-bottom: 18px; box-shadow: 0 1px 2px rgba(15,23,42,0.04); }}
    h2 {{ margin: 0 0 14px; font-size: 1.15rem; }}
    .eyebrow {{ display: inline-block; font-size: 0.72rem; font-weight: 700; letter-spacing: 0.06em; color: #2563eb; margin-bottom: 4px; }}
    .muted {{ color: var(--muted); margin: 4px 0; }}
    .small {{ font-size: 0.82rem; }}
    .row-between {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex-wrap: wrap; }}
    .badge {{ padding: 6px 12px; border-radius: 999px; font-size: 0.82rem; font-weight: 700; }}
    .badge-green {{ background: #dcfce7; color: #166534; }}
    .badge-amber {{ background: #fef3c7; color: #92400e; }}
    .badge-red {{ background: #fee2e2; color: #991b1b; }}
    .kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; margin-top: 12px; }}
    .kpi {{ background: #f8fafc; border: 1px solid var(--border); border-radius: 10px; padding: 12px; }}
    .kpi-label {{ font-size: 0.78rem; color: var(--muted); font-weight: 600; }}
    .kpi-val {{ font-size: 1.25rem; font-weight: 700; margin: 4px 0; }}
    .kpi-sub {{ font-size: 0.78rem; color: var(--muted); }}
    .alert {{ background: #fffbeb; border: 1px solid #fcd34d; border-radius: 10px; padding: 12px 16px; margin-top: 14px; }}
    .alert h3 {{ margin: 0 0 6px; font-size: 0.95rem; color: #92400e; }}
    .alert ul {{ margin: 0; padding-left: 18px; }}
    .tag {{ display: inline-block; padding: 2px 7px; border-radius: 4px; font-size: 0.74rem; font-weight: 700; }}
    .tag-high {{ background: #fee2e2; color: #991b1b; }}
    .tag-caution {{ background: #fef3c7; color: #92400e; }}
    .tag-ok {{ background: #dcfce7; color: #166534; }}
    .meta-bar {{ display: flex; flex-wrap: wrap; gap: 10px 18px; align-items: center; background: #f8fafc; border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px; margin-bottom: 12px; font-size: 0.86rem; }}
    @media print {{ body {{ background: #fff; }} .card {{ box-shadow: none; break-inside: avoid; }} }}
    .chart-svg {{ width: 100%; height: auto; display: block; }}
    .table-wrap {{ overflow-x: auto; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.88rem; }}
    th, td {{ padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: left; vertical-align: top; }}
    th {{ background: #f8fafc; font-weight: 600; color: #334155; white-space: nowrap; }}
    .num {{ text-align: right; white-space: nowrap; }}
    .pill {{ display: inline-block; padding: 2px 8px; border-radius: 999px; background: #eff6ff; color: #1d4ed8; font-size: 0.78rem; font-weight: 600; }}
    footer {{ text-align: center; color: var(--muted); font-size: 0.8rem; margin-top: 24px; }}
  </style>
</head>
<body>
  <div class="container">
    <header>
      <h1>{esc(title)}</h1>
      <p class="muted">{t["subtitle"]}</p>
    </header>
    {''.join(sections)}
    <footer>{t["footer_gen"]} {esc(dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))}</footer>
  </div>
</body>
</html>
"""


def _ics_escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace("\r\n", "\\n")
        .replace("\r", "\\n")
        .replace("\n", "\\n")
        .replace(",", "\\,")
        .replace(";", "\\;")
    )


def _ics_fold_line(line: str, limit: int = 75) -> str:
    """Fold an ICS content line to <= 75 UTF-8 octets per RFC 5545 Section 3.1."""
    if len(line.encode("utf-8")) <= limit:
        return line
    out: List[str] = []
    buf: List[str] = []
    cur_bytes = 0
    first = True
    for ch in line:
        ch_bytes = len(ch.encode("utf-8"))
        max_b = limit if first else limit - 1
        if cur_bytes + ch_bytes > max_b and buf:
            out.append(("" if first else " ") + "".join(buf))
            buf = [ch]
            cur_bytes = ch_bytes
            first = False
        else:
            buf.append(ch)
            cur_bytes += ch_bytes
    if buf:
        out.append(("" if first else " ") + "".join(buf))
    return "\r\n".join(out)


def render_ics(plan: Dict[str, Any], include_rest: bool = False) -> str:
    now_stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Garmin Running Coach//Agent Skill//EN",
        "CALSCALE:GREGORIAN",
        f"X-WR-CALNAME:{_ics_escape(str(plan.get('plan_title') or 'Running Plan'))}",
    ]

    for idx, sess in enumerate(plan.get("sessions") or [], start=1):
        stype = str(sess.get("session_type") or "")
        if not include_rest and stype.strip().lower() in ("rest", "休息"):
            continue
        date_str = str(sess.get("date") or "").strip()
        try:
            d = dt.date.fromisoformat(date_str)
        except ValueError:
            continue
        dt_end = d + dt.timedelta(days=1)

        dist = sess.get("target_distance_km")
        dur = sess.get("target_duration_min")
        summary_parts = [str(sess.get("title") or stype or "Run")]
        if dist:
            summary_parts.append(f"({dist} km)")
        summary = " ".join(summary_parts)

        desc_lines = [
            f"Type: {stype}",
            f"Distance: {dist} km" if dist else "Distance: —",
            f"Duration: {dur} min" if dur else "Duration: —",
            f"Pace Target: {sess.get('pace_target') or '—'}",
            f"HR / RPE Target: {sess.get('hr_rpe_target') or '—'}",
            f"Purpose: {sess.get('purpose') or '—'}",
            f"Status: {sess.get('status') or 'Recommended'}",
        ]
        downgrade = (plan.get("safety_status") or {}).get("downgrade_rule")
        if downgrade:
            desc_lines.append(f"Downgrade Rule: {downgrade}")

        uid = f"grc-{d.strftime('%Y%m%d')}-{idx}-{uuid.uuid4().hex[:8]}@garmin-running-coach"
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{uid}",
                f"DTSTAMP:{now_stamp}",
                f"DTSTART;VALUE=DATE:{d.strftime('%Y%m%d')}",
                f"DTEND;VALUE=DATE:{dt_end.strftime('%Y%m%d')}",
                f"SUMMARY:{_ics_escape(summary)}",
                f"DESCRIPTION:{_ics_escape(chr(10).join(desc_lines))}",
                "STATUS:TENTATIVE",
                "END:VEVENT",
            ]
        )

    lines.append("END:VCALENDAR")
    return "\r\n".join(_ics_fold_line(line) for line in lines) + "\r\n"


def write_plan_csv(plan: Dict[str, Any], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "week",
        "date",
        "day_of_week",
        "session_type",
        "title",
        "target_distance_km",
        "target_duration_min",
        "pace_target",
        "hr_rpe_target",
        "purpose",
        "status",
    ]
    with out_path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for sess in plan.get("sessions") or []:
            writer.writerow({k: sess.get(k, "") for k in fieldnames})


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Render self-contained HTML visual report, ICS calendar, and CSV schedule."
    )
    parser.add_argument("--analysis", help="Path to analysis JSON produced by analyze_runner.py")
    parser.add_argument("--plan", help="Path to training plan JSON matching output-templates schema")
    parser.add_argument("--out-html", help="Output path for self-contained HTML report")
    parser.add_argument("--out-ics", help="Output path for ICS calendar (requires --plan)")
    parser.add_argument("--out-csv", help="Output path for CSV schedule (requires --plan)")
    parser.add_argument("--lang", choices=("auto", "zh", "en"), default="auto", help="HTML report language (default: auto-detect from plan/data)")
    parser.add_argument("--include-rest", action="store_true", help="Include Rest days in ICS calendar")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if not args.analysis and not args.plan:
        parser.error("Provide at least one of --analysis or --plan.")

    analysis: Optional[Dict[str, Any]] = None
    plan: Optional[Dict[str, Any]] = None

    if args.analysis:
        p = Path(args.analysis)
        if not p.exists():
            print(f"Error: analysis file not found: {p}", file=sys.stderr)
            return 1
        analysis = json.loads(p.read_text(encoding="utf-8"))

    if args.plan:
        p = Path(args.plan)
        if not p.exists():
            print(f"Error: plan file not found: {p}", file=sys.stderr)
            return 1
        plan = json.loads(p.read_text(encoding="utf-8"))

    if (args.out_ics or args.out_csv) and not plan:
        print("Error: --out-ics and --out-csv require --plan.", file=sys.stderr)
        return 1

    if args.out_html:
        out_html = Path(args.out_html)
        out_html.parent.mkdir(parents=True, exist_ok=True)
        out_html.write_text(render_html_report(analysis, plan, lang=args.lang), encoding="utf-8")

    if args.out_ics and plan is not None:
        out_ics = Path(args.out_ics)
        out_ics.parent.mkdir(parents=True, exist_ok=True)
        out_ics.write_text(render_ics(plan, include_rest=args.include_rest), encoding="utf-8")

    if args.out_csv and plan is not None:
        write_plan_csv(plan, Path(args.out_csv))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
