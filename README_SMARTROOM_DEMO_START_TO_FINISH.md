# Smart Room BTL — Full Demo Runbook (ESP-NOW + RealWiFi + CoreIOT)

**Project root (Windows):** `D:\classies\IOT\SmartRoom_BTL_Starter\SmartRoom_BTL_Starter`  
**Current reported laptop Wi-Fi IP:** `10.95.146.42` (**check every session**)  
**Mode:** `RealWiFi` — **Light only**, no fan  
**System:** YoloUNO sensor sender → ESP-NOW → ESP32 receiver with Wi-Fi HTTP → FastAPI Local Gateway → CoreIOT MQTT bridge. CoreIOT commands return via the bridge and receiver to the physical LED.

> **Read first:** `POST ...`, `Content-Type: ...`, and `X-Device-Key: ...` are **HTTP syntax, not standalone PowerShell commands**. Use the complete `Invoke-RestMethod` example in Step 5. The manual POST test proves the PC API, **not** real sensor connectivity.

## Every demo: 0 — Before you start

- Keep both ESP32 boards and the laptop powered; use a USB **data** cable for flashing and serial logs.
- Connect laptop and **receiver ESP32** to the same trusted 2.4 GHz Wi-Fi/hotspot. The ESP-NOW **sender** does not need an IP address. On some campus/guest Wi-Fi networks, client isolation prevents receiver → laptop access.
- Verify your receiver firmware is configured with the **current** laptop IP, Wi-Fi SSID/password, and device key. Reflash receiver if its compiled IP or credentials are outdated.
- Your Python project, `.venv`, `smartroom.db` and `.env` must remain intact. Don't commit credentials, database files or Wi-Fi passwords to GitHub.
- The demo launcher creates a **new `smartroom_demo_realwifi_*.db` each run**. An empty dashboard on a fresh run is expected until the ESP32 sends data. Old local states and command history do **not** carry into the new demo DB.

## 1 — Cleanly stop old services (avoid port 8000 and duplicate MQTT errors)

Open **PowerShell** or VS Code terminal:

```powershell
cd "D:\classies\IOT\SmartRoom_BTL_Starter\SmartRoom_BTL_Starter"
```

**Preferred:** in the old `[1 GATEWAY]`, `[3 COREIOT BRIDGE]`, or `[2 SIMULATOR]` windows press **Ctrl+C**, then close them.

### 1A. Find the program listening on port 8000

```powershell
Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue |
    Select-Object LocalAddress,LocalPort,OwningProcess
```

If it prints a PID, inspect it (the example `2828` below must be replaced with the PID actually shown):

```powershell
Get-CimInstance Win32_Process -Filter 'ProcessId = 2828' |
    Select-Object ProcessId,Name,CommandLine | Format-List
```

**Only if it is your old Smart Room Uvicorn/Gateway process**, stop it:

```powershell
Stop-Process -Id <PID>
```

Do **not** stop an unrelated service using port 8000.

### 1B. Find old CoreIOT MQTT bridge and simulator

```powershell
Get-CimInstance Win32_Process |
  Where-Object {
    $_.Name -match '^python(w)?\.exe$' -and
    $_.CommandLine -match 'coreiot_bridge\.py|simulate_devices\.py'
  } |
  Select-Object ProcessId,Name,CommandLine | Format-List
```

Verify any listed process belongs to **this project**, then stop those PIDs one by one:

```powershell
Stop-Process -Id <PID>  # replace 12345 with the actual verified PID
```

### 1C. Confirm conflicts are gone

```powershell
Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process |
  Where-Object { $_.Name -match '^python(w)?\.exe$' -and $_.CommandLine -match 'coreiot_bridge\.py' } |
  Select-Object ProcessId
```

There should be **no output** from either command. Otherwise do not start another launcher yet.

## 2 — Confirm current Wi-Fi IPv4

```powershell
ipconfig
```

Use the IPv4 under **Wireless LAN adapter Wi-Fi** (not the WSL virtual Ethernet interface). The most recently supplied IP was `10.95.146.42`. It might change after connecting to another network.

