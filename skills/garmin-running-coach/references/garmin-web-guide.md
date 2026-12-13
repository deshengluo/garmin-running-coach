# Garmin Connect Data Collection Guide (Beginner-Friendly)

This guide covers how to safely fetch **up to 1 year (365 days)** of running and recovery telemetry (or a fast **14-day** slice for daily morning check-ins and post-run reviews) from Garmin Connect (`connect.garmin.com` or `connect.garmin.cn`), ordered from **easiest** to **advanced**.

---

## 1. Method 1 (Default & Easiest): Official Garmin Personal API Key

Garmin provides an official, read-only **Personal API Key** directly inside your account settings — no browser DevTools, no passwords, and no third-party OAuth required.

### Step A: Generate Your Read-Only Personal API Key (~30 seconds)
1. Open the direct Personal API Key page and sign in to your own Garmin Connect account:
   - **Global (`garmin.com`)**: `https://connect.garmin.com/app/settings/personalApiToken`
   - **China (`garmin.cn`)**: `https://connect.garmin.cn/app/settings/personalApiToken`
2. Click **Create Key** (创建密钥), accept the terms, and pick an expiration period (e.g., 30 / 90 / 180 / 365 days).
3. **Copy the key immediately** — Garmin only displays the full key once.

> **Security Note**: Treat your Personal API Key like a password. It is **read-only** (it cannot modify your watch or calendar), but it should only be passed via environment variable, a local untracked secret file, or interactive prompt — NEVER committed to git or printed in reports.

### Step B: Fetch & Analyze in One Command
Run `scripts/fetch_garmin.py` (pure Python 3 stdlib, zero pip packages):

```bash
export GARMIN_PERSONAL_API_KEY="paste-your-key-here"

# 1) Initial onboarding: pull 1 year (365 days) of running & recovery history
python3 scripts/fetch_garmin.py \
  --region auto \
  --days 365 \
  --workspace runner-workspace \
  --analyze

# 2) Fast daily morning check-in or post-run re-check: pull last 14 days
python3 scripts/fetch_garmin.py \
  --region auto \
  --days 14 \
  --details-limit 5 \
  --workspace runner-workspace \
  --analyze
```

- Use `--region cn` for Mainland China (`personal.connectapi.garmin.cn`) or `--region global` for Global (`personal.connectapi.garmin.com`). `--region auto` tries Global first, then China.
- Pass `--recovery-days 90` if you want 365 days of running history paired with a faster 90-day recovery window.
- Alternatively pass `--api-key-file /path/to/secret-file` (recommended when an AI agent receives the key via a private secret prompt) or omit both to enter the key interactively with hidden input.
- What `fetch_garmin.py` does automatically:
  1. Exchanges your Personal API Key via `POST /personalapitoken-service/personal-api/personal-api-key/token` for a 24-hour Bearer token (handles Garmin's raw JWT text response as well as JSON fallback).
  2. Fetches running activities over the selected window (default 365 days), deduplicates them, filters out non-running sports, and strips all GPS coordinates / polylines / locations.
  3. Splits daily recovery queries (Daily Summaries / RHR, HRV, Sleep, Stress, Body Battery, VO2 Max) into **28-day chunks** (newest chunks first, gracefully stopping if rate-limited) to respect Personal API date-range caps.
  4. Saves sanitized JSON to `runner-workspace/garmin-export.json` and (with `--analyze`) immediately runs `analyze_runner.py` to output `runner-workspace/analysis.json` and `runner-workspace/analysis.md`.

### Known Personal API Limitations
- **Read-only**: Cannot push workouts back to your Garmin calendar.
- **Metrics not exposed on Personal API**: `Training Status` and `Training Readiness` are typically unavailable (`null` / `—`).
- **China region (`.cn`) stability**: If `personal.connectapi.garmin.cn` occasionally returns server errors for your account, seamlessly switch to **Method 2 (Manual CSV Export)** below.

---

## 2. Method 2 (Zero-Setup Fallback): Manual CSV / TCX Export

If you prefer not to generate an API key (or `.cn` Personal API is temporarily unavailable):

1. Open Garmin Connect Web -> **Activities -> All Activities** (活动 -> 所有活动).
2. Filter to **Running** (跑步) and scroll to load ~90 days.
3. Click **Export CSV** (导出 CSV) in the top-right corner and save as `runner-workspace/Activities.csv`.
4. Optional: For deep lap/cadence/HR-drift review of a specific run, export that single activity as **TCX** (`Export to TCX`).
5. Analyze directly:
   ```bash
   python3 scripts/analyze_runner.py \
     --input runner-workspace/Activities.csv \
     --out-json runner-workspace/analysis.json \
     --out-md runner-workspace/analysis.md
   ```
   *(For UTC TCX files, pass `--tz-offset +08:00` or your local offset so late-night/early-morning runs land on the right calendar date.)*

> Note: Garmin CSV exports contain activity summaries only (no daily RHR, HRV, or sleep). Ask the user for their recent 7-day vs. baseline RHR, HRV, and sleep averages if needed, and keep unmeasured fields as `null` / `—`.

---

## 3. Method 3 (Advanced / Browser Automation Only): `collect_garmin.js`

**Do NOT paste `scripts/collect_garmin.js` into chat for ordinary users.**

Only use `scripts/collect_garmin.js` when:
- Your AI agent has built-in browser automation and can silently execute the script inside a tab where the user has already logged in manually, **or**
- An advanced user explicitly requests web-session collection to pull extra web-only metrics (`Training Status`, `Training Readiness`, `Lactate Threshold`).

Strict boundaries when browser automation is used:
1. Never ask for Garmin passwords, SMS/email 2FA codes, or raw cookies.
2. Never attempt to bypass CAPTCHAs or login walls — pause and ask the user to complete login in their visible browser window.
3. Read-only `GET` requests only, with GPS coordinates and location names stripped before saving.
