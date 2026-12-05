# Smart Room BTL — Real ESP32 hardware demo runbook

**Version:** Light-only T10/T15 project (no `setFan`). **Platform:** Windows 11 + PowerShell + Python Gateway + CoreIOT. **Last updated:** 2026-12-05. **Revision:** Added find/stop old Gateway and old CoreIOT bridge before every demo.

This runbook is based on the source in `SmartRoom_T15_LightOnly_CleanProject.zip`. It describes the **actual existing API**, not a claimed completed hardware adapter. **There is no ESP32 USB/Wi-Fi firmware/serial adapter bundled with the Python project.** Your teammates must implement one of the protocols below before a physical end-to-end demo works.

## 0. Address and network (check every demo session)

Your `ipconfig` showed:

- **Wi-Fi IPv4: `10.95.146.42`** — possible laptop LAN address for ESP32 HTTP connection *today*, provided both devices can reach each other.
- Wi-Fi subnet: `255.255.0.0`, gateway: `10.130.0.1`.
- **Do not use `172.25.192.1`** — this is the WSL Hyper-V virtual adapter, not the Wi-Fi address.
- Recheck with `ipconfig` on every new network. College/campus Wi-Fi can block device-to-device connections even when both devices have IP addresses. A trusted phone hotspot or private router is preferable.

Network addresses are **not persisted**. The ESP32 should target `http://<laptop-Wi-Fi-IP>:8000` when using direct HTTP over Wi-Fi. The laptop dashboard is always accessible at `http://127.0.0.1:8000`.

**Security:** The prototype has a development device key (`dev-local-key`) and an unauthenticated local command-enqueue endpoint. Expose port 8000 only temporarily on a controlled/private network; never port-forward or expose it to the internet. Use LEDs/low-voltage loads with proper drivers; never drive a mains lamp directly from an ESP32 GPIO. MQTT port 1883 is unencrypted.

## 1. Before teammates arrive

1. Confirm the project path:
   `D:\classies\IOT\SmartRoom_BTL_Starter\SmartRoom_BTL_Starter`
2. Back up your current `smartroom.db`, `.env`, and project folder. Do not overwrite them with clean project ZIPs.
3. Use the light-only update. The dashboard must have **Light ON / Light OFF**, not fan controls.
4. Bring USB **data** cables, laptop charger, ESP32/YoloUNO, DHT20, actuator LED/driver, 2.4 GHz Wi-Fi/hotspot, working PlatformIO firmware, and ability to view Serial Monitor.
5. Know the CoreIOT **gateway** token (do not paste it in screenshots/chat).
6. Have `START_SMARTROOM_DEMO.ps1` next to your `gateway` and `simulator` folders.
7. From PowerShell inside the project:

   ```powershell
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   .\.venv\Scripts\python.exe -m pytest -q
   ```

   Dependencies/tests only need to be rerun after changing code or the environment.

## 2. START HERE every demo — find and stop old Gateway / CoreIOT bridge

**Why:** The demo launcher refuses to start when TCP port 8000 is already in use, or when another `coreiot_bridge.py` is running. These are safety checks to avoid port conflicts, duplicated MQTT clients, and different bridge keys. **Run these checks every time before `START_SMARTROOM_DEMO.ps1`.** Do not just close a tab: a process may still be running.

Open VS Code PowerShell (or PowerShell) in your project folder:

```powershell
cd "D:\classies\IOT\SmartRoom_BTL_Starter\SmartRoom_BTL_Starter"
```

### 2A. Find the old Gateway occupying port 8000

```powershell
Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue |
    Select-Object LocalAddress, LocalPort, OwningProcess

Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue |
    ForEach-Object {
        Get-CimInstance Win32_Process -Filter "ProcessId = $($_.OwningProcess)" |
            Select-Object ProcessId, Name, CommandLine
    }
```

- **No output:** port 8000 is free; skip to 2C.
- **Python/Uvicorn from your `SmartRoom_BTL_Starter` project:** stop that old service (2B).
- **Unrelated process:** do **not** kill it. Close that application's service deliberately or choose another port and update the project/ESP32 settings consistently.

### 2B. Stop the old Gateway

Preferred method: switch to the old Gateway PowerShell window and press **Ctrl+C**. If you cannot locate it, stop **only the confirmed old Gateway PID**:

```powershell
# Replace 2828 with the ACTUAL PID found in step 2A.
Stop-Process -Id <PID>
```

**Do not run `Stop-Process -Name python`**; that could kill unrelated Python work. Re-check port 8000 with the find command from 2A.

### 2C. Find the old CoreIOT bridge

