"""Local Smart Room gateway with light-only commands and CoreIOT bridge state feed."""
from __future__ import annotations

import os
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent
DB_FILE = Path(os.environ.get('SMARTROOM_DB', str(ROOT.parent / 'smartroom.db')))
DEVICE_KEY = os.environ.get('SMARTROOM_DEVICE_KEY', 'dev-local-key')
app = FastAPI(title='Smart Room Local Gateway', version='0.1.0')
_lock = threading.RLock()

# N06 / teammate's synthetic training labels (tinyml_training/generate_dataset.py).
# These are deterministic threshold labels, not TinyML model inference.
TEMP_WARNING = 30.0
TEMP_DANGER = 40.0
HUMIDITY_DRY = 30.0
HUMIDITY_WARNING = 60.0
HUMIDITY_DANGER = 70.0


def classify_room(temperature: float, humidity: float) -> str:
    """Match teammate's training-data classifier; priority DANGER > WARNING > NORMAL."""
    if temperature >= TEMP_DANGER or humidity >= HUMIDITY_DANGER:
        return 'DANGER'
    if (temperature >= TEMP_WARNING or humidity < HUMIDITY_DRY
            or humidity >= HUMIDITY_WARNING):
        return 'WARNING'
    return 'NORMAL'


def classify_temperature(temperature: float) -> str:
    if temperature >= TEMP_DANGER:
        return 'DANGER'
    if temperature >= TEMP_WARNING:
        return 'WARNING'
    return 'NORMAL'


def classify_humidity(humidity: float) -> str:
    if humidity >= HUMIDITY_DANGER:
        return 'DANGER'
    if humidity < HUMIDITY_DRY or humidity >= HUMIDITY_WARNING:
        return 'WARNING'
    return 'NORMAL'


def enriched_telemetry(row: sqlite3.Row) -> dict:
    result = dict(row)
    result['status'] = classify_room(result['temperature'], result['humidity'])
    result['temperature_status'] = classify_temperature(result['temperature'])
    result['humidity_status'] = classify_humidity(result['humidity'])
    return result



@contextmanager
def db():
    DB_FILE.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_FILE, timeout=10)
    con.row_factory = sqlite3.Row
    try:
        yield con
    finally:
        con.close()


def init_database():
    with _lock, db() as con:
        con.executescript('''
            CREATE TABLE IF NOT EXISTS telemetry (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id TEXT NOT NULL,
                temperature REAL NOT NULL,
                humidity REAL NOT NULL,
                received_at INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                severity TEXT NOT NULL,
                description TEXT NOT NULL,
                trigger_value REAL NOT NULL,
                threshold REAL NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('active','resolved')),
                started_at INTEGER NOT NULL,
                last_seen_at INTEGER NOT NULL,
                resolved_at INTEGER
            );
            CREATE UNIQUE INDEX IF NOT EXISTS idx_events_one_active
                ON events(device_id, event_type) WHERE status='active';
            CREATE TABLE IF NOT EXISTS commands (
                id TEXT PRIMARY KEY,
                device_id TEXT NOT NULL,
                actuator TEXT NOT NULL,
                state TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL
            );
        ''')
        # Backward-compatible migration for databases created by the older Gateway.
        columns = {r['name'] for r in con.execute('PRAGMA table_info(telemetry)')}
        if 'tinyml_label' not in columns:
            con.execute('ALTER TABLE telemetry ADD COLUMN tinyml_label TEXT')
        con.commit()


@app.on_event('startup')
def startup():
    init_database()


class Telemetry(BaseModel):
    device_id: str = Field(min_length=1, max_length=64, pattern=r'^[a-zA-Z0-9_-]+$')
    temperature: float = Field(ge=-40, le=100)
    humidity: float = Field(ge=0, le=100)
    # Inference performed by the ESP32, not recomputed by this Gateway.
    tinyml_label: Literal['NORMAL', 'WARNING', 'DANGER'] | None = None


class CommandRequest(BaseModel):
    device_id: str = Field(min_length=1, max_length=64, pattern=r'^[a-zA-Z0-9_-]+$')
    actuator: Literal['light']
    state: Literal['ON', 'OFF']


class AckRequest(BaseModel):
    status: Literal['applied', 'failed']


