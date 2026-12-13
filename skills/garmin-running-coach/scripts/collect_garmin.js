/**
 * Garmin Connect Read-Only 1-Year (365-Day) Running & Recovery Collector
 *
 * Runs inside an already-authenticated browser session on:
 *   - https://connect.garmin.com (Global)
 *   - https://connect.garmin.cn  (China)
 *
 * Privacy & Safety Guarantees:
 *   - Read-only same-origin GET requests (credentials: "include").
 *   - Never reads or exports passwords, tokens, or raw cookies.
 *   - Recursively strips GPS coordinates, polylines, and location names.
 *   - Gracefully handles partial endpoint failures (records in warnings[]).
 *
 * Optional config before pasting in DevTools Console:
 *   window.__GARMIN_COACH_CONFIG__ = { days: 365, download: true, fetchDetailsLimit: 25 };
 */
(async function collectGarminRunningCoach() {
  "use strict";

  if (typeof window === "undefined" || typeof fetch !== "function") {
    throw new Error("collect_garmin.js must run in a browser environment.");
  }

  const userConfig = window.__GARMIN_COACH_CONFIG__ || {};
  const WINDOW_DAYS = Number.isFinite(Number(userConfig.days)) ? Math.max(7, Math.min(730, Number(userConfig.days))) : 365;
  const SHOULD_DOWNLOAD = userConfig.download !== false;
  const SHOULD_COPY = userConfig.copy !== false;
  const FETCH_DETAILS_LIMIT = Number.isFinite(Number(userConfig.fetchDetailsLimit))
    ? Math.max(0, Math.min(100, Number(userConfig.fetchDetailsLimit)))
    : 30;

  const origin = window.location.origin;
  const host = window.location.hostname || "";
  if (!/connect\.garmin\.(com|cn)$/i.test(host)) {
    throw new Error(`Unsupported host "${host}". Please run inside connect.garmin.com or connect.garmin.cn.`);
  }

  const region = host.toLowerCase().endsWith(".cn") ? "cn" : "global";
  const warnings = [];

  // Format YYYY-MM-DD in local browser timezone
  function toLocalDateStr(dateObj) {
    const y = dateObj.getFullYear();
    const m = String(dateObj.getMonth() + 1).padStart(2, "0");
    const d = String(dateObj.getDate()).padStart(2, "0");
    return `${y}-${m}-${d}`;
  }

  const endDateObj = new Date();
  const startDateObj = new Date(endDateObj.getTime() - (WINDOW_DAYS - 1) * 86400 * 1000);
  const startDateStr = toLocalDateStr(startDateObj);
  const endDateStr = toLocalDateStr(endDateObj);

  // Sensitive keys to strip recursively from any payload before processing/storing
  const SENSITIVE_KEY_PATTERN = /^(lat|lon|lng|latitude|longitude|startlatitude|startlongitude|endlatitude|endlongitude|locationname|geopoint|geopolylinedto|polyline|encodedpolyline|address|street|city|state|country|postalcode|zipcode|email|phonenumber|userprofilename|fullname|username|password|token|cookie|sessionid)$/i;

  function stripSensitiveFields(value) {
    if (Array.isArray(value)) {
      return value.map(stripSensitiveFields);
    }
    if (value && typeof value === "object") {
      const cleaned = {};
      for (const [k, v] of Object.entries(value)) {
        if (SENSITIVE_KEY_PATTERN.test(k)) {
          continue;
        }
        cleaned[k] = stripSensitiveFields(v);
      }
      return cleaned;
    }
    return value;
  }

  function buildHeaders() {
    const headers = {
      Accept: "application/json, text/plain, */*",
      NK: "NT",
      "DI-Backend": region === "cn" ? "connectapi.garmin.cn" : "connectapi.garmin.com",
      "X-Requested-With": "XMLHttpRequest",
    };
    const csrfMeta = typeof document !== "undefined" ? document.querySelector('meta[name="csrf-token"]') : null;
    if (csrfMeta && csrfMeta.content) {
      headers["connect-csrf-token"] = csrfMeta.content;
    }
    return headers;
  }

  const PROXY_PREFIXES = ["/gc-api", "/proxy", "/modern/proxy"];
  let detectedPrefix = null;

  async function sleep(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }

  async function fetchJsonRaw(path) {
    const url = `${origin}${path}`;
    const resp = await fetch(url, {
      method: "GET",
      credentials: "include",
      headers: buildHeaders(),
    });
    if (resp.status === 401 || resp.status === 403) {
      throw new Error(`AUTH_REQUIRED:${resp.status}`);
    }
    if (resp.status === 429) {
      throw new Error("RATE_LIMITED:429");
    }
    if (!resp.ok) {
      throw new Error(`HTTP_${resp.status}`);
    }
    const text = await resp.text();
    if (!text || !text.trim()) {
      return null;
    }
    const parsed = JSON.parse(text);
    return stripSensitiveFields(parsed);
  }

  async function detectProxyPrefix() {
    const probePath = "/activitylist-service/activities/search/activities?start=0&limit=1";
    for (const prefix of PROXY_PREFIXES) {
      try {
        await fetchJsonRaw(`${prefix}${probePath}`);
        detectedPrefix = prefix;
        return prefix;
      } catch (err) {
        if (String(err.message || "").startsWith("AUTH_REQUIRED")) {
          throw new Error("Garmin session is not authenticated. Please log in manually and re-run.");
        }
      }
    }
    throw new Error("Could not detect an active Garmin Connect API proxy prefix. Ensure you are logged in.");
  }

  async function apiGet(relativePath, label) {
    const prefix = detectedPrefix || (await detectProxyPrefix());
    try {
      return await fetchJsonRaw(`${prefix}${relativePath}`);
    } catch (err) {
      warnings.push(`${label}: ${err.message}`);
      return null;
    }
  }

  async function apiGetFirstOk(candidatePaths, label) {
    const prefix = detectedPrefix || (await detectProxyPrefix());
    let lastErr = "unavailable";
    for (const p of candidatePaths) {
      try {
        const data = await fetchJsonRaw(`${prefix}${p}`);
        if (data !== null) {
          return data;
        }
      } catch (err) {
        lastErr = err.message;
      }
    }
    warnings.push(`${label}: ${lastErr}`);
    return null;
  }

  const NON_RUNNING_PATTERNS = /(cycling|biking|walking|walk|hiking|hike|swimming|swim|rowing|elliptical|stair|skiing|skating|strength|yoga)/;
  const RUNNING_EXACT_OR_SUB = /(running|ultra_run|virtual_run|obstacle_run|trail_run|treadmill_run|track_run|indoor_run|street_run)/;

  function isRunningActivity(act) {
    const typeKey = String(
      (act && act.activityType && act.activityType.typeKey) || (act && act.activityTypeKey) || ""
    ).toLowerCase();
    if (!typeKey) return false;
    if (NON_RUNNING_PATTERNS.test(typeKey)) return false;
    return typeKey === "run" || RUNNING_EXACT_OR_SUB.test(typeKey);
  }

  function safeNum(val, decimals = null) {
    if (val === null || val === undefined || val === "") return null;
    const n = Number(val);
    if (!Number.isFinite(n)) return null;
    if (decimals === null) return n;
    const factor = Math.pow(10, decimals);
    return Math.round(n * factor) / factor;
  }

  function parseDateFromTimestamp(ts) {
    if (!ts || typeof ts !== "string") return null;
    const m = ts.match(/^(\d{4}-\d{2}-\d{2})/);
    return m ? m[1] : null;
  }

  // 1. Detect working proxy prefix & fetch displayName (non-sensitive identifier for wellness routes)
  await detectProxyPrefix();
  let displayName = null;
  const profileResp = await apiGetFirstOk(
    ["/userprofile-service/socialProfile", "/userprofile-service/userprofile/personal-information"],
    "social_profile"
  );
  if (profileResp && typeof profileResp === "object") {
    displayName = profileResp.displayName || profileResp.userProfileId || null;
  }

  // 2. Fetch running activities over window (with client-side date enforcement & early stop)
  const rawActivities = [];
  const PAGE_SIZE = 50;
  for (let start = 0; start < 1000; start += PAGE_SIZE) {
    const page = await apiGet(
      `/activitylist-service/activities/search/activities?start=${start}&limit=${PAGE_SIZE}&startDate=${startDateStr}&endDate=${endDateStr}`,
      `activities_page_${start}`
    );
    if (!Array.isArray(page) || page.length === 0) {
      break;
    }
    let oldestInPage = null;
    for (const item of page) {
      const d = parseDateFromTimestamp(item.startTimeLocal) || parseDateFromTimestamp(item.startTimeGMT);
      if (d && (oldestInPage === null || d < oldestInPage)) {
        oldestInPage = d;
      }
      if (!d || (d >= startDateStr && d <= endDateStr)) {
        rawActivities.push(item);
      }
    }
    if (page.length < PAGE_SIZE || (oldestInPage !== null && oldestInPage < startDateStr)) {
      break;
    }
    await sleep(120);
  }

  // Deduplicate by activityId (fallback to startTimeLocal + distance)
  const activityMap = new Map();
  for (const act of rawActivities) {
    if (!isRunningActivity(act)) continue;
    const id = act.activityId ? String(act.activityId) : null;
    const distanceM = safeNum(act.distance, 1);
    const durationSec = safeNum(act.duration, 1);
    const startLocal = act.startTimeLocal || null;
    const dedupKey = id || `${startLocal || "unknown"}_${distanceM || 0}`;
    if (activityMap.has(dedupKey)) continue;

    const avgPaceSecPerKm =
      distanceM && distanceM > 0 && durationSec && durationSec > 0
        ? safeNum(durationSec / (distanceM / 1000), 1)
        : null;

    activityMap.set(dedupKey, {
      activity_id: id,
      activity_name: act.activityName || "Running",
      activity_type: (act.activityType && act.activityType.typeKey) || "running",
      start_time_local: startLocal,
      start_time_gmt: act.startTimeGMT || null,
      date: parseDateFromTimestamp(startLocal) || parseDateFromTimestamp(act.startTimeGMT),
      duration_sec: durationSec,
      moving_duration_sec: safeNum(act.movingDuration, 1),
      distance_m: distanceM,
      distance_km: distanceM !== null ? safeNum(distanceM / 1000, 3) : null,
      avg_pace_sec_per_km: avgPaceSecPerKm,
      avg_hr: safeNum(act.averageHR, 0),
      max_hr: safeNum(act.maxHR, 0),
      avg_cadence_spm: safeNum(act.averageRunningCadenceInStepsPerMinute, 0),
      elevation_gain_m: safeNum(act.elevationGain, 1),
      calories: safeNum(act.calories, 0),
      aerobic_te: safeNum(act.aerobicTrainingEffect, 2),
      anaerobic_te: safeNum(act.anaerobicTrainingEffect, 2),
      hr_zones_sec: null,
      laps: [],
    });
  }

  const activities = Array.from(activityMap.values()).sort((a, b) =>
    String(a.start_time_local || a.date || "").localeCompare(String(b.start_time_local || b.date || ""))
  );

  // 3. Optionally fetch HR zones & laps for recent runs (newest first, capped by FETCH_DETAILS_LIMIT)
  const recentIndices = [];
  for (let i = activities.length - 1; i >= 0 && recentIndices.length < FETCH_DETAILS_LIMIT; i--) {
    if (activities[i].activity_id) recentIndices.push(i);
  }

  for (const idx of recentIndices) {
    const act = activities[idx];
    const zonesRaw = await apiGet(
      `/activity-service/activity/${act.activity_id}/hrTimeInZones`,
      `hr_zones_${act.activity_id}`
    );
    if (Array.isArray(zonesRaw)) {
      const zMap = { z1: 0, z2: 0, z3: 0, z4: 0, z5: 0 };
      for (const z of zonesRaw) {
        const zn = Number(z.zoneNumber);
        const secs = safeNum(z.secsInZone, 1) || 0;
        if (zn >= 1 && zn <= 5) {
          zMap[`z${zn}`] = secs;
        }
      }
      act.hr_zones_sec = zMap;
    }

    const splitsRaw = await apiGet(
      `/activity-service/activity/${act.activity_id}/splits`,
      `splits_${act.activity_id}`
    );
    if (splitsRaw && Array.isArray(splitsRaw.lapDTOs)) {
      act.laps = splitsRaw.lapDTOs.map((lap, lapIdx) => ({
        lap_index: lapIdx + 1,
        distance_m: safeNum(lap.distance, 1),
        duration_sec: safeNum(lap.duration, 1),
        avg_hr: safeNum(lap.averageHR, 0),
        avg_cadence_spm: safeNum(lap.averageRunCadence, 0),
      }));
    }
    await sleep(80);
  }

  // 4. Athlete profile metrics (VO2 Max, Training Status / Load, Lactate Threshold, Height & Weight)
  const athleteProfile = {
    vo2max_running: null,
    lactate_threshold_hr: null,
    lactate_threshold_pace_sec_per_km: null,
    training_status: null,
    acute_load: null,
    chronic_load: null,
    load_ratio: null,
    height_cm: null,
    weight_kg: null,
    weight_date: null,
    weight_source: null,
  };

  const settingsResp = await apiGetFirstOk(
    ["/userprofile-service/userprofile/settings"],
    "user_profile_settings"
  );
  if (settingsResp && typeof settingsResp === "object") {
    const ud = (settingsResp.userData && typeof settingsResp.userData === "object") ? settingsResp.userData : settingsResp;
    const hRaw = safeNum(ud.height ?? ud.heightInCm, 1);
    if (hRaw !== null) {
      if (hRaw >= 0.8 && hRaw <= 2.5) athleteProfile.height_cm = safeNum(hRaw * 100, 1);
      else if (hRaw >= 80 && hRaw <= 250) athleteProfile.height_cm = safeNum(hRaw, 1);
    }
    const wRaw = safeNum(ud.weight ?? ud.weightInGrams, 1);
    if (wRaw !== null && wRaw > 0) {
      const wKg = wRaw > 500 ? safeNum(wRaw / 1000, 2) : safeNum(wRaw, 2);
      if (wKg !== null && wKg >= 20 && wKg <= 300) {
        athleteProfile.weight_kg = wKg;
        athleteProfile.weight_source = "profile_static_undated";
      }
    }
  }

  const weightResp = await apiGetFirstOk(
    [
      `/weight-service/weight/range/${startDateStr}/${endDateStr}`,
      `/weight-service/weight/all/${startDateStr}/${endDateStr}`,
    ],
    "weight_history"
  );
  const weightEntries = [];
  if (weightResp && typeof weightResp === "object") {
    const candidates = [
      ...(Array.isArray(weightResp.dailyWeightSummaries) ? weightResp.dailyWeightSummaries : []),
      ...(Array.isArray(weightResp.dateWeightList) ? weightResp.dateWeightList : []),
      ...(Array.isArray(weightResp.allWeightMetrics) ? weightResp.allWeightMetrics : []),
      ...(Array.isArray(weightResp) ? weightResp : []),
    ];
    for (const item of candidates) {
      if (!item || typeof item !== "object") continue;
      const latestM = (item.latestWeight && typeof item.latestWeight === "object") ? item.latestWeight : item;
      let dVal =
        parseDateFromTimestamp(latestM.calendarDate) ||
        parseDateFromTimestamp(item.summaryDate) ||
        parseDateFromTimestamp(item.calendarDate);
      if (!dVal) {
        const tsMs = safeNum(latestM.date ?? latestM.timestampGMT);
        if (tsMs && tsMs > 1000000000000) {
          dVal = toLocalDateStr(new Date(tsMs));
        }
      }
      const wVal = safeNum(latestM.weight ?? item.minWeight ?? item.maxWeight, 1);
      if (dVal && wVal !== null && wVal > 0) {
        const wKg = wVal > 500 ? safeNum(wVal / 1000, 2) : safeNum(wVal, 2);
        if (wKg !== null && wKg >= 20 && wKg <= 300) {
          weightEntries.push({ date: dVal, kg: wKg });
        }
      }
    }
  }
  if (weightEntries.length > 0) {
    weightEntries.sort((a, b) => a.date.localeCompare(b.date));
    const latestW = weightEntries[weightEntries.length - 1];
    athleteProfile.weight_kg = latestW.kg;
    athleteProfile.weight_date = latestW.date;
    athleteProfile.weight_source = "garmin_weigh_in";
  }

  const maxMetResp = await apiGetFirstOk(
    [`/metrics-service/metrics/maxmet/daily/${startDateStr}/${endDateStr}`],
    "vo2max"
  );
  if (Array.isArray(maxMetResp) && maxMetResp.length > 0) {
    for (let i = maxMetResp.length - 1; i >= 0; i--) {
      const g = maxMetResp[i] && maxMetResp[i].generic;
      if (g && Number.isFinite(Number(g.vo2MaxPreciseValue || g.vo2MaxValue))) {
        athleteProfile.vo2max_running = safeNum(g.vo2MaxPreciseValue || g.vo2MaxValue, 1);
        break;
      }
    }
  }

  const tsResp = await apiGetFirstOk(
    [`/metrics-service/metrics/trainingstatus/aggregated/${endDateStr}`],
    "training_status"
  );
  if (tsResp && typeof tsResp === "object") {
    const latestMap = tsResp.mostRecentTrainingStatus && tsResp.mostRecentTrainingStatus.latestTrainingStatusData;
    const firstDeviceKey = latestMap ? Object.keys(latestMap)[0] : null;
    const statusObj = firstDeviceKey ? latestMap[firstDeviceKey] : null;
    if (statusObj) {
      athleteProfile.training_status = statusObj.trainingStatusFeedbackPhrase || statusObj.trainingStatus || null;
      const acuteDto = statusObj.acuteTrainingLoadDTO || {};
      athleteProfile.acute_load = safeNum(acuteDto.dailyTrainingLoadAcute, 0);
      athleteProfile.chronic_load = safeNum(acuteDto.dailyTrainingLoadChronic, 0);
      athleteProfile.load_ratio = safeNum(acuteDto.dailyAcuteChronicWorkloadRatio, 2);
    }
  }

  const ltResp = await apiGetFirstOk(
    ["/biometric-service/biometric/latestLactateThreshold"],
    "lactate_threshold"
  );
  if (Array.isArray(ltResp)) {
    for (const item of ltResp) {
      if (item && item.heartRate) athleteProfile.lactate_threshold_hr = safeNum(item.heartRate, 0);
      if (item && item.speed && Number(item.speed) > 0) {
        // Garmin biometric speed is often m/s or dm/s; handle m/s (> 1.5 and < 10) safely
        const spd = Number(item.speed);
        if (spd > 1.5 && spd < 10) {
          athleteProfile.lactate_threshold_pace_sec_per_km = safeNum(1000 / spd, 1);
        }
      }
    }
  } else if (ltResp && typeof ltResp === "object") {
    athleteProfile.lactate_threshold_hr = safeNum(ltResp.heartRate || ltResp.lactateThresholdHeartRate, 0);
  }

  // 5. Daily Recovery Telemetry (deduped by YYYY-MM-DD)
  const recoveryByDate = new Map();
  function ensureDateRow(dateStr) {
    if (!dateStr) return null;
    if (!recoveryByDate.has(dateStr)) {
      recoveryByDate.set(dateStr, {
        date: dateStr,
        resting_hr: null,
        hrv_overnight_ms: null,
        hrv_7d_avg_ms: null,
        hrv_status: null,
        sleep_hours: null,
        sleep_score: null,
        body_battery_high: null,
        body_battery_low: null,
        stress_avg: null,
        training_readiness: null,
      });
    }
    return recoveryByDate.get(dateStr);
  }

  // HRV daily range
  const hrvResp = await apiGetFirstOk(
    [`/hrv-service/hrv/daily/${startDateStr}/${endDateStr}`],
    "hrv_daily"
  );
  if (hrvResp && Array.isArray(hrvResp.hrvSummaries)) {
    for (const item of hrvResp.hrvSummaries) {
      const row = ensureDateRow(item.calendarDate);
      if (!row) continue;
      row.hrv_overnight_ms = safeNum(item.lastNightAvg, 1);
      row.hrv_7d_avg_ms = safeNum(item.weeklyAvg, 1);
      row.hrv_status = item.status || null;
    }
  }

  // Stress daily range
  const stressResp = await apiGetFirstOk(
    [
      `/usersummary-service/stats/stress/daily/${startDateStr}/${endDateStr}`,
      `/wellness-service/wellness/dailyStress/${startDateStr}/${endDateStr}`,
    ],
    "stress_daily"
  );
  if (Array.isArray(stressResp)) {
    for (const item of stressResp) {
      const row = ensureDateRow(item.calendarDate);
      if (!row) continue;
      const val = safeNum(item.overallStressLevel ?? item.values?.overallStressLevel, 0);
      row.stress_avg = val !== null && val >= 0 ? val : null;
    }
  }

  // Body Battery daily range (do NOT confuse charged/drained deltas with peak/trough levels)
  const bbResp = await apiGetFirstOk(
    [`/wellness-service/wellness/bodyBattery/reports/daily?startDate=${startDateStr}&endDate=${endDateStr}`],
    "body_battery"
  );
  if (Array.isArray(bbResp)) {
    for (const item of bbResp) {
      const row = ensureDateRow(item.date || item.calendarDate);
      if (!row) continue;
      let high = safeNum(item.highestValue ?? item.bodyBatteryHighestValue, 0);
      let low = safeNum(item.lowestValue ?? item.bodyBatteryLowestValue, 0);
      if ((high === null || low === null) && Array.isArray(item.bodyBatteryValuesArray)) {
        const levels = item.bodyBatteryValuesArray
          .map((pair) => (Array.isArray(pair) ? safeNum(pair[1], 0) : null))
          .filter((v) => v !== null && v >= 0 && v <= 100);
        if (levels.length > 0) {
          if (high === null) high = Math.max(...levels);
          if (low === null) low = Math.min(...levels);
        }
      }
      row.body_battery_high = high;
      row.body_battery_low = low;
    }
  }

  // Training readiness daily range
  const trResp = await apiGetFirstOk(
    [`/metrics-service/metrics/trainingreadiness/${startDateStr}/${endDateStr}`],
    "training_readiness"
  );
  if (Array.isArray(trResp)) {
    for (const item of trResp) {
      const row = ensureDateRow(item.calendarDate);
      if (!row) continue;
      if (row.training_readiness === null) {
        row.training_readiness = safeNum(item.score, 0);
      }
    }
  }

  // Sleep bulk range (does NOT require displayName)
  const sleepResp = await apiGetFirstOk(
    [
      `/sleep-service/sleep/dailySleep/range/${startDateStr}/${endDateStr}`,
      `/wellness-service/wellness/dailySleep/range/${startDateStr}/${endDateStr}`,
    ],
    "sleep_daily"
  );
  const sleepList = Array.isArray(sleepResp)
    ? sleepResp
    : (sleepResp && Array.isArray(sleepResp.dailySleepDTOs) && sleepResp.dailySleepDTOs) || [];
  for (const item of sleepList) {
    const d = item.calendarDate;
    const row = ensureDateRow(d);
    if (!row) continue;
    const sleepSec = safeNum(item.sleepTimeSeconds, 0);
    if (sleepSec !== null && sleepSec > 0) {
      row.sleep_hours = safeNum(sleepSec / 3600, 2);
    }
    const score = safeNum(
      item.sleepScores?.overall?.value ?? item.sleepScore,
      0
    );
    if (score !== null && score > 0) {
      row.sleep_score = score;
    }
  }

  // RHR bulk (requires displayName when available)
  if (displayName) {
    const rhrResp = await apiGetFirstOk(
      [
        `/userstats-service/wellness/daily/${encodeURIComponent(displayName)}?fromDate=${startDateStr}&untilDate=${endDateStr}`,
      ],
      "rhr_daily"
    );
    const statsList =
      (rhrResp && Array.isArray(rhrResp.allMetrics?.metricsMap?.WELLNESS_RESTING_HEART_RATE) &&
        rhrResp.allMetrics.metricsMap.WELLNESS_RESTING_HEART_RATE) ||
      (rhrResp && Array.isArray(rhrResp.dailyList) && rhrResp.dailyList) ||
      [];
    for (const item of statsList) {
      const d = item.calendarDate || item.date;
      const row = ensureDateRow(d);
      if (!row) continue;
      const rhr = safeNum(item.value ?? item.restingHeartRate, 0);
      if (rhr !== null && rhr > 25 && rhr < 120) {
        row.resting_hr = rhr;
      }
    }
  } else {
    warnings.push("display_name_unavailable: skipped bulk RHR userstats lookup");
  }

  const recoveryDaily = Array.from(recoveryByDate.values()).sort((a, b) => a.date.localeCompare(b.date));

  const payload = stripSensitiveFields({
    schema_version: "1.0",
    exported_at: new Date().toISOString(),
    source: "garmin_connect_web",
    region,
    window_days: WINDOW_DAYS,
    date_range: { start: startDateStr, end: endDateStr },
    warnings,
    athlete_profile: athleteProfile,
    activities,
    recovery_daily: recoveryDaily,
  });

  window.__GARMIN_COACH_EXPORT__ = payload;
  const jsonText = JSON.stringify(payload, null, 2);

  if (SHOULD_COPY && navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
    try {
      await navigator.clipboard.writeText(jsonText);
    } catch (_) {
      // Clipboard requires document focus in some browsers; ignore quietly
    }
  }

  if (SHOULD_DOWNLOAD && typeof document !== "undefined" && typeof Blob !== "undefined") {
    try {
      const blob = new Blob([jsonText], { type: "application/json;charset=utf-8" });
      const blobUrl = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = blobUrl;
      a.download = `garmin-running-${WINDOW_DAYS}d-${endDateStr}.json`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(blobUrl), 5000);
    } catch (_) {
      // Ignore if download blocked
    }
  }

  console.log(
    `[garmin-running-coach] Exported ${activities.length} running activities and ${recoveryDaily.length} recovery days (${warnings.length} warnings).`
  );
  return payload;
})();