```powershell
Get-CimInstance Win32_Process |
    Where-Object {
        $_.Name -match '^python(w)?\.exe$' -and
        $_.CommandLine -match 'coreiot_bridge\.py'
    } |
    Select-Object ProcessId, Name, CommandLine
```

**No output:** no old bridge detected. Otherwise check the full command line belongs to **this** Smart Room project.

### 2D. Stop the old CoreIOT bridge

Preferred method: go to its old bridge window and press **Ctrl+C**. If the terminal is lost, stop only the confirmed PID:

```powershell
# Replace 12345 with the ACTUAL bridge PID from step 2C.
Stop-Process -Id <PID>
```

If multiple results belong to your Smart Room project, stop **each confirmed PID**. Do **not** stop Python processes belonging to other projects. Confirm 2C now prints nothing.

### 2E. Stop any old simulator (when switching to real hardware)

Find it:

```powershell
Get-CimInstance Win32_Process |
    Where-Object {
        $_.Name -match '^python(w)?\.exe$' -and
        $_.CommandLine -match 'simulate_devices\.py'
    } |
    Select-Object ProcessId, Name, CommandLine
```

If running, press **Ctrl+C** in its terminal or stop its **confirmed** PID with `Stop-Process -Id <PID>`. In **RealWiFi** or **RealUSB** mode, the simulator must not be running, or its readings and ACKs can be mistaken for real hardware.

### 2F. Final preflight — both checks must return NO output

```powershell
Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process |
    Where-Object {
        $_.Name -match '^python(w)?\.exe$' -and
        $_.CommandLine -match 'coreiot_bridge\.py'
    } |
    Select-Object ProcessId
```

If either returns a result, resolve it before continuing. Do **not** simply rerun the launcher repeatedly.

## 3. Start the complete demo from the beginning (one-command launcher)

With the old services stopped, enter:

```powershell
cd "D:\classies\IOT\SmartRoom_BTL_Starter\SmartRoom_BTL_Starter"
Set-ExecutionPolicy -Scope Process Bypass
```

**Option 1 — software-only baseline** (three windows: Gateway, Simulator, CoreIOT bridge):

```powershell
.\START_SMARTROOM_DEMO.ps1 -Mode Simulator
```

Enter the **CoreIOT Gateway token** when prompted (hidden). Verify local dashboard, MQTT telemetry and `setLight` RPC. To switch to real hardware, press **Ctrl+C** in all three new windows, then **repeat Step 2** to ensure the processes are stopped. Don't run two launchers at once.

**Option 2 — real ESP32 over Wi-Fi HTTP** (two windows: Gateway, CoreIOT bridge; **no simulator**):

```powershell
.\START_SMARTROOM_DEMO.ps1 -Mode RealWiFi
```

The Gateway listens at `0.0.0.0:8000`; the ESP32 must connect to your **current** laptop Wi-Fi address, e.g. `http://10.95.146.42:8000` only if `ipconfig` still shows that address. The launcher creates a fresh demonstration database and shared bridge key for its subprocesses; your original `smartroom.db` is preserved.

**Option 3 — real ESP32 via USB Serial** (two windows; serial adapter **not included**):

```powershell
.\START_SMARTROOM_DEMO.ps1 -Mode RealUSB
```

The Gateway listens at `127.0.0.1:8000`. Run your verified USB-serial-to-HTTP adapter separately. A successful launch **does not by itself connect the board**; see Sections 5–8 for the hardware workflow.

### After launch — verify the PC before touching hardware

1. In a browser on the laptop, open `http://127.0.0.1:8000/`.
2. Check `http://127.0.0.1:8000/api/health` and confirm the Gateway is healthy.
3. Look for the bridge MQTT connected and registering `sensor-01` / `actuator-01`.
4. In RealWiFi mode, run `ipconfig` and test `http://<current-laptop-Wi-Fi-IP>:8000/api/health` **from another device on the same network**. Campus Wi-Fi isolation or Windows Firewall may prevent access; a private hotspot is preferable.
5. Real hardware mode does not generate simulated telemetry. If values are absent until firmware posts data, that is **normal**.

**Stop at the end:** press **Ctrl+C** in each launched service window. Next session, always restart from Section 2.

## 4. Baseline simulation (before real boards)

- Laptop: `http://127.0.0.1:8000/` shows changing temperature/humidity.
- `http://127.0.0.1:8000/api/health` shows status `ok`.
- CoreIOT `sensor-01` latest telemetry shows temperature/humidity.
- Press Light ON on Local Dashboard: simulator shows `ACK ... light=ON`; bridge shows `[SYNC] actuator-01 light=ON confirmed`; CoreIOT `actuator-01` Latest telemetry contains `lightState=ON` / `light=true`.
- From CoreIOT RPC debug widget (target device `actuator-01`), send `setLight {"state":"OFF"}`. Expected `{"success":true,"status":"applied"}` only after simulator ACK.
- Stop the simulator **and terminate all running old services** before starting real-hardware mode.

