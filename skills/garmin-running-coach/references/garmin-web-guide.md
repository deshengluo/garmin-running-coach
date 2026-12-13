# Garmin Connect Web Data Collection Guide

This guide describes how to safely collect ~90 days of running and recovery metrics from Garmin Connect (`connect.garmin.com` or `connect.garmin.cn`) with strict privacy and human-in-the-loop boundaries.

---

## 1. Strict Privacy & Anti-Bot Rules

1. **Human-in-the-loop login only**: Ask the user to open `https://connect.garmin.com` (Global) or `https://connect.garmin.cn` (Mainland China) and sign in manually.
2. **Zero credential handling**: Never ask for, read, log, or transmit usernames, passwords, SMS/email 2FA codes, OAuth tokens, or raw `Cookie` headers.
3. **Zero CAPTCHA / anti-bot bypass**: If Garmin shows a CAPTCHA, Cloudflare challenge, MFA prompt, or login wall, pause and ask the user to complete it in their visible browser window.
4. **Same-origin read-only `fetch`**: `scripts/collect_garmin.js` executes inside the authenticated Garmin Connect tab using `window.location.origin` and `credentials: 'include'`. It performs **GET requests only**.
5. **GPS & location stripping**: The collector recursively strips `latitude`, `longitude`, `startLatitude`, `startLongitude`, `endLatitude`, `endLongitude`, `locationName`, `geoPolylineDTO`, `polyline`, and related fields before returning or saving JSON.

---

## 2. Browser Collection Workflow

### Option A: Agent Browser Automation (When Browser Tool Is Available)

1. Confirm whether the user uses **Global** (`connect.garmin.com`) or **China** (`connect.garmin.cn`).
2. Check if an authenticated Garmin Connect tab is already open. If not, open the login page and ask the user to sign in.
3. Once logged in (verify URL is inside `/modern/` or `/app/` rather than `/signin`), execute `scripts/collect_garmin.js` in the page context, or ask the user to paste it into DevTools Console.
4. Save the returned JSON into the user's local workspace (e.g., `runner-workspace/garmin-export.json`).

### Option B: User DevTools Console (No Browser Automation Tool)

Provide these steps to the user:
1. Log in to `connect.garmin.com` or `connect.garmin.cn` in Chrome/Edge/Firefox.
2. Open DevTools Console (`Cmd+Option+J` on macOS, `Ctrl+Shift+J` on Windows/Linux).
3. Paste the contents of `scripts/collect_garmin.js` and press Enter.
4. The script prints a summary and attempts to copy the sanitized JSON to clipboard (or triggers a file download `garmin-running-90d.json`).
5. Save the JSON file to `runner-workspace/garmin-export.json` and pass it to `scripts/analyze_runner.py`.

---

## 3. Manual CSV / TCX Export Fallback

If the user cannot or prefers not to run JavaScript in the browser:

1. In Garmin Connect Web, open **Activities -> All Activities** (活动 -> 所有活动).
2. Filter to **Running** (跑步) and scroll to load ~90 days (or the desired range).
3. Click **Export CSV** (导出 CSV) at the top-right.
4. Optionally, for deep single-run analysis (e.g., interval splits or cadence/HR drift), export a specific run as **TCX** (`Export to TCX`).
5. Pass the CSV or TCX directly to `scripts/analyze_runner.py`:
   ```bash
   python3 scripts/analyze_runner.py --input runner-workspace/Activities.csv --out-json runner-workspace/analysis.json --out-md runner-workspace/analysis.md
   ```

> Note: Garmin CSV exports contain activity summaries only (no daily RHR, HRV, or sleep). Ask the user to share recent 7-day / baseline RHR, HRV, and sleep averages from their watch/app if needed, and mark unmeasured fields as `null` / `—`.

---

## 4. Troubleshooting Partial Failures

- **Different Garmin watches record different metrics**: Older or entry-level watches may omit HRV status, Training Readiness, or Lactate Threshold. `collect_garmin.js` wraps each secondary endpoint in `try/catch`, keeps unavailable values as `null`, and records endpoint notes in `warnings[]`.
- **Region endpoint differences**: `.cn` and `.com` occasionally expose slightly different proxy prefixes (`/gc-api`, `/proxy`, `/modern/proxy`). `collect_garmin.js` tries candidate base paths automatically and never mutates data.
- **Rate limits**: Keep requests sequential or lightly batched with small delays; if HTTP 429 occurs, record a warning and return already-collected activities rather than retrying aggressively.
