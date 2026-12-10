# Smart Room BTL — ONE README (Setup → Demo → Hardware → Tests → GitHub)

**Project:** YoloUNO/ESP32 sensor monitoring, ESP-NOW integration, FastAPI PC Gateway (T10), CoreIOT Gateway sync (T15), event history (N06), **Light-only** actuator control. This README reflects the inspected `SmartRoom_BTL_Starter(4).zip` Python source, not an unverified ESP32 firmware build.

> **Do not delete or overwrite your existing** `.env`, `.venv`, `smartroom.db`, or `smartroom_before_hardware.db`. The published clean source ZIP does not include your local databases, Git history or virtual environment. The cleanup script previews its changes before deletion.

## 0 — Files, prerequisites and demo modes

Windows 11, PowerShell, Python (the project previously ran with Python 3.13), Git optional, internet access for CoreIOT, and a CoreIOT **Gateway** access token. For hardware demo, ESP32/YOLOUNO boards with compatible firmware, a 2.4 GHz private Wi-Fi LAN, and data USB cables. The Wi-Fi IP last reported was **`10.95.146.42`**; it can change. Always recheck `ipconfig`.

```text
SmartRoom_BTL_Starter/
  README.md                        <-- single authoritative guide
  START_SMARTROOM_DEMO.ps1          <-- launches Gateway, bridge, optional simulator
  CLEANUP_SMARTROOM.ps1            <-- preview/apply old doc and demo DB cleanup
  requirements.txt
  gateway/main.py                  <-- FastAPI, SQLite, command queue, events
  gateway/coreiot_bridge.py        <-- MQTT Gateway sync and RPC
  gateway/static/index.html       <-- T10 dashboard
  simulator/simulate_devices.py    <-- software-only fake sensor/light
  tests/                            <-- automated tests
  smartroom.db                      <-- OPTIONAL existing local data; keep it
  smartroom_before_hardware.db      <-- OPTIONAL personal backup; keep it
```

- `-Mode Simulator`: Gateway + simulator + CoreIOT MQTT bridge; API bound to `127.0.0.1:8000`. **Three service windows**.
- `-Mode RealWiFi`: Gateway + CoreIOT bridge, no simulator; API bound to `0.0.0.0:8000`. **Two service windows**. ESP32 firmware must connect separately.
- `-Mode RealUSB`: Gateway + bridge, no simulator; currently **does not launch a USB serial adapter**. Use only if a separate functioning adapter is provided; its Gateway binding is localhost.

**Important:** Each launcher run creates a new timestamped `smartroom_demo_<mode>_*.db` to isolate old pending commands. The old demo files are not needed for a fresh demo, but may contain logs/evidence. `CLEANUP_SMARTROOM.ps1` removes them only when you explicitly run `-Apply` and no project services are running. N06 history is stored per demo DB and will not appear in a *new* session.

## 1 — First-time installation (once, or after clean download)

```powershell
cd 'D:\classies\IOT\SmartRoom_BTL_Starter\SmartRoom_BTL_Starter'
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q
```

If `.venv` already exists and runs, **skip creating it**. A working user run previously showed **10 tests passed**; recheck after any changes. Some dependency/FastAPI deprecation warnings may be printed without failing the tests.

## 2 — Before EVERY demo: find and stop old services

Prefer **Ctrl+C in the old service windows**. If a window is gone, inspect a PID and stop **only** verified Smart Room processes. The following queries are read-only:

```powershell
# Port 8000 Gateway owner
Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue |
  Select-Object LocalAddress, LocalPort, OwningProcess

# Process command line for the port owner
Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue |
  ForEach-Object {
    Get-CimInstance Win32_Process -Filter "ProcessId = $($_.OwningProcess)" |
      Select-Object ProcessId, Name, CommandLine
  }

# Existing CoreIOT bridge and simulator
Get-CimInstance Win32_Process |
  Where-Object { $_.Name -match '^python(w)?\.exe$' -and
    $_.CommandLine -match 'coreiot_bridge\.py|simulate_devices\.py' } |
  Select-Object ProcessId, Name, CommandLine
```

To stop a confirmed old Smart Room process, replace `12345` with its actual PID:

```powershell
Stop-Process -Id 12345
```

If the port query returns no results, the Gateway is already stopped. **Do not terminate unrelated Python applications.** Confirm no old bridge or simulator remains before launching.

## 3 — Launch Simulator mode (software-only demonstration)

```powershell
cd 'D:\classies\IOT\SmartRoom_BTL_Starter\SmartRoom_BTL_Starter'
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
.\START_SMARTROOM_DEMO.ps1 -Mode Simulator
```

