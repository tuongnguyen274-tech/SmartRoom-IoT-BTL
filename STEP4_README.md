# Updated T15 light-only bidirectional synchronization

See `README.md` for start commands and `CHANGELOG_T15_LIGHT_ONLY.md` for exact replace/copy instructions.

**Local -> Cloud**: `Light ON/OFF` -> local queue -> simulator/physical device -> ACK -> local confirmed state -> bridge publishes `lightState` / `light` telemetry to `actuator-01` on CoreIOT.

**Cloud -> Local**: CoreIOT `actuator-01` RPC `setLight {"state":"ON"}` or `{"state":"OFF"}` -> bridge -> local queue -> device ACK -> CoreIOT RPC reply. `setFan` returns unsupported_method.

Update CoreIOT dashboards by deleting old Fan widgets and binding a status indicator to `actuator-01` latest telemetry `lightState` (or `light`). Cloud widget updates can lag up to the bridge interval and the state may be historical if no hardware readback after restart.

Run `.\.venv\Scripts\python.exe -m pytest -q` and then complete live device/Cloud checks. No database replacement is necessary.