The receiver's firmware gateway URL should be:

```cpp
const char* GATEWAY_URL = "http://10.95.146.42:8000"; // replace if laptop IP changed
const char* DEVICE_KEY  = "dev-local-key";             // demo default only
```

If your PC sets `SMARTROOM_DEVICE_KEY` to another value, use the **same** key in receiver firmware. `dev-local-key` is a development default, **not** the CoreIOT MQTT token. Avoid the default on public/untrusted networks.

## 3 — Start Gateway + CoreIOT bridge (NO simulator)

From the project folder:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\START_SMARTROOM_DEMO.ps1 -Mode RealWiFi
```

Enter the **CoreIOT PC Gateway token** when prompted (hidden input); never paste it into chat, screenshots, source or GitHub. The launcher generates a shared `SMARTROOM_BRIDGE_KEY` and starts:

1. `[1 GATEWAY]` — FastAPI listening on `0.0.0.0:8000` (LAN available if firewall allows).
2. `[3 COREIOT BRIDGE]` — MQTT connected to `app.coreiot.io:1883`.

There is **no simulator** in RealWiFi mode. Do not start `simulate_devices.py` during real-hardware tests, or it may interfere with real sensor values and command ACKs.

**Note:** Your current launcher may still print an *old* IP `10.130.1.115` as an informational hint. Do **not** use it; use the fresh IP from `ipconfig`. The launcher does not determine your current address automatically.

Local dashboard: `http://127.0.0.1:8000`  
Cloud dashboard: `https://app.coreiot.io`

## 4 — Check that laptop Gateway is reachable

On the **laptop**:

```powershell
Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/health'
Test-NetConnection 10.95.146.42 -Port 8000
Invoke-RestMethod -Uri 'http://10.95.146.42:8000/api/health'
```

Expected health fields include `status = ok`, `mode = local-gateway` and `coreiot_sync = bridge-supported`. `TcpTestSucceeded : True` is expected when that IP is assigned and Gateway is listening.

**Important:** A successful connection from the laptop to itself does **not** prove ESP32 network reachability. Test `http://10.95.146.42:8000/api/health` from a **second phone/laptop** on the same network. If that fails, check Windows Defender Firewall (allow Python on the **Private** network only), AP client isolation, and the Wi-Fi IP.

## 5 — Test the HTTP API correctly in PowerShell (manual, simulated values)

This test is helpful before ESP32 flashing. **Copy the entire block** into PowerShell; do not type raw `POST`, `Content-Type:` or unquoted JSON as separate commands.

```powershell
$headers = @{ 'X-Device-Key' = 'dev-local-key' }
$body = @{
  device_id   = 'sensor-01'
  temperature = 28.4
  humidity    = 53.2
} | ConvertTo-Json

Invoke-RestMethod `
  -Uri 'http://127.0.0.1:8000/api/telemetry' `
  -Method Post `
  -Headers $headers `
  -ContentType 'application/json' `
  -Body $body
```

Expected: `saved : True` and a `received_at` timestamp (not a literal fixed number).

Check stored data:

```powershell
Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/telemetry/latest' |
  ConvertTo-Json -Depth 5
