"""Fake IOC (vehicle microcontroller) for the CRF1100 TFT firmware running in an emulator.

signal_service connects to this server over TCP and exchanges JSON objects
of the form {"id": "<SIGNAL>", "value": <number>}.

Usage: python3 fake_ioc.py [signals.txt] [--port 1142] [--demo]
  signals.txt: list of signal names (one per line), all start at 0
  values.json (next to this script, optional): {"SIGNAL": value, ...} overrides,
               re-read every 0.1 s so you can change values live
  UDP 127.0.0.1:<port+1>: send 'SIGNAL VALUE' lines to push a value at once
               (used by keys.py for the handlebar switches)
  --demo:      animate speed / rpm / gear
"""
import json, os, socket, sys, threading, time, math

HERE = os.path.dirname(os.path.abspath(__file__))
args = [a for a in sys.argv[1:] if not a.startswith('--')]
PORT = int(sys.argv[sys.argv.index('--port') + 1]) if '--port' in sys.argv else 1142
DEMO = '--demo' in sys.argv
if '--port' in sys.argv:
    args.remove(str(PORT))

names = []
if args:
    names = [l.strip() for l in open(args[0]) if l.strip()]
values = {n: 0 for n in names}
VALUES_FILE = os.path.join(HERE, 'values.json')


def load_overrides():
    try:
        return json.load(open(VALUES_FILE))
    except Exception:
        return {}


def send(c, sid, val):
    c.sendall(json.dumps({"id": sid, "value": val}, separators=(',', ':')).encode())
    time.sleep(0.003)


def reader(c):
    buf = b''
    while True:
        try:
            x = c.recv(65536)
        except OSError:
            return
        if not x:
            return
        buf += x
        print('<- from HMI:', x.decode(errors='replace'), flush=True)


def serve(c):
    threading.Thread(target=reader, args=(c,), daemon=True).start()
    current = dict(values)
    current.update(load_overrides())
    for k, v in current.items():
        if k != 'METER_INITIAL_VALUE_SENT':
            send(c, k, v)
    send(c, 'METER_INITIAL_VALUE_SENT', 1)
    print('-> sent %d initial values' % len(current), flush=True)
    t0 = time.time()
    last = {}
    while True:
        time.sleep(0.1)
        cur = load_overrides()
        if DEMO:
            t = time.time() - t0
            spd = int(60 + 50 * math.sin(t / 6))
            cur.setdefault('METER_MID_DISPLAY_SPEED', spd)
            cur.setdefault('METER_ENG_SPEED_METER', int(2500 + 2000 * math.sin(t / 2)))
            cur.setdefault('METER_GEAR_POSITION', 1 + int(spd / 25) % 6)
        for k, v in cur.items():
            if last.get(k) != v:
                send(c, k, v)
        last = cur


active = {'conn': None}
send_lock = threading.Lock()
_send_raw = send


def send(c, sid, val):  # noqa: F811 - serialize writers (main loop + UDP control)
    with send_lock:
        _send_raw(c, sid, val)


def control():
    """UDP control channel on PORT+1: datagrams 'SIGNAL VALUE' are sent at once."""
    u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    u.bind(('127.0.0.1', PORT + 1))
    while True:
        data, _ = u.recvfrom(4096)
        for line in data.decode(errors='replace').splitlines():
            parts = line.split()
            if len(parts) != 2 or active['conn'] is None:
                continue
            try:
                val = json.loads(parts[1])
            except ValueError:
                val = parts[1]
            try:
                send(active['conn'], parts[0], val)
                print('-> ctl', parts[0], val, flush=True)
            except OSError:
                pass


threading.Thread(target=control, daemon=True).start()
srv = socket.socket()
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(('127.0.0.1', PORT))
srv.listen(4)
print('fake IOC listening on', PORT, '(control UDP %d)' % (PORT + 1), 'signals:', len(values), flush=True)
while True:
    c, a = srv.accept()
    active['conn'] = c
    print('signal_service connected', a, flush=True)
    try:
        serve(c)
    except OSError as e:
        print('disconnected', e, flush=True)
    active['conn'] = None
