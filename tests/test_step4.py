import importlib.util
import os
import tempfile
from pathlib import Path
from fastapi.testclient import TestClient
from gateway import main

spec = importlib.util.spec_from_file_location('bridge_under_test', Path(__file__).resolve().parents[1] / 'gateway' / 'coreiot_bridge.py')
bridge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)


def test_rpc_parser():
    assert bridge.parse_rpc({'device':'actuator-01','data':{'id':7,'method':'setFan','params':{'state':'ON'}}})[-1] == 'unsupported_method'
    assert bridge.parse_rpc({'device':'actuator-01','data':{'id':8,'method':'setLight','params':False}}) == (8,'light','OFF',None)
    assert bridge.parse_rpc({'device':'actuator-01','id':8,'data':{'success':True}}) is None
    assert bridge.parse_rpc({'device':'sensor-01','data':{'id':1,'method':'setLight','params':'ON'}}) is None
    assert bridge.parse_rpc({'device':'actuator-01','data':{'id':9,'method':'reboot','params':{}}})[-1] == 'unsupported_method'


def test_bridge_protected_endpoint():
    old = main.DB_FILE
    oldkey = os.environ.get('SMARTROOM_BRIDGE_KEY')
    with tempfile.TemporaryDirectory() as folder:
        main.DB_FILE = Path(folder) / 'test.db'
        os.environ['SMARTROOM_BRIDGE_KEY'] = 'unit-test-secret'
        try:
            with TestClient(main.app) as client:
                body = {'device_id':'actuator-01','actuator':'light','state':'ON'}
                assert client.post('/api/bridge/commands',json=body).status_code == 401
                resp = client.post('/api/bridge/commands',json=body,headers={'X-Bridge-Key':'unit-test-secret'})
                assert resp.status_code == 200
                key = resp.json()['command_id']
                assert client.get(f'/api/bridge/commands/{key}',headers={'X-Bridge-Key':'unit-test-secret'}).json()['status'] == 'pending'
                assert client.post(f'/api/device/commands/{key}/ack',json={'status':'applied'},headers={'X-Device-Key':'dev-local-key'}).status_code == 200
                assert client.get(f'/api/bridge/commands/{key}',headers={'X-Bridge-Key':'unit-test-secret'}).json()['status'] == 'applied'
        finally:
            main.DB_FILE = old
            if oldkey is None:
                os.environ.pop('SMARTROOM_BRIDGE_KEY', None)
            else:
                os.environ['SMARTROOM_BRIDGE_KEY'] = oldkey


def test_bridge_light_state_requires_key():
    old = main.DB_FILE
    oldkey = os.environ.get('SMARTROOM_BRIDGE_KEY')
    with tempfile.TemporaryDirectory() as folder:
        main.DB_FILE = Path(folder) / 'test.db'
        os.environ['SMARTROOM_BRIDGE_KEY'] = 'another-secret'
        try:
            with TestClient(main.app) as client:
                assert client.get('/api/bridge/actuators/light').status_code == 401
                result = client.get('/api/bridge/actuators/light',
                    headers={'X-Bridge-Key':'another-secret'})
                assert result.status_code == 200
                assert result.json()['confirmed'] is False
        finally:
            main.DB_FILE = old
            if oldkey is None:
                os.environ.pop('SMARTROOM_BRIDGE_KEY', None)
            else:
                os.environ['SMARTROOM_BRIDGE_KEY'] = oldkey


def test_light_telemetry_only_confirmed():
    assert bridge.light_telemetry_payload({'confirmed': False, 'state': None}) is None
    payload = bridge.light_telemetry_payload({
        'confirmed': True, 'state':'ON', 'updated_at':1234, 'command_id':'cmd1'})
    assert payload == {'actuator-01':[{'ts':1234,'values':{
        'lightState':'ON','light':True,'lightCommandId':'cmd1'}}]}