Enter your **CoreIOT Gateway token** at the secure prompt; do not put it in the source or screenshots. The launcher generates a fresh `SMARTROOM_BRIDGE_KEY`, shares it with spawned processes, creates a new demo DB, and opens three service windows: `[1 GATEWAY]`, `[2 SIMULATOR]`, `[3 COREIOT BRIDGE]`. Do not start a second bridge.

Open `http://127.0.0.1:8000` and `https://app.coreiot.io`.

Expected: local temperature/humidity updates approximately every 2 seconds; `sensor-01` telemetry forwarded to CoreIOT approximately every 5 seconds; Light ON/OFF commands acknowledged by the simulator; confirmed `lightState` reported to CoreIOT. Startup warnings about MQTT port 1883 are security warnings (unencrypted). Use trusted networks; TLS requires broker support/configuration.

## 4 — Launch RealWiFi mode (physical devices)

Stop **all old service windows** first (Section 2), then:

```powershell
cd 'D:\classies\IOT\SmartRoom_BTL_Starter\SmartRoom_BTL_Starter'
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
.\START_SMARTROOM_DEMO.ps1 -Mode RealWiFi
```

Expected: only `[1 GATEWAY]` and `[3 COREIOT BRIDGE]` windows; **no simulator**. `0.0.0.0:8000` means the API listens on the laptop's network interfaces. Only expose this prototype to a **trusted private LAN**, not public Wi-Fi or the Internet: the dashboard command endpoint lacks user authentication and the default development device key is not suitable for production.

Run `ipconfig` and identify the **Wi-Fi** IPv4 address, not a WSL/Hyper-V virtual adapter. Last seen: `10.95.146.42` (not guaranteed for this session). On laptop:

```powershell
Invoke-RestMethod 'http://127.0.0.1:8000/api/health'
Test-NetConnection 10.95.146.42 -Port 8000 # replace with CURRENT Wi-Fi IPv4
```

Try `http://<CURRENT-LAPTOP-WIFI-IP>:8000/api/health` **from another device on the same Wi-Fi**; a test from the laptop alone cannot prove receiver connectivity. If unreachable, check 2.4 GHz Wi-Fi, Windows Private-network firewall allowance, client isolation, and current IP. Do not blindly open port 8000 on a public network.

**ESP-NOW + HTTP architecture:** sender ESP32 reads DHT20/AHT20 → sends matching ESP-NOW packets to receiver ESP32 → receiver connects to Wi-Fi, makes authenticated HTTP requests to PC Gateway → PC MQTT bridge syncs CoreIOT. The old robot MQTT motor-control sketch is **not** a Smart Room ESP-NOW receiver. This Python ZIP **does not contain** ESP32 firmware; flash your team's compatible receiver/sender firmware separately (previously supplied integration package or current teammate code).

Receiver configuration must match: Wi-Fi SSID/password, actual laptop IP, and `X-Device-Key` (development default: `dev-local-key`; Gateway override: `SMARTROOM_DEVICE_KEY`). Sender and receiver must agree on ESP-NOW payload layout, sender peer/receiver MAC, and the Wi-Fi channel selected by the receiver's router. Flash receiver **first** to read its STA MAC and Wi-Fi channel on Serial Monitor (typically 115200), then configure sender and flash it. Do not use a laptop IP as an ESP-NOW address.

**Physical light:** the demonstration receiver code drives the receiver's LED; GPIO pin/polarity depend on the hardware. Do not wire mains power directly to ESP32 pins. The code's `applied` ACK confirms a GPIO command, not an independent electrical measurement. If the light is attached to a separate board, additional reverse ESP-NOW command/ACK firmware is needed.

## 5 — API reference and CORRECT PowerShell manual test

These FastAPI routes exist in this project's source:

| Endpoint | Direction / expected usage |
|---|---|
| `GET /api/health` | Check Gateway status |
| `POST /api/telemetry` | ESP32 receiver → Gateway; header `X-Device-Key` |
| `GET /api/telemetry/latest` | Latest per-device values, status labels |
| `GET /api/telemetry/history?device_id=sensor-01` | Past samples |
| `GET /api/events` | N06 active/resolved event history |
| `POST /api/commands` | Local dashboard requests Light ON/OFF |
| `GET /api/commands?device_id=actuator-01` | Local command history |
| `GET /api/device/commands?device_id=actuator-01` | Device polls pending actions; header `X-Device-Key` |
| `POST /api/device/commands/<id>/ack` | Device replies `{"status":"applied"}` or `failed`; header `X-Device-Key` |
| `GET /api/actuators/light` | Last acknowledged Light state |

