# Step 2 — Connect existing SmartRoom Local Gateway to CoreIOT

This is a one-shot *gateway protocol* check, not yet full T15 bidirectional synchronization.
The original FastAPI backend, dashboard, simulator, and SQLite database are unchanged.

## 1. Terminal A — run the existing backend

From the project root in Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn gateway.main:app --reload
```

## 2. Terminal B — run the existing simulator

```powershell
.\.venv\Scripts\python.exe simulator/simulate_devices.py
```

## 3. Terminal C — verify local telemetry

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/telemetry/latest
Test-NetConnection app.coreiot.io -Port 1883
```

## 4. Terminal C — add credentials for this session only

```powershell
$env:COREIOT_HOST = 'app.coreiot.io'
$env:COREIOT_PORT = '1883'
$env:COREIOT_TOKEN = Read-Host 'Paste CoreIOT Gateway access token (hidden)' -AsSecureString | ForEach-Object { [System.Net.NetworkCredential]::new('', $_).Password }
.\.venv\Scripts\python.exe gateway/coreiot_bridge.py
Remove-Item Env:COREIOT_TOKEN
```

The password prompt is hidden, and the access token is never printed. This uses unencrypted MQTT/1883 per CoreIOT sample docs, so do not run on an untrusted network; if the tenant supports MQTT over TLS, use `COREIOT_PORT=8883` and `COREIOT_TLS=1` instead.

Expected output includes `[MQTT] Connected`, `v1/gateway/connect`, `v1/gateway/telemetry`, and `[DONE]`.

## 5. Check CoreIOT web UI

In **Devices**, look for `sensor-01` (created/linked by the gateway). Open its **Latest telemetry** and verify `temperature` and `humidity` correspond to the local readings. Check its **Relations** or gateway association if available.

MQTT QoS 1 confirmation is not proof of cloud storage or T15 completion; confirm in the CoreIOT UI. If no device is created, capture the redacted terminal errors and screenshots without access tokens.

## 6. What this DOES NOT do yet

It only sends the latest reading once. It does not continuously synchronize new readings, transfer CoreIOT commands back to the simulator, or queue data while offline. These are the next development stages.

### Change log

- Added `gateway/coreiot_bridge.py` (new; standalone CoreIOT Gateway API one-shot test).
- Added `STEP2_COREIOT.md` (these instructions).
- Updated `requirements.txt` (added paho-mqtt).
- Unchanged: `gateway/main.py`, `gateway/static/index.html`, `simulator/simulate_devices.py`, `tests/test_gateway.py`, `smartroom.db` (not included in ZIP), `.env` (not included in ZIP).

Copy only the added two files and the updated `requirements.txt` into the *matching* locations in your current project. Do not replace the entire project folder if you already have saved data.
