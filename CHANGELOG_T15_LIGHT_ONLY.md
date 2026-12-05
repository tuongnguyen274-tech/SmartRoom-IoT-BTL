# Smart Room BTL — T15 Light-only bidirectional sync (2026-12-03)

## Changes
- MODIFIED `gateway/main.py`: rejects new fan commands (HTTP 422); device command polling ignores legacy fan commands; provides latest *acknowledged* light state at `/api/actuators/light` and authenticated `/api/bridge/actuators/light`. Health status reflects presence of the bridge interface, not actual MQTT connectivity.
- MODIFIED `gateway/coreiot_bridge.py`: only accepts CoreIOT `setLight` RPC; `setFan` receives `unsupported_method`. Publishes the last acknowledged light state as telemetry of `actuator-01`, including `lightState` (`ON`/`OFF`), `light` (boolean), and `lightCommandId`. Resends current sensor/light snapshots after MQTT reconnect.
- MODIFIED `gateway/static/index.html`: fan controls removed, light ON/OFF and last confirmed light state displayed; T15 description updated.
- MODIFIED `simulator/simulate_devices.py`: light only, no fan state or fan processing.
- MODIFIED `tests/test_gateway.py` and `tests/test_step4.py`: fan rejection, ACK-gated state, bridge authentication, RPC parsing, telemetry payload tests.
- MODIFIED `README.md` and `STEP4_README.md`: current operation, setup, live-verification limits.

## Important limits
- **One direction**: CoreIOT `setLight` -> MQTT RPC bridge -> local command -> actual device/simulator ACK -> success response.
- **Other direction**: Local dashboard `Light ON/OFF` -> local command -> actual device/simulator ACK -> MQTT bridge publishes updated `lightState`/`light` as `actuator-01` telemetry in CoreIOT.
- Cloud dashboard widgets do **not** automatically update unless bound to `actuator-01` `lightState` (and do not automatically invoke RPC unless configured for `setLight`).
- The MQTT bridge polls at `--interval` (default 5 seconds); state publishing is eventual, not instantaneous. Intermediate very fast toggles may be coalesced to the final state.
- No fan hardware; old fan commands may remain in the original SQLite history but will not be polled/executed in the new code.
- The last acknowledged state is recorded history and might be stale after a device restart or network failure. No physical-state readback or power-on reconciliation is implemented.
- Real ESP32 firmware integration, MQTT connectivity and cloud widget configuration **must be tested on site**.
- The local command API remains unauthenticated and intended for loopback only. Do not expose to untrusted networks.

## Apply to your existing Windows project
1. Stop Gateway, Simulator, MQTT Bridge.
2. **Back up** `gateway/main.py`, `gateway/coreiot_bridge.py`, `gateway/static/index.html`, `simulator/simulate_devices.py`.
3. Copy the four modified app files from this ZIP to the corresponding existing paths (or use the supplied `CHANGED_FILES_ONLY` patch ZIP).
4. Optional: copy updated tests and docs. Leave `.venv`, `smartroom.db`, `.env`, secrets, tokens, and CoreIOT devices unchanged. **Do not replace your database.**
5. Set `SMARTROOM_BRIDGE_KEY` consistently in Gateway and MQTT bridge and set your CoreIOT token. Start exactly one Gateway, one bridge and the simulator for testing.
6. In CoreIOT, remove any `setFan` button/widget and configure `setLight` RPC on `actuator-01` with `{"state":"ON"}` / `{"state":"OFF"}`. Bind a state widget to `actuator-01` latest telemetry key `lightState` (or `light`).
7. Verify `Local Light ON -> Simulator ACK -> [SYNC] actuator-01 light=ON confirmed -> CoreIOT lightState=ON`. Repeat OFF and CoreIOT -> Local.

## Quick tests
```powershell
.\.venv\Scripts\python.exe -m pytest -q
```
Expected: 6 tests passing (the actual CoreIOT broker is not accessed by these local tests).

## Startup commands
Use your existing three-window launcher **after setting environment variables in its parent PowerShell**. Stop Simulator window for real ESP32 test. Ensure your real ESP32 adapter polls `/api/device/commands?device_id=actuator-01` and ACKs via `/api/device/commands/{id}/ack`, because CoreIOT's `applied` result must follow real execution.