def device_auth(x_device_key: str | None = Header(default=None)):
    if x_device_key != DEVICE_KEY:
        raise HTTPException(status_code=401, detail='Invalid device key')


@app.get('/')
def dashboard():
    return FileResponse(ROOT / 'static' / 'index.html')


@app.get('/api/health')
def health():
    return {'status': 'ok', 'mode': 'local-gateway', 'coreiot_sync': 'bridge-supported'}


def evaluate_events(con: sqlite3.Connection, data: Telemetry, now: int) -> None:
    # Store per-cause incidents; update severity at DANGER and resolve on recovery.
    rules = (
        ('high_temperature', data.temperature, TEMP_WARNING,
         data.temperature >= TEMP_WARNING, data.temperature < TEMP_WARNING,
         'High temperature', classify_temperature(data.temperature)),
        ('high_humidity', data.humidity, HUMIDITY_WARNING,
         data.humidity >= HUMIDITY_WARNING, data.humidity < HUMIDITY_WARNING,
         'High humidity', classify_humidity(data.humidity)),
        ('low_humidity', data.humidity, HUMIDITY_DRY,
         data.humidity < HUMIDITY_DRY, data.humidity >= HUMIDITY_DRY,
         'Low humidity', 'WARNING'),
    )
    for event_type, value, threshold, triggered, recovered, description, severity in rules:
        current = con.execute('''SELECT id,severity FROM events
            WHERE device_id=? AND event_type=? AND status='active' ''',
            (data.device_id, event_type)).fetchone()
        if triggered:
            if current:
                # Avoid duplicate events; preserve the highest reached severity.
                max_severity = 'DANGER' if 'DANGER' in (current['severity'].upper(), severity) else 'WARNING'
                con.execute('UPDATE events SET last_seen_at=?, severity=? WHERE id=?',
                            (now, max_severity, current['id']))
            else:
                con.execute('''INSERT INTO events
                    (device_id,event_type,severity,description,trigger_value,threshold,
                     status,started_at,last_seen_at,resolved_at)
                    VALUES (?,?,?,?,?,?,'active',?,?,NULL)''',
                    (data.device_id, event_type, severity, description, value, threshold, now, now))
        elif current and recovered:
            con.execute('''UPDATE events SET status='resolved', resolved_at=?, last_seen_at=?
                WHERE id=?''', (now, now, current['id']))


@app.get('/api/events')
def list_events(device_id: str | None = None, status: Literal['active', 'resolved'] | None = None,
                limit: int = 100):
    limit = max(1, min(limit, 500))
    query = 'SELECT * FROM events WHERE 1=1'
    args: list = []
    if device_id:
        query += ' AND device_id=?'
        args.append(device_id)
    if status:
        query += ' AND status=?'
        args.append(status)
    query += ' ORDER BY started_at DESC, id DESC LIMIT ?'
    args.append(limit)
    with _lock, db() as con:
        rows = con.execute(query, args).fetchall()
        active_count = con.execute("SELECT COUNT(*) FROM events WHERE status='active'").fetchone()[0]
    return {'events': [dict(r) for r in rows], 'active_count': active_count}


@app.post('/api/telemetry', dependencies=[Depends(device_auth)])
def ingest(payload: Telemetry):
    received_at = int(time.time() * 1000)
    with _lock, db() as con:
        con.execute('INSERT INTO telemetry(device_id,temperature,humidity,received_at,tinyml_label) VALUES(?,?,?,?,?)',
                    (payload.device_id, payload.temperature, payload.humidity, received_at, payload.tinyml_label))
        evaluate_events(con, payload, received_at)
        con.commit()
    return {'saved': True, 'received_at': received_at, 'status': classify_room(payload.temperature, payload.humidity), 'tinyml_label': payload.tinyml_label}


@app.get('/api/telemetry/latest')
def latest():
    with _lock, db() as con:
        rows = con.execute('''SELECT t.device_id, t.temperature, t.humidity, t.received_at, t.tinyml_label FROM telemetry t
            JOIN (SELECT device_id, MAX(id) AS newest FROM telemetry GROUP BY device_id) s
            ON t.device_id=s.device_id AND t.id=s.newest ORDER BY t.device_id''').fetchall()
    return {'devices': [enriched_telemetry(r) for r in rows]}