**PowerShell does NOT accept raw HTTP lines** such as `POST http://...`, `Content-Type: ...`, `X-Device-Key: ...`. Use `Invoke-RestMethod`:

```powershell
$headers = @{ 'X-Device-Key' = 'dev-local-key' }
$body = @{ device_id='sensor-01'; temperature=25; humidity=50 } | ConvertTo-Json
Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/telemetry' `
  -Method Post -Headers $headers -ContentType 'application/json' -Body $body
Invoke-RestMethod 'http://127.0.0.1:8000/api/telemetry/latest' |
  ConvertTo-Json -Depth 5
```

Successful POST returns `saved: true`, a server timestamp, and `status`. A 401 means the key does not match `SMARTROOM_DEVICE_KEY`; a 422 means the JSON schema is wrong. **Manually posted data is a software test, not real ESP32 data.**

## 6 — N06 NORMAL / WARNING / DANGER and event recording test

Status thresholds match teammate training-data labels; the Gateway uses **rule-based classification, not TinyML inference**:

| Room status | Rule |
|---|---|
| `DANGER` | `temperature >= 40°C` **OR** `humidity >= 70%` |
| `WARNING` | Otherwise, `temperature >= 30°C` **OR** `humidity < 30%` **OR** `humidity >= 60%` |
| `NORMAL` | Otherwise: `temperature < 30°C` and `30% <= humidity < 60%` |

Post this sequence in a separate terminal after starting the Gateway; **for clean screenshots, stop simulator or use a separate test session**, because it continuously overwrites sample values:

```powershell
$h = @{ 'X-Device-Key' = 'dev-local-key' }
function Send-Sample([double]$t, [double]$rh) {
  $json = @{device_id='sensor-01';temperature=$t;humidity=$rh} | ConvertTo-Json
  Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/api/telemetry' `
    -Headers $h -ContentType 'application/json' -Body $json
}
Send-Sample 25 50      # NORMAL
Send-Sample 32 65      # WARNING; high-temp + high-humidity events
Send-Sample 42 75      # DANGER; escalates severity
Invoke-RestMethod 'http://127.0.0.1:8000/api/events?limit=30' |
  ConvertTo-Json -Depth 6
Send-Sample 25 50      # NORMAL; resolves incidents but retains history
Invoke-RestMethod 'http://127.0.0.1:8000/api/events?limit=30' |
  ConvertTo-Json -Depth 6
```

Open the dashboard and verify status colors, current active count, and `active` → `resolved` history. For real hardware N06 evidence, show incoming real ESP32 readings triggering the same rule, not only this manual sequence. The `events` table is persisted to the **current demo session's SQLite file**, not automatically carried to next fresh launch.

## 7 — Two-way T15 Light demonstration

**Local → CoreIOT:** Open `http://127.0.0.1:8000`, click **Light ON**; simulator or ESP32 receiver polls `/api/device/commands` and acknowledges execution. Check `GET /api/actuators/light` (`confirmed=true`, `state=ON`). MQTT bridge publishes `actuator-01` Latest telemetry `lightState=ON` and `light=true`. Repeat OFF.

**CoreIOT → Local:** In CoreIOT `actuator-01` RPC debug send **separately**:

```text
setLight {"state":"ON"}
setLight {"state":"OFF"}
```

Expected when an actual execution ACK is returned: `{"success":true,"status":"applied"}`. Terminal 3 logs RPC; Gateway logs requests; simulator/receiver logs execution. If device is stopped, RPC should **time out**, not claim execution. **Fan / setFan is removed.** CoreIOT dashboards require manual widget configuration to display `actuator-01.lightState`; local-source commands don't necessarily generate an RPC log in Terminal 3, but should publish confirmed light-state telemetry.

## 8 — Demo script / teacher walkthrough (5–7 minutes)

1. Explain topology: ESP-NOW sensor → HTTP receiver → T10 local PC Gateway → T15 CoreIOT MQTT Gateway; Light RPC reverse path.
2. Show Terminal 1 Gateway + Terminal 3 bridge; Simulator mode additionally Terminal 2. Identify whether readings are real or simulated.
3. Show dashboard current temperature/humidity and `NORMAL/WARNING/DANGER` badge.
4. Show `sensor-01` Latest telemetry on CoreIOT; timestamp advances with new samples.
5. Demonstrate N06 with the 4 test readings in Section 6 (or real threshold changes); show events become active, then resolved.
6. Local Light ON → ACK → CoreIOT `lightState=ON`, then CoreIOT `setLight OFF` → ACK → Local Light OFF.
7. Disconnect the device/simulator; show no false `applied`; reconnect and verify recovery. Capture photos/screenshots/logs for grading.