## 5. First, validate your teammates' boards standalone

1. Plug in USB, locate COM port using Device Manager or PlatformIO.
2. Check firmware uploads/boots successfully and Serial Monitor reports true DHT20 readings (not hardcoded values).
3. Check the actual light actuator (e.g. LED) can switch ON/OFF using firmware alone.
4. If using ESP-NOW (T06), show a real packet transmitted from one ESP32 to a second ESP32, with matching payload/sequence numbers. ESP-NOW itself does **not** directly connect to the PC's HTTP API; one ESP32 must act as a Wi-Fi/USB bridge to the PC.
5. Record the packet format, source device ID, Wi-Fi SSID used, and which board interfaces with the PC.

## 6. Choose exactly one PC ↔ hardware transport

### Option A — ESP32 → Python Gateway directly over Wi-Fi HTTP

Use `RealWiFi` launcher mode and ensure ESP32 + laptop are on the **same reachable LAN**, preferably a personal hotspot. Give the firmware your laptop Wi-Fi IP (`10.95.146.42` **only while unchanged**). Check Wi-Fi firewall; allow **TCP port 8000** on private network only. The board must issue these HTTP calls:

**Real sensor (device ID `sensor-01`)**

```
POST http://10.95.146.42:8000/api/telemetry
Content-Type: application/json
X-Device-Key: dev-local-key

{"device_id":"sensor-01","temperature":28.4,"humidity":53.2}
```

Successful response: `{"saved":true,"received_at":<milliseconds>}`.

**Real light controller (device ID `actuator-01`)**

```
GET http://10.95.146.42:8000/api/device/commands?device_id=actuator-01
X-Device-Key: dev-local-key
```

Example response:

```json
{"commands":[{"id":"<command-id>","actuator":"light","state":"ON"}]}
```

For each pending `light` command: change the physical output **first**, then ACK:

```
POST http://10.95.146.42:8000/api/device/commands/<command-id>/ack
Content-Type: application/json
X-Device-Key: dev-local-key

{"status":"applied"}
```

If physical actuation failed, ACK `{"status":"failed"}` instead; never falsely send `applied`. An ACK means firmware executed the output command, **not** that a hardware feedback sensor independently measured the light. The project's confirmed state is last-ACK state, not physical-state sensing.

If ESP-NOW is used, the designated bridge ESP32 must forward real sensor values and command/ACK outcomes to the above HTTP API. Your exact ESP-NOW wire format depends on teammate firmware.

### Option B — ESP32 via USB serial to PC

Use `RealUSB` launcher mode. The ESP32 can send structured messages over its COM port, but your Python Gateway **does not currently read serial**. A teammate must provide a USB-serial adapter script to translate sensor serial messages into `POST /api/telemetry`, and translate pending light commands into serial instructions and returned physical ACK into `POST /api/device/commands/{id}/ack`.

You cannot claim real hardware connectivity by starting only two Python services; you must also run and verify the device adapter. Agree on an explicit serial protocol including command ID and ACK so you don't acknowledge the wrong command.

## 7. Check connectivity before end-to-end demo

On laptop (real Wi-Fi mode), check:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
ipconfig
Get-NetTCPConnection -LocalPort 8000 -State Listen
```

From a **different device** on the same network, open `http://<laptop-Wi-Fi-IP>:8000/api/health`. A laptop-only localhost test is **not sufficient** proof of network reachability. If not reachable: verify current IP, Wi-Fi isolation, correct port, and firewall Private profile. Use a private hotspot if the campus blocks client-to-client traffic.

**Manual API smoke test — NOT hardware evidence**: From laptop only, you may test ingestion with:

```powershell
$headers = @{ 'X-Device-Key' = 'dev-local-key' }
$body = @{device_id='sensor-01';temperature=28.4;humidity=53.2} | ConvertTo-Json
Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/telemetry' -Method Post -Headers $headers -ContentType 'application/json' -Body $body
```

This proves the API accepts JSON, **not** that ESP32 measurements are connected. Use a separate demo database or delete clearly labeled manual test records before collecting real evidence.

## 8. End-to-end test sequence (real hardware)

Keep Gateway and CoreIOT bridge running; **do not run simulator**.