@app.get('/api/telemetry/history')
def history(device_id: str = 'sensor-01', limit: int = 30):
    limit = max(1, min(limit, 500))
    with _lock, db() as con:
        rows = con.execute('''SELECT device_id,temperature,humidity,received_at,tinyml_label FROM telemetry
            WHERE device_id=? ORDER BY id DESC LIMIT ?''', (device_id,limit)).fetchall()
    return {'samples': list(reversed([enriched_telemetry(r) for r in rows]))}


@app.post('/api/commands')
def enqueue(cmd: CommandRequest):
    command_id = uuid.uuid4().hex
    now = int(time.time() * 1000)
    with _lock, db() as con:
        con.execute('INSERT INTO commands VALUES(?,?,?,?,?,?,?)',
                    (command_id, cmd.device_id, cmd.actuator, cmd.state, 'pending',now,now))
        con.commit()
    return {'command_id': command_id, 'status': 'pending'}


@app.get('/api/commands')
def commands(device_id: str | None = None, limit: int = 30):
    limit = max(1,min(limit,100))
    with _lock, db() as con:
        if device_id:
            rows = con.execute('SELECT * FROM commands WHERE device_id=? ORDER BY created_at DESC LIMIT ?', (device_id,limit)).fetchall()
        else:
            rows = con.execute('SELECT * FROM commands ORDER BY created_at DESC LIMIT ?', (limit,)).fetchall()
    return {'commands': [dict(r) for r in rows]}


@app.get('/api/actuators/light')
def light_state():
    """Last acknowledged light action (never a merely queued command)."""
    with _lock, db() as con:
        row = con.execute("""SELECT id, device_id, state, status, updated_at
            FROM commands WHERE device_id='actuator-01' AND actuator='light' AND status='applied'
            ORDER BY updated_at DESC, rowid DESC LIMIT 1""").fetchone()
    return {'device_id': 'actuator-01', 'actuator': 'light',
            'confirmed': bool(row), 'state': row['state'] if row else None,
            'command_id': row['id'] if row else None,
            'updated_at': row['updated_at'] if row else None}


@app.get('/api/device/commands', dependencies=[Depends(device_auth)])
def pending(device_id: str):
    with _lock, db() as con:
        rows = con.execute('SELECT id,actuator,state FROM commands WHERE device_id=? AND status=? AND actuator=? ORDER BY created_at', (device_id,'pending','light')).fetchall()
    return {'commands': [dict(r) for r in rows]}


@app.post('/api/device/commands/{command_id}/ack', dependencies=[Depends(device_auth)])
def ack(command_id: str, payload: AckRequest):
    now = int(time.time()*1000)
    with _lock, db() as con:
        result = con.execute('UPDATE commands SET status=?,updated_at=? WHERE id=? AND status=?',
                             (payload.status,now,command_id,'pending'))
        con.commit()
    if result.rowcount != 1:
        raise HTTPException(status_code=404, detail='Pending command not found')
    return {'ok':True,'status':payload.status}

# Step 4: bridge-only command endpoints. Keep the existing dashboard API unchanged.
import secrets


def bridge_auth(x_bridge_key: str | None = Header(default=None)):
    expected = os.environ.get('SMARTROOM_BRIDGE_KEY', '')
    if not expected or not x_bridge_key or not secrets.compare_digest(x_bridge_key, expected):
        raise HTTPException(status_code=401, detail='Invalid bridge key')


@app.post('/api/bridge/commands', dependencies=[Depends(bridge_auth)])
def bridge_enqueue(cmd: CommandRequest):
    if cmd.device_id != 'actuator-01':
        raise HTTPException(status_code=400, detail='Only actuator-01 is supported')
    return enqueue(cmd)


@app.get('/api/bridge/actuators/light', dependencies=[Depends(bridge_auth)])
def bridge_light_state():
    return light_state()


@app.get('/api/bridge/commands/{command_id}', dependencies=[Depends(bridge_auth)])
def bridge_command_status(command_id: str):
    with _lock, db() as con:
        row = con.execute('SELECT id,device_id,actuator,state,status FROM commands WHERE id=?',
                          (command_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail='Command not found')
    return dict(row)
