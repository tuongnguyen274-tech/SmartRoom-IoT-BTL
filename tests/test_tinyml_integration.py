from pathlib import Path
from tempfile import TemporaryDirectory
from fastapi.testclient import TestClient
from gateway import main


def test_tinyml_label_is_independent_of_gateway_thresholds():
    previous=main.DB_FILE
    try:
        with TemporaryDirectory() as path:
            main.DB_FILE=Path(path)/'device.db'
            with TestClient(main.app) as client:
                h={'X-Device-Key':'dev-local-key'}
                r=client.post('/api/telemetry',headers=h,json={
                    'device_id':'sensor-01','temperature':28,'humidity':52,'tinyml_label':'WARNING'})
                assert r.status_code==200
                d=client.get('/api/telemetry/latest').json()['devices'][0]
                assert d['status']=='NORMAL'
                assert d['tinyml_label']=='WARNING'
                assert client.get('/api/telemetry/history').json()['samples'][0]['tinyml_label']=='WARNING'
                # Old simulator payload remains compatible.
                r=client.post('/api/telemetry',headers=h,json={
                    'device_id':'sensor-01','temperature':27,'humidity':50})
                assert r.status_code==200
                assert client.get('/api/telemetry/latest').json()['devices'][0]['tinyml_label'] is None
                assert client.post('/api/telemetry',headers=h,json={
                    'device_id':'sensor-01','temperature':28,'humidity':50,'tinyml_label':'INVALID'}).status_code==422
    finally:
        main.DB_FILE=previous
