"""Continuous CoreIOT sensor/light state synchronization and light-only RPC."""
import argparse
import json
import os
import queue
import threading
import time
import uuid
from urllib.error import URLError, HTTPError
from urllib.request import Request, urlopen

import paho.mqtt.client as mqtt

CONNECT_TOPIC = 'v1/gateway/connect'
TELEMETRY_TOPIC = 'v1/gateway/telemetry'
RPC_TOPIC = 'v1/gateway/rpc'


def api_request(base, path, body=None, bridge_key=None):
    headers = {'Content-Type': 'application/json'}
    if bridge_key:
        headers['X-Bridge-Key'] = bridge_key
    data = json.dumps(body).encode() if body is not None else None
    req = Request(base.rstrip('/') + path, data=data, headers=headers,
                  method='POST' if data is not None else 'GET')
    with urlopen(req, timeout=5) as response:
        return json.load(response)


def publish_confirmed(client, topic, payload):
    info = client.publish(topic, json.dumps(payload), qos=1)
    if info.rc != mqtt.MQTT_ERR_SUCCESS:
        raise RuntimeError(f'Publish error on {topic}: {info.rc}')
    info.wait_for_publish(timeout=10)
    if not info.is_published():
        raise RuntimeError(f'No QoS 1 acknowledgement on {topic}')


def parse_rpc(payload):
    """Accept only the documented gateway RPC command for actuator-01."""
    if not isinstance(payload, dict) or payload.get('device') != 'actuator-01':
        return None
    data = payload.get('data')
    if not isinstance(data, dict) or 'method' not in data or 'id' not in data:
        return None
    request_id = data['id']
    if not isinstance(request_id, (int, str)) or isinstance(request_id, bool):
        return None
    method = data['method']
    params = data.get('params')
    if method != 'setLight':
        return request_id, None, None, 'unsupported_method'
    actuator = 'light'
    state = params.get('state') if isinstance(params, dict) else params
    if isinstance(state, bool):
        state = 'ON' if state else 'OFF'
    if isinstance(state, str):
        state = state.upper()
    if state not in ('ON', 'OFF'):
        return request_id, None, None, 'invalid_state'
    return request_id, actuator, state, None


def light_telemetry_payload(light):
    """Return telemetry only when the local device confirmed execution."""
    if not light.get('confirmed') or light.get('state') not in ('ON', 'OFF'):
        return None
    return {'actuator-01': [{'ts': int(light['updated_at']), 'values': {
        'lightState': light['state'],
        'light': light['state'] == 'ON',
        'lightCommandId': light['command_id'],
    }}]}