1. **Sensor → Local Gateway**: firmware reads DHT20 and posts `sensor-01`. Confirm `GET /api/telemetry/latest` shows fresh values and timestamps. Compare against ESP32 Serial Monitor. Change the surrounding conditions slightly and observe real measurements update.
2. **Local Gateway → CoreIOT**: CoreIOT `sensor-01` Latest telemetry should change following the real reading (bridge default interval 5 s).
3. **Local Light ON → ESP32**: press Local Dashboard Light ON. Record queued `command_id`, check device receives the same ID, physically turns LED ON, and ACKs. Check local command status becomes `applied` and `GET /api/actuators/light` shows `state=ON`/`confirmed=true`.
4. **Local state → CoreIOT**: CoreIOT `actuator-01` Latest telemetry should show `lightState=ON` and `light=true`. This demonstrates the Local-to-Cloud control-result synchronization.
5. **CoreIOT → Real ESP32**: RPC debug target `actuator-01` → `setLight {"state":"OFF"}`. Verify actual LED OFF, device ACK, RPC reply `{"success":true,"status":"applied"}`, and Local Dashboard confirmed OFF. Reverse and retest ON.
6. **Two-way consistency**: after each change, both dashboards agree about the **last acknowledged** state. Note that this app does not automatically detect manual physical switch changes without firmware reporting them.
7. **Failure / reconnect**: stop or unplug hardware adapter. Send `setLight` RPC; it should **not** report `applied` without ACK. Restore hardware and verify new commands work again. **Do not leave old pending commands armed before reconnecting a real load.** Review `GET /api/commands?device_id=actuator-01`; safest is a fresh dedicated test DB before a demo.

## 9. CoreIOT cloud widget configuration

- Device: `sensor-01` — latest telemetry keys `temperature`, `humidity`.
- Device: `actuator-01` — latest telemetry keys `lightState`, `light`, optionally `lightCommandId`.
- RPC Debug target: `actuator-01`, method `setLight`, params `{"state":"ON"}` or `{"state":"OFF"}`.
- Remove old **Fan** buttons and `setFan` RPC widgets. `setFan` is intentionally unsupported.
- If the value doesn't change: check the **telemetry device and key** (`actuator-01`/`lightState`), command ACK, bridge logs, and whether bridge remains connected.

## 10. Troubleshooting

| Symptom | Check / fix |
|---|---|
| `Connection refused` from board | Gateway uses `0.0.0.0`; IP is current laptop Wi-Fi IP, port 8000 open on trusted LAN; hotspot not isolating clients |
| 404 or 401 on device request | Exact endpoint and `X-Device-Key` header match; `SMARTROOM_DEVICE_KEY` defaults to `dev-local-key` |
| 401 on MQTT bridge local command | Both processes need the **same** generated `SMARTROOM_BRIDGE_KEY`; launch them from one parent PowerShell with launcher |
| CoreIOT RPC timeout | Ensure bridge running and subscribed; device must read queue, physically act, send ACK before RPC deadline (default 15 s) |
| Telemetry visible but no real device change | Simulator/manual test may be source; verify true real device sender and current timestamp |
| Dashboard still displays old light status | Last acknowledged state in database; there is no physical readback; use fresh test DB for a clean demo |
| Stale command activates on reconnect | Use new, dedicated `SMARTROOM_DB` before attaching physical hardware; inspect pending queue first |
| MQTT repeatedly disconnects | Stop duplicate `coreiot_bridge.py` processes and relaunch once |
| Port 8000 already bound | Stop old Uvicorn or inspect `Get-NetTCPConnection -LocalPort 8000 -State Listen` |

## 11. Save evidence for scoring

- Film sensor/LED hardware and the two dashboards together when possible.
- Screenshot DHT20 serial values, HTTP ingestion logs/API data, CoreIOT telemetry timestamp, command ID → device ACK → CoreIOT RPC reply, before/after disconnected state.
- Do not label simulator or manual HTTP smoke-test data as **hardware results**.
- T10 local interface and T15 CoreIOT sync are supported by the current project; T06 ESP-NOW and real-device execution are proved only when teammates demonstrate actual hardware.

## 12. Finish safely

In each opened PowerShell window press Ctrl+C. Check no old bridge/Uvicorn remains. Shut down power to test actuators safely; save logs/screenshots. Credentials were supplied interactively and need to be re-entered at the next start. Your original `.env`, `.venv` and `smartroom.db` are untouched by the launcher.

## 13. Tell the integrator these four facts

1. Device transport: Wi-Fi HTTP, ESP-NOW through bridge ESP32, or USB serial.
2. Exact ESP32 firmware **sensor JSON / serial output**.
3. Which board drives the LED, and the GPIO / driver used.
4. Whether physical actuation ACK includes the original `command_id`.

Until these are known, no generic Python run command can complete the physical-device integration by itself.
