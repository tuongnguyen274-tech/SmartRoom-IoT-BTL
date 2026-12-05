# Smart Room BTL — N06 Automatic Event Detection and Recording

## Status / grading evidence

N06 requires a **custom-designed dashboard able to detect and record events**. This update adds automatic environment-threshold detection, a persistent SQLite `events` table, an active/resolved event lifecycle, and an event-history table on the existing local dashboard. The implementation is tested in software; lecturer grading and real ESP32 tests are not yet confirmed.

This patch was built against `SmartRoom_BTL_Starter(2).zip` (Light-only T10/T15 version). Back up your existing local project before copying any files.

## Changes (copy only these files)

| Change | Source in this ZIP | Destination in local project |
|---|---|---|
| REPLACE | `gateway/main.py` | `gateway/main.py` |
| REPLACE | `gateway/static/index.html` | `gateway/static/index.html` |
| ADD | `tests/test_n06_events.py` | `tests/test_n06_events.py` |
| ADD | `README_N06_EVENT_DETECTION.md` | Project root |

**Do not overwrite** `.env`, `.venv`, `smartroom.db`, `smartroom_demo_*.db`, `START_SMARTROOM_DEMO.ps1`, `gateway/coreiot_bridge.py`, firmware, or `requirements.txt`. No old database tables/rows are deleted; the new `events` table is created on first start.

## Event rules and recording

| Rule | Open event when | Resolve only when |
|---|---|---|
| high_temperature | Temperature > 30°C | Temperature <= 29°C |
| high_humidity | Humidity > 70% | Humidity <= 67% |
| low_humidity | Humidity < 30% | Humidity >= 33% |

- An incoming `POST /api/telemetry` automatically evaluates all three rules, using **real ESP32 telemetry or a deliberate manual test sample**.
- Events are stored in the SQLite database currently selected by `SMARTROOM_DB`.
- A repeated abnormal sample updates `last_seen_at` on the same active incident; it does **not** create duplicate events.
- Recovery changes the event to `resolved` and saves its resolution timestamp. New violations after recovery create new event records.
- New API: `GET /api/events?limit=30` (optionally `device_id=sensor-01` and `status=active|resolved`).
- The dashboard displays active count, event type, initial trigger value, and timestamps.
- Optional threshold environment variables (set before launching both services): `SMARTROOM_TEMP_HIGH`, `SMARTROOM_HUMIDITY_HIGH`, `SMARTROOM_HUMIDITY_LOW`. The on-page threshold description reflects the **default** values; keep defaults for demonstration.

## First-time installation and launch on Windows

```powershell
cd "D:\classies\IOT\SmartRoom_BTL_Starter\SmartRoom_BTL_Starter"

# Stop existing Uvicorn, simulator and CoreIOT bridge windows with Ctrl+C.
# Check old port owner (only stop if it belongs to this project):
Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue |
  Select-Object LocalPort,OwningProcess

# Check old bridge (stop old bridge windows before launching):
Get-CimInstance Win32_Process |
  Where-Object { $_.Name -match '^python(w)?\.exe$' -and $_.CommandLine -match 'coreiot_bridge\.py' } |
  Select-Object ProcessId,CommandLine

.\.venv\Scripts\python.exe -m pytest -q
Set-ExecutionPolicy -Scope Process Bypass
.\START_SMARTROOM_DEMO.ps1 -Mode RealWiFi
```

Enter your private CoreIOT Gateway token when prompted. The launcher opens Gateway and CoreIOT bridge windows, without the simulator. Flash and run real ESP32 firmware separately. `RealWiFi` binds to the LAN (do not expose port 8000 to the public Internet).

## Demo N06 in two minutes (PowerShell — not raw HTTP lines)

Open the dashboard in your browser: `http://127.0.0.1:8000`.

Use **a separate PowerShell window**. Do not type the words `POST`, `Content-Type:`, and JSON on separate command lines; those are HTTP request components, not PowerShell commands.

```powershell
$headers = @{ 'X-Device-Key' = 'dev-local-key' }

# 1. Normal sensor sample, no event
$body = @{ device_id='sensor-01'; temperature=27; humidity=50 } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/api/telemetry' -Headers $headers -ContentType 'application/json' -Body $body

# 2. Abnormal sample, creates high-temperature and high-humidity events
$body = @{ device_id='sensor-01'; temperature=35; humidity=78 } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/api/telemetry' -Headers $headers -ContentType 'application/json' -Body $body

# 3. Inspect event records
Invoke-RestMethod 'http://127.0.0.1:8000/api/events?limit=30' | ConvertTo-Json -Depth 6

# 4. Return to normal; resolves both events but keeps their history
$body = @{ device_id='sensor-01'; temperature=27; humidity=50 } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/api/telemetry' -Headers $headers -ContentType 'application/json' -Body $body
```

Refresh the dashboard or allow its 2-second refresh interval. Take screenshots when both abnormal events are ACTIVE and then when they are RESOLVED. This manually injected telemetry is **a software test**; when demonstrating real ESP32 integration, show that the events also appear from actual device readings.

## Check persistence and demo sessions

The `events` table is committed in SQLite. However, **your existing `START_SMARTROOM_DEMO.ps1` creates a new timestamped SQLite database every time it runs**. This isolates old pending actuator commands for safety, but means a fresh launch starts with no visible events; old session DB files remain on disk. You can keep the same Gateway running to show event history through active/resolved transitions, or preserve the session DB file for later evidence. Do NOT swap active demo DBs or reuse old command queues with connected actuators without reviewing pending commands.

## Verify tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_gateway.py tests/test_n06_events.py
```

In the build environment, these four tests passed. Two FastAPI startup-event deprecation warnings appeared; they do not indicate failing tests.

## Troubleshooting

- `/api/events` returns 404: the patched `gateway/main.py` is not running; restart Gateway after replacing files.
- HTTP 401 on telemetry POST: the device header value must match `SMARTROOM_DEVICE_KEY`, which defaults to `dev-local-key`.
- Dashboard shows no events: send telemetry outside thresholds or verify the real sensor value; no historical backfill is performed.
- Events disappear after restarting the demo: each launcher run creates a **new** `smartroom_demo_*.db`; see the demo-session note above.
- CoreIOT light RPC and telemetry must still be tested after copying this patch. N06 does not alter `gateway/coreiot_bridge.py` or Light ON/OFF logic.

## Suggested screenshots for N06 submission

1. Custom dashboard with **N06 Events** section showing active high-temperature/humidity incidents.
2. `GET /api/events` JSON (timestamps, trigger_value, status and IDs).
3. Dashboard after normal telemetry: old events still visible as **resolved**.
4. Real sensor serial + gateway log + dashboard screenshot (when hardware tests are successful).

Do not claim hardware verification until the team actually demonstrates it.