```

Expected structure:

```json
{"devices":[{"device_id":"sensor-01","temperature":28.4,"humidity":53.2,"received_at":1790000000000}]}
```

The timestamp in the example is illustrative. If you get `401`, verify device key. If `422`, verify JSON schema. **Remember these are manually entered values**, not physical DHT20 readings.

## 6 — Flash ESP-NOW receiver FIRST (Wi-Fi + HTTP + LED)

Use the firmware from `SmartRoom_ESPNow_RealWiFi_Integration.zip`:

- Receiver sketch: `code_receiver/SmartRoom_Receiver_HTTP.ino`.
- Arduino IDE: install the Espressif ESP32 board package and **ArduinoJson 7**; select the actual ESP32-S3 board and COM port.
- Configure `WIFI_SSID`, `WIFI_PASSWORD`, `GATEWAY_URL = "http://10.95.146.42:8000"` (or fresh address), and `DEVICE_KEY`.
- Configure `LIGHT_PIN` for the **actual output** and polarity of the receiver board; sample code's GPIO 2 is an example, not universal. Use only a properly wired low-voltage LED with resistor or a verified driver; never connect a mains light directly to GPIO.
- Upload and open Serial Monitor at **115200 baud**. Note the printed **ESP-NOW receiver MAC** and **Wi-Fi channel**.

If receiver connects to Wi-Fi but HTTP says `-1`/times out, first solve Step 4 LAN reachability. ESP-NOW cannot fix HTTP/network isolation.

## 7 — Flash ESP-NOW sensor sender SECOND (YoloUNO)

- Sender code from the integration ZIP: `code_sender/main.cpp`.
- Use your teammate's existing YoloUNO **PlatformIO** project configuration and backup `src/main.cpp` before editing.
- Configure the sender's `receiverMac[]` to match the receiver's printed MAC, and `WIFI_CHANNEL` to match the receiver's Wi-Fi channel.
- Keep board sensor wiring and libraries from the working firmware. The inspected sender uses an Adafruit AHTX0-compatible sensor and I²C `Wire.begin(11,12)`; verify your board's actual wiring.
- Upload the sender, open Serial Monitor at **115200 baud**.

**Expected sender:** periodic temperature/humidity readings and ESP-NOW sends.  
**Expected receiver:** `[ESP-NOW RX]` with readings, then HTTP POST `/api/telemetry` returning `200`.

The uploaded sender and the new receiver example use a matching **packed 33-byte ESP-NOW payload**. Do not use the uploaded `esp32-s3 nhan lai/sketch_nov24a.ino` as a Smart Room receiver; it contains MQTT robot-motor control rather than ESP-NOW receiving.

**ESP-NOW channel rule:** Sender's fixed channel must equal receiver's current Wi-Fi AP channel. If the router changes channels, sender may need reflashing/reconfiguration.

## 8 — Verify REAL sensor telemetry

Only perform this check after both boards run:

1. Sender Serial Monitor: real DHT20/AHT20 temperature/humidity.
2. Receiver Serial Monitor: matching ESP-NOW received readings and HTTP `200`.
3. PC Gateway terminal: `POST /api/telemetry` successes.
4. `http://127.0.0.1:8000/api/telemetry/latest` shows new **timestamps** and values.
5. CoreIOT → `sensor-01` → **Latest telemetry** shows corresponding readings after bridge forwarding.

Try changing temperature near the sensor gently and watch the readings change. Make sure you are **not** confusing Step 5's static manual test with live readings.

## 9 — Test confirmed Light ON/OFF in BOTH directions

### Path A: Local dashboard → physical receiver LED → CoreIOT

1. Open `http://127.0.0.1:8000`, press **Light ON**.
2. Receiver polls `GET /api/device/commands?device_id=actuator-01` with `X-Device-Key`.
3. Receiver changes its correctly wired LED output.
4. Receiver sends `POST /api/device/commands/{id}/ack` with `{"status":"applied"}` **after** executing the command.
5. Local Gateway's `GET /api/actuators/light` shows `confirmed=true`, `state=ON`.
6. CoreIOT bridge publishes `actuator-01` telemetry `lightState=ON`, `light=true` after it sees confirmed state. Confirm the CoreIOT widget actually reads `lightState`.

Repeat with Light OFF.

### Path B: CoreIOT → physical receiver LED → Local dashboard

1. On CoreIOT RPC debug for **`actuator-01`**, send commands separately:

```text
setLight {"state":"ON"}
setLight {"state":"OFF"}
```

2. Terminal `[3 COREIOT BRIDGE]` handles RPC; `[1 GATEWAY]` queues it.
3. Receiver executes LED command and sends ACK.
4. CoreIOT should return `{"success":true,"status":"applied"}` after the ACK; Local Dashboard should reflect the confirmed state.

