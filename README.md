<<<<<<< HEAD
# Smart Room Monitoring — Local Gateway (T10 + T15)

Current implementation: **light-only**, no fan. The Local Dashboard and CoreIOT Gateway now share the last ACK-confirmed light state through `actuator-01` telemetry; CoreIOT RPC `setLight` also controls the local queue. Real ESP32 integration is still a separate step.

See `CHANGELOG_T15_LIGHT_ONLY.md` for exact file changes, migration, manual copy steps and limitations.

## Windows start (after initial setup)
From your existing project folder, open PowerShell:

```powershell
$env:COREIOT_HOST = 'app.coreiot.io'
$env:COREIOT_PORT = '1883'
$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
$bytes = New-Object byte[] 32
$rng.GetBytes($bytes)
$env:SMARTROOM_BRIDGE_KEY = [Convert]::ToBase64String($bytes)
$rng.Dispose()
$env:COREIOT_TOKEN = Read-Host 'Gateway token' -AsSecureString | ForEach-Object { [System.Net.NetworkCredential]::new('', $_).Password }

$python = (Resolve-Path '.\.venv\Scripts\python.exe').Path
$folder = (Get-Location).Path
Start-Process powershell.exe -WorkingDirectory $folder -ArgumentList @('-NoExit','-Command',"& '$python' -m uvicorn gateway.main:app --host 127.0.0.1 --port 8000")
Start-Process powershell.exe -WorkingDirectory $folder -ArgumentList @('-NoExit','-Command',"& '$python' simulator/simulate_devices.py")
Start-Process powershell.exe -WorkingDirectory $folder -ArgumentList @('-NoExit','-Command',"& '$python' gateway/coreiot_bridge.py --watch --rpc --interval 5")
```

Three new windows inherit the same bridge key and CoreIOT token. Run it once only to avoid duplicate MQTT bridges or port conflicts. Stop each child with Ctrl+C when finished. For real hardware tests, stop the simulator and connect your actual firmware/adapter (not included). Do not bind the unauthenticated API to untrusted networks.

## Verify
1. Open http://127.0.0.1:8000 and press Light ON. Simulator logs `ACK ... light=ON`.
2. Local dashboard shows Confirmed light state ON after ACK.
3. Bridge shows `[SYNC] actuator-01 light=ON confirmed`; CoreIOT `actuator-01` Latest telemetry shows `lightState = ON` and `light = true` (often after up to ~5 seconds).
4. CoreIOT RPC debug terminal for `actuator-01`: `setLight {"state":"OFF"}`. Expect `{"success":true,"status":"applied"}` when simulator ACKs. Local dashboard should then display OFF and CoreIOT state should follow.
5. `setFan` is no longer supported; remove its CoreIOT dashboard/RPC widgets manually. Existing historical fan rows in your SQLite DB are preserved but not executed.

Tests: `.\.venv\Scripts\python.exe -m pytest -q`.

Security: demo device key and local commands are not production-grade; avoid exposing API or MQTT token. Port 1883 is not encrypted; use TLS on a verified supported endpoint where possible.
=======
# SmartRoom-IoT-BTL
>>>>>>> 99b6a2bc2b8d356928ac858a00803e7d35beec79
