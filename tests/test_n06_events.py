from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient
from gateway import main

HEADERS = {'X-Device-Key': 'dev-local-key'}


def send(client, temperature, humidity):
    return client.post('/api/telemetry', headers=HEADERS, json={
        'device_id': 'sensor-01', 'temperature': temperature, 'humidity': humidity})


def test_n06_detect_deduplicate_resolve_and_recur():
    previous = main.DB_FILE
    try:
        with TemporaryDirectory() as folder:
            main.DB_FILE = Path(folder) / 'test.db'
            with TestClient(main.app) as client:
                assert client.get('/api/events').json()['events'] == []
                assert send(client, 29, 50).status_code == 200
                assert client.get('/api/events').json()['events'] == []
                assert send(client, 32, 75).status_code == 200
                result = client.get('/api/events').json()
                assert result['active_count'] == 2
                assert {e['event_type'] for e in result['events']} == {'high_temperature', 'high_humidity'}
                assert send(client, 33, 80).status_code == 200
                assert len(client.get('/api/events').json()['events']) == 2
                # Margins prevent flapping near the boundary.
                assert send(client, 29.5, 68).status_code == 200
                assert client.get('/api/events').json()['active_count'] == 2
                assert send(client, 28, 60).status_code == 200
                assert client.get('/api/events').json()['active_count'] == 0
                assert all(e['resolved_at'] is not None for e in client.get('/api/events').json()['events'])
                assert send(client, 32, 50).status_code == 200
                result = client.get('/api/events').json()
                assert result['active_count'] == 1
                assert len(result['events']) == 3
                assert len(client.get('/api/events?status=resolved').json()['events']) == 2
                # Persistence, not merely browser/local state.
            with TestClient(main.app) as client:
                assert len(client.get('/api/events').json()['events']) == 3
    finally:
        main.DB_FILE = previous


def test_n06_low_humidity_and_auth():
    previous = main.DB_FILE
    try:
        with TemporaryDirectory() as folder:
            main.DB_FILE = Path(folder) / 'test.db'
            with TestClient(main.app) as client:
                assert client.post('/api/telemetry', json={
                    'device_id':'sensor-01','temperature':26,'humidity':20}).status_code == 401
                assert send(client, 26, 20).status_code == 200
                assert client.get('/api/events').json()['events'][0]['event_type'] == 'low_humidity'
                assert send(client, 26, 35).status_code == 200
                assert client.get('/api/events').json()['active_count'] == 0
    finally:
        main.DB_FILE = previous
