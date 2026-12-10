from pathlib import Path
from tempfile import TemporaryDirectory
from fastapi.testclient import TestClient
from gateway import main

HEADERS = {'X-Device-Key': 'dev-local-key'}

def send(client, t, h):
    return client.post('/api/telemetry', headers=HEADERS,
                       json={'device_id': 'sensor-01', 'temperature': t, 'humidity': h})

def test_exact_teammate_boundaries():
    cases = [
        (29.99, 45, 'NORMAL'), (30, 45, 'WARNING'),
        (39.99, 45, 'WARNING'), (40, 45, 'DANGER'),
        (25, 29.99, 'WARNING'), (25, 30, 'NORMAL'),
        (25, 59.99, 'NORMAL'), (25, 60, 'WARNING'),
        (25, 69.99, 'WARNING'), (25, 70, 'DANGER'),
        (40, 25, 'DANGER'),
    ]
    for t, h, expected in cases:
        assert main.classify_room(t, h) == expected, (t,h,expected)


def test_latest_history_events_and_escalation():
    old_db = main.DB_FILE
    try:
        with TemporaryDirectory() as folder:
            main.DB_FILE = Path(folder) / 'events.db'
            with TestClient(main.app) as client:
                assert send(client, 25, 50).json()['status'] == 'NORMAL'
                assert send(client, 32, 65).json()['status'] == 'WARNING'
                response = client.get('/api/events').json()
                assert response['active_count'] == 2
                assert all(x['severity'] == 'WARNING' for x in response['events'])
                assert send(client, 42, 75).json()['status'] == 'DANGER'
                response = client.get('/api/events').json()
                assert response['active_count'] == 2
                assert len(response['events']) == 2
                assert all(x['severity'] == 'DANGER' for x in response['events'])
                row = client.get('/api/telemetry/latest').json()['devices'][0]
                assert (row['status'], row['temperature_status'], row['humidity_status']) == ('DANGER','DANGER','DANGER')
                assert client.get('/api/telemetry/history').json()['samples'][-1]['status'] == 'DANGER'
                assert send(client, 25, 50).json()['status'] == 'NORMAL'
                assert client.get('/api/events').json()['active_count'] == 0
                assert all(x['status'] == 'resolved' for x in client.get('/api/events').json()['events'])
    finally:
        main.DB_FILE = old_db