**No fan:** `setFan` is intentionally unsupported in this Light-only build.

**Hardware scope:** In the provided sample, the LED is on the **receiver ESP32**. Sensor readings travel over ESP-NOW, but **light-control commands do not go back over ESP-NOW to the sender**. If the real light is physically on the sender, additional ESP-NOW reverse-command + ACK firmware is required. Also, an ACK in this demo confirms a GPIO operation, not independent electrical measurement of light output.

## 10 — Common failures and fixes

| Symptom | What to do |
|---|---|
| `POST : The term 'POST' is not recognized` | Use complete `Invoke-RestMethod` block in Step 5, not raw HTTP notation. |
| `Content-Type: is not recognized` | Put the content type in `-ContentType 'application/json'`. |
| `Unexpected token` with JSON | Build `$body = @{...} \| ConvertTo-Json` as in Step 5. |
| Port 8000 already in use | Run Step 1A; inspect PID and stop old Gateway only. |
| Old CoreIOT bridge running | Run Step 1B and stop the old bridge PID; don't launch duplicates. |
| ESP32 HTTP error/timeout | Recheck Wi-Fi IP, port, firewall, AP isolation, router SSID, gateway bind `0.0.0.0`. |
| HTTP `401 Invalid device key` | Match receiver `DEVICE_KEY` and PC `SMARTROOM_DEVICE_KEY`. |
| HTTP `422` | Send exact `device_id`, `temperature`, `humidity` JSON types. |
| No ESP-NOW packets | Verify receiver MAC, same channel, correct 33-byte layout and both boards powered. |
| CoreIOT sensor stale | Check bridge terminal, token, `sensor-01` and fresh local timestamps. |
| CoreIOT RPC times out | Receiver must poll for commands and acknowledge. Check device key, real hardware Wi-Fi and logs. |
| Fan widget still shows | Remove stale Fan widgets on CoreIOT dashboard; use `setLight` and `lightState`. |
| Dashboard empty after restart | Demo creates a new isolated DB each time; wait for first real ESP32 readings. |
| A launcher message mentions `10.130.1.115` | That is a stale text hint in the current `.ps1`, not your actual LAN IP. Use `ipconfig`. |

## 11 — Evidence to record during the team demo

- Real sensor and receiver Serial Monitor logs, including ESP-NOW packet reception and HTTP success.
- Screenshot of Gateway live temperature/humidity and confirmed light state.
- CoreIOT `sensor-01` latest telemetry matching fresh Gateway values.
- CoreIOT `actuator-01` `lightState` changing after Local Light ON/OFF.
- CoreIOT RPC `setLight` returning `applied` **and** video of the receiver LED changing.
- Disconnect/reconnect test: stop/restart receiver or bridge; confirm no false `applied` response when actuator is offline.
- Distinguish manual test data from real-hardware results in report.

## 12 — Shut down / restart next time

1. Press **Ctrl+C** in both spawned windows `[1 GATEWAY]` and `[3 COREIOT BRIDGE]`.
2. Close both ESP32 Serial Monitors and unplug hardware safely.
3. Keep your repository, `.venv`, `smartroom.db`, `.env` and logs. The demo's newly named DB can be archived for evidence but should not be committed.
4. Next demo, return to **Step 1** and run `START_SMARTROOM_DEMO.ps1 -Mode RealWiFi` again.

---

## Changelog for this README

- **Replaced/remade:** one complete, linear startup → cleanup → manual PowerShell HTTP test → ESP-NOW receiver/sender flashing → T10/T15 two-way light control → troubleshooting → shutdown guide.
- **Updated:** latest supplied Wi-Fi IP `10.95.146.42` (with note to verify every run).
- **Explained:** `POST`/headers are not PowerShell commands; `Invoke-RestMethod` is required for manual API checks.
- **Preserved:** Gateway source, existing `START_SMARTROOM_DEMO.ps1`, firmware, `.env`, `.venv`, all local databases and CoreIOT credentials; this README does not alter them.