def run():
    p = argparse.ArgumentParser()
    p.add_argument('--local-url', default='http://127.0.0.1:8000')
    p.add_argument('--watch', action='store_true')
    p.add_argument('--interval', type=float, default=5)
    p.add_argument('--rpc', action='store_true', help='Subscribe to Gateway RPC and control actuator-01')
    p.add_argument('--rpc-timeout', type=float, default=15)
    args = p.parse_args()
    if args.interval < 1 or args.rpc_timeout < 2:
        p.error('interval must be >=1 and rpc-timeout must be >=2 seconds')
    if args.rpc and not args.watch:
        p.error('--rpc requires --watch')
    token = os.getenv('COREIOT_TOKEN', '').strip()
    bridge_key = os.getenv('SMARTROOM_BRIDGE_KEY', '').strip()
    if not token:
        raise SystemExit('COREIOT_TOKEN is not set in this terminal')
    if args.rpc and not bridge_key:
        raise SystemExit('SMARTROOM_BRIDGE_KEY is not set in this terminal AND the local API terminal')
    host = os.getenv('COREIOT_HOST', 'app.coreiot.io')
    port = int(os.getenv('COREIOT_PORT', '1883'))
    tls = os.getenv('COREIOT_TLS', '0') == '1'
    if not tls:
        print('[SECURITY] MQTT port 1883 is not encrypted; prefer TLS if supported.', flush=True)

    online = threading.Event()
    state_lock = threading.Lock()
    state = {'generation': 0, 'reject': None}
    rpc_queue = queue.Queue(maxsize=50)
    stop = threading.Event()
    last_sent = {}
    last_light_command_id = None
    registered = set()

    def on_connect(client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            with state_lock:
                state['reject'] = str(reason_code)
            online.clear()
            print(f'[MQTT] Rejected: {reason_code}', flush=True)
            return
        if args.rpc:
            result, _mid = client.subscribe(RPC_TOPIC, qos=1)
            if result != mqtt.MQTT_ERR_SUCCESS:
                print(f'[RPC] Subscribe failed: {result}', flush=True)
        with state_lock:
            state['generation'] += 1
            state['reject'] = None
        online.set()
        print(f'[MQTT] Connected to {host}:{port}', flush=True)

    def on_disconnect(client, userdata, flags, reason_code, properties):
        online.clear()
        print(f'[MQTT] Disconnected: {reason_code}', flush=True)

    def on_message(client, userdata, message):
        if message.topic != RPC_TOPIC:
            return
        try:
            payload = json.loads(message.payload.decode('utf-8'))
            parsed = parse_rpc(payload)
            if parsed is None:
                return  # ignore our own RPC replies and messages for other devices
            rpc_queue.put_nowait(parsed)
        except (ValueError, UnicodeError) as exc:
            print(f'[RPC] Invalid JSON: {exc}', flush=True)
        except queue.Full:
            print('[RPC] Command queue full: request not accepted', flush=True)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                         client_id='smartroom-step4-' + uuid.uuid4().hex[:10])
    client.username_pw_set(token)
    if tls:
        client.tls_set()
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message
    client.reconnect_delay_set(2, 30)

    def reply(request_id, success, status, detail=None):
        data = {'success': bool(success), 'status': status}
        if detail:
            data['detail'] = detail
        body = {'device': 'actuator-01', 'id': request_id, 'data': data}
        if online.is_set():
            try:
                publish_confirmed(client, RPC_TOPIC, body)
                print(f'[RPC] Reply id={request_id} {status}', flush=True)
            except RuntimeError as exc:
                print(f'[RPC] Reply failed: {exc}', flush=True)
        else:
            print(f'[RPC] Offline, unable to reply to id={request_id}', flush=True)

    def rpc_worker():
        while not stop.is_set():
            try:
                request_id, actuator, desired, error = rpc_queue.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                if error:
                    reply(request_id, False, 'rejected', error)
                    continue
                cmd = api_request(args.local_url, '/api/bridge/commands',
                                  {'device_id': 'actuator-01', 'actuator': actuator, 'state': desired}, bridge_key)
                command_id = cmd['command_id']
                print(f'[RPC] id={request_id} queued {actuator}={desired} local={command_id[:8]}', flush=True)
                deadline = time.monotonic() + args.rpc_timeout
                while time.monotonic() < deadline and not stop.is_set():
                    result = api_request(args.local_url, '/api/bridge/commands/' + command_id,
                                         bridge_key=bridge_key)
                    if result['status'] in ('applied', 'failed'):
                        success = result['status'] == 'applied'
                        reply(request_id, success, result['status'])
                        break
                    time.sleep(0.4)
                else:
                    reply(request_id, False, 'timeout', 'Device did not acknowledge in time')
            except (OSError, URLError, HTTPError, KeyError, ValueError) as exc:
                reply(request_id, False, 'error', str(exc)[:120])
            finally:
                rpc_queue.task_done()

    worker = None
    print(f'[MQTT] Connecting to {host}:{port} ...', flush=True)
    try:
        client.connect(host, port, keepalive=30)
        client.loop_start()
        if args.rpc:
            worker = threading.Thread(target=rpc_worker, daemon=True)
            worker.start()
        print('[MODE] ' + ('Continuous' if args.watch else 'One-shot') +
              (' + RPC control' if args.rpc else ' telemetry'), flush=True)
        generation_seen = -1
        while True:
            if not online.wait(10):
                with state_lock:
                    rejected = state['reject']
                if rejected:
                    raise RuntimeError('MQTT rejected: ' + rejected)
                print('[WAIT] MQTT disconnected; reconnecting...', flush=True)
                if not args.watch:
                    raise RuntimeError('MQTT not connected')
                continue
            try:
                with state_lock:
                    generation = state['generation']
                if generation != generation_seen:
                    registered.clear()
                    last_sent.clear()  # resend current telemetry after MQTT reconnection
                    last_light_command_id = None  # resync confirmed light state after reconnection
                    generation_seen = generation
                devices = api_request(args.local_url, '/api/telemetry/latest').get('devices', [])
                names = {str(row['device_id']) for row in devices}
                if args.rpc:
                    names.add('actuator-01')
                for name in sorted(names):
                    if name not in registered:
                        publish_confirmed(client, CONNECT_TOPIC, {'device': name})
                        registered.add(name)
                        print(f'[SYNC] Registered {name}', flush=True)
                for row in devices:
                    device = str(row['device_id'])
                    timestamp = int(row['received_at'])
                    if last_sent.get(device) == timestamp:
                        continue
                    publish_confirmed(client, TELEMETRY_TOPIC,
                                      {device: [{'ts': timestamp, 'values':
                                                 {'temperature': row['temperature'], 'humidity': row['humidity'],
                                                  'roomStatus': row['status'],
                                                  'temperatureStatus': row['temperature_status'],
                                                  'humidityStatus': row['humidity_status'],
                                                  **({'tinymlLabel': row['tinyml_label']} if row.get('tinyml_label') else {})}}]})
                    last_sent[device] = timestamp
                    print(f'[SYNC] {device} temp={row["temperature"]} hum={row["humidity"]}', flush=True)
                # Both locally initiated and cloud-initiated commands reach the same
                # local ACK path. Publish only the last confirmed applied state.
                # The light telemetry is attached to actuator-01 for CoreIOT widgets.
                if args.rpc:
                    light = api_request(args.local_url, '/api/bridge/actuators/light',
                                        bridge_key=bridge_key)
                    if light.get('confirmed') and light['command_id'] != last_light_command_id:
                        publish_confirmed(client, TELEMETRY_TOPIC, light_telemetry_payload(light))
                        last_light_command_id = light['command_id']
                        print(f'[SYNC] actuator-01 light={light["state"]} confirmed', flush=True)
            except (OSError, URLError, RuntimeError, ValueError, KeyError) as exc:
                print(f'[RETRY] {type(exc).__name__}: {exc}', flush=True)
                if not args.watch:
                    raise
            if not args.watch:
                print('[DONE] One-shot gateway telemetry transmitted.', flush=True)
                break
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print('\n[STOP] Bridge stopped', flush=True)
    finally:
        stop.set()
        client.disconnect()
        client.loop_stop()
        if worker:
            worker.join(timeout=2)


if __name__ == '__main__':
    run()