**Do not claim** physical sensor/LED verification unless your team's hardware logs and physical output actually confirm it.

## 9 — Troubleshooting

| Symptom | Action |
|---|---|
| Port `8000` already listening | Section 2: inspect owner and stop old Smart Room Uvicorn process |
| `An old CoreIOT bridge is running` | Section 2: close old bridge, verify no duplicate MQTT clients |
| Script not digitally signed | `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force` in the current terminal; policy may be organization-controlled |
| `POST`/`Content-Type:` not recognized | Use PowerShell `Invoke-RestMethod` full blocks (Section 5) |
| `HTTP 401` for telemetry | Match receiver/device header with `SMARTROOM_DEVICE_KEY` (default `dev-local-key`) |
| `HTTP 422` | Verify JSON types and names `device_id`, `temperature`, `humidity` |
| Dashboard shows stale readings | Simulator/ESP32 must POST fresh data; inspect `received_at` |
| Events not visible after a new startup | New launcher session = new demo DB; old events remain only in old DB until cleaned |
| ESP32 cannot reach laptop | Confirm current Wi-Fi IP, `0.0.0.0` listen, client isolation, private firewall settings |
| ESP-NOW packets absent | Matching MAC, same Wi-Fi channel and binary packet structure |
| CoreIOT not updating | Check token, internet, CoreIOT bridge window, `sensor-01` device, correct latest telemetry key |
| RPC returns timeout | Verify device polls commands and returns matching ACK; simulator must be running in Simulator mode |
| Physical LED stays OFF | Confirm actual GPIO/polarity, wiring, power, code, receiver ACK behavior |
| `setFan` unsupported | Expected: Light-only version |

## 10 — Cleanup old Markdown / demo databases (optional, ONLY when services stopped)

This project has accumulated 7 superseded root `.md` documents: `CHANGELOG_T15_LIGHT_ONLY.md`, `README_DEMO_REAL_HARDWARE.md`, `README_N06_EVENT_DETECTION.md`, `README_SMARTROOM_DEMO_START_TO_FINISH.md`, `README_STATUS_LEVELS.md`, `STEP2_COREIOT.md`, `STEP4_README.md`. All necessary startup/demo instructions are now consolidated here.

Preview exactly what would be removed:

```powershell
.\CLEANUP_SMARTROOM.ps1
```

Only after reviewing filenames and ensuring no Gateway/bridge/simulator processes are running:

```powershell
.\CLEANUP_SMARTROOM.ps1 -Apply
```

The cleanup removes those 7 obsolete Markdown files, timestamped `smartroom_demo_*.db` databases and the explicitly obsolete `smartroom_hardware_test.db`. It **preserves** `README.md`, `smartroom.db`, `smartroom_before_hardware.db`, `.env`, `.venv`, `.git` and application/test code. SQLite deletion is irreversible; back up demo data first if needed for grading. If source files were tracked by Git, `git status` will show deletions; commit them intentionally after review.

## 11 — Shut down and update GitHub

Use **Ctrl+C** in each running Gateway/bridge/simulator service window. Close Serial Monitors; keep original databases, source, and captured test evidence. Use cleanup script only if you want to discard prior demo sessions. For GitHub:

```powershell
git status
git add README.md START_SMARTROOM_DEMO.ps1 CLEANUP_SMARTROOM.ps1
git add -u       # stages tracked deletions of old markdown docs
git status --short
git diff --cached --name-only
git commit -m 'docs: consolidate Smart Room demo into one README and remove old guides'
git push
```

Review the staged list for secrets **before** committing; `.gitignore` already excludes `.venv`, `*.db`, and `.env`. Do **not** commit local passwords, CoreIOT tokens, or Wi-Fi credentials from firmware.

---

**Change summary for this cleanup package:** kept all Gateway/bridge/simulator/test source unchanged; made one complete README; added `CLEANUP_SMARTROOM.ps1` with preview / explicit apply; fixed two stale user-facing text references in `START_SMARTROOM_DEMO.ps1` only (old README name and old IP). Removed old docs and demo DBs from the clean distribution ZIP. Excluded local `.git`, `.venv`, caches and databases from the distribution ZIP; none were deleted from your Windows folder by building this ZIP.
