"""Offline device simulator: POST sensor readings and execute queued commands."""
import argparse
import json
import random
import time
from urllib.request import Request, urlopen


def request(base, path, data=None, key='dev-local-key'):
    payload = json.dumps(data).encode() if data is not None else None
    req = Request(base+path, data=payload, headers={'Content-Type':'application/json','X-Device-Key':key}, method='POST' if data is not None else 'GET')
    with urlopen(req, timeout=4) as r:
        return json.loads(r.read())


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--url',default='http://127.0.0.1:8000')
    p.add_argument('--key',default='dev-local-key')
    p.add_argument('--interval',type=float,default=2)
    args=p.parse_args()
    light='OFF'
    print('Simulator active. Ctrl+C to stop.')
    try:
        while True:
            t=round(29+random.uniform(-1.0,3.5),2)
            h=round(52+random.uniform(-4.0,6.0),2)
            try:
                request(args.url,'/api/telemetry',{'device_id':'sensor-01','temperature':t,'humidity':h},args.key)
                commands=request(args.url,'/api/device/commands?device_id=actuator-01',key=args.key)['commands']
                for command in commands:
                    if command['actuator']=='light':light=command['state']
                    request(args.url,f"/api/device/commands/{command['id']}/ack",{'status':'applied'},args.key)
                    print(f"ACK {command['id'][:8]} {command['actuator']}={command['state']}")
                print(f'TEMP={t:.2f} HUM={h:.2f} LIGHT={light}')
            except Exception as e:
                print('Gateway unavailable:',e)
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print('Simulator stopped')


if __name__=='__main__':main()
