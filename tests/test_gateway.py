import os
import tempfile

from fastapi.testclient import TestClient
from gateway import main


def test_telemetry_commands_and_ack():
    with tempfile.TemporaryDirectory() as folder:
        main.DB_FILE = __import__('pathlib').Path(folder) / 'test.db'
        with TestClient(main.app) as client:
            assert client.get('/api/health').json()['coreiot_sync']=='bridge-supported'
            assert client.post('/api/telemetry', json={'device_id':'sensor-01','temperature':29,'humidity':50}).status_code == 401
            r=client.post('/api/telemetry',headers={'X-Device-Key':'dev-local-key'},json={'device_id':'sensor-01','temperature':29,'humidity':50})
            assert r.status_code == 200
            assert client.get('/api/telemetry/latest').json()['devices'][0]['temperature']==29
            c=client.post('/api/commands',json={'device_id':'actuator-01','actuator':'light','state':'ON'})
            assert c.status_code==200
            command_id=c.json()['command_id']
            pending=client.get('/api/device/commands?device_id=actuator-01',headers={'X-Device-Key':'dev-local-key'}).json()['commands']
            assert pending[0]['id']==command_id
            assert client.post(f'/api/device/commands/{command_id}/ack',headers={'X-Device-Key':'dev-local-key'},json={'status':'applied'}).status_code==200
            assert client.get('/api/commands').json()['commands'][0]['status']=='applied'
            assert client.get('/').status_code==200


def test_fan_rejected_and_light_state_only_after_ack():
    with tempfile.TemporaryDirectory() as folder:
        main.DB_FILE = __import__('pathlib').Path(folder) / 'test.db'
        with TestClient(main.app) as client:
            assert client.post('/api/commands', json={
                'device_id':'actuator-01','actuator':'fan','state':'ON'}).status_code == 422
            assert client.get('/api/actuators/light').json()['confirmed'] is False
            r = client.post('/api/commands',json={
                'device_id':'actuator-01','actuator':'light','state':'ON'})
            cid = r.json()['command_id']
            assert client.get('/api/actuators/light').json()['confirmed'] is False
            assert client.post(f'/api/device/commands/{cid}/ack',
                headers={'X-Device-Key':'dev-local-key'},json={'status':'failed'}).status_code == 200
            assert client.get('/api/actuators/light').json()['confirmed'] is False
            r = client.post('/api/commands',json={
                'device_id':'actuator-01','actuator':'light','state':'OFF'})
            cid = r.json()['command_id']
            assert client.post(f'/api/device/commands/{cid}/ack',
                headers={'X-Device-Key':'dev-local-key'},json={'status':'applied'}).status_code == 200
            state = client.get('/api/actuators/light').json()
            assert state['confirmed'] and state['state'] == 'OFF'
            assert state['command_id'] == cid
