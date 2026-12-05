"""Dashboard window for the emulated CRF1100 TFT: shows the screen (VNC) and maps
the PC keyboard to the handlebar switches. Mouse = touchscreen.

Normally started by crf1100.py. Standalone: python3 dashboard.py [--zoom 2]

Keys -> handlebar switch signals (held key = held button, so long-press works):
  Arrows          SEL_UP / SEL_DOWN / SEL_LEFT / SEL_RIGHT  (4-way selector)
  Enter / Space   ENTER
  Esc / Backspace BACK
  D               DISP
  Q / E           CCW / CW
  V               VR
  F               FAVORITE
  PgUp / PgDn     MF_UP / MF_DOWN
  Home / End      MFMODE_UP / MFMODE_DOWN
"""
import socket, struct, sys, threading, time
import tkinter as tk

VNC = ('127.0.0.1', 5900)
IOC_CTL = ('127.0.0.1', 1143)
ZOOM = int(sys.argv[sys.argv.index('--zoom') + 1]) if '--zoom' in sys.argv else 1

KEYMAP = {
    'Up': 'METER_SEL_UP_SW', 'Down': 'METER_SEL_DOWN_SW',
    'Left': 'METER_SEL_LEFT_SW', 'Right': 'METER_SEL_RIGHT_SW',
    'Return': 'METER_ENTER_SW', 'KP_Enter': 'METER_ENTER_SW', 'space': 'METER_ENTER_SW',
    'Escape': 'METER_BACK_SW', 'BackSpace': 'METER_BACK_SW',
    'd': 'METER_DISP_SW', 'q': 'METER_CCW_SW', 'e': 'METER_CW_SW',
    'v': 'METER_VR_SW', 'f': 'METER_FAVORITE_SW',
    'Prior': 'METER_MF_UP_SW', 'Next': 'METER_MF_DOWN_SW',
    'Home': 'METER_MFMODE_UP_SW', 'End': 'METER_MFMODE_DOWN_SW',
}
HELP = ('Arrows: selector   Enter/Space: ENTER   Esc/Backspace: BACK   D: DISP   '
        'Q/E: CCW/CW   V: VR   F: FAV   PgUp/PgDn: MF   Home/End: MF MODE   Mouse: touchscreen')


def recvn(s, n):
    b = bytearray()
    while len(b) < n:
        c = s.recv(n - len(b))
        if not c:
            raise EOFError('VNC closed')
        b += c
    return bytes(b)


class Vnc:
    def __init__(self):
        self.lock = threading.Lock()
        self.sock = None
        self.w, self.h = 800, 480
        self.fb = bytearray(self.w * self.h * 3)
        self.dirty = False
        self.status = 'Booting the dashboard...'
        self.t0 = time.time()

    def connect(self):
        s = socket.create_connection(VNC, timeout=5)
        s.settimeout(None)
        ver = recvn(s, 12)
        s.sendall(b'RFB 003.008\n' if ver >= b'RFB 003.008' else ver)
        if ver >= b'RFB 003.007':
            types = recvn(s, recvn(s, 1)[0])
            if 1 not in types:
                raise RuntimeError('VNC auth required')
            s.sendall(b'\x01')
            if ver >= b'RFB 003.008':
                recvn(s, 4)
        else:
            recvn(s, 4)
        s.sendall(b'\x01')
        self.w, self.h = struct.unpack('>HH', recvn(s, 4))
        recvn(s, 16)
        recvn(s, struct.unpack('>I', recvn(s, 4))[0])
        self.fb = bytearray(self.w * self.h * 3)
        # 32bpp little-endian BGRX
        s.sendall(b'\x00\x00\x00\x00' + struct.pack('>BBBBHHHBBB3x', 32, 24, 0, 1, 255, 255, 255, 16, 8, 0))
        # raw + cursor pseudo-encoding (Qt 5.9 qvnc crashes on disconnect without it)
        s.sendall(struct.pack('>BxHii', 2, 2, 0, -239))
        s.sendall(struct.pack('>BBHHHH', 3, 0, 0, 0, self.w, self.h))
        self.sock = s

    def run(self):
        while True:
            try:
                self.connect()
                self.status = ''
                self.loop()
            except Exception:  # reconnect while the VM boots / HMI (re)starts
                self.sock = None
                waited = int(time.time() - self.t0)
                self.status = 'Booting the dashboard... %d s' % waited
                time.sleep(2)

    def loop(self):
        s, w = self.sock, self.w
        while True:
            t = recvn(s, 1)[0]
            if t == 0:
                recvn(s, 1)
                for _ in range(struct.unpack('>H', recvn(s, 2))[0]):
                    x, y, rw, rh, enc = struct.unpack('>HHHHi', recvn(s, 12))
                    if enc == -239:
                        recvn(s, rw * rh * 4 + ((rw + 7) // 8) * rh)
                        continue
                    data = recvn(s, rw * rh * 4)
                    with self.lock:
                        for row in range(rh):
                            src = data[row * rw * 4:(row + 1) * rw * 4]
                            o = ((y + row) * w + x) * 3
                            seg = bytearray(rw * 3)
                            seg[0::3] = src[2::4]
                            seg[1::3] = src[1::4]
                            seg[2::3] = src[0::4]
                            self.fb[o:o + rw * 3] = seg
                        self.dirty = True
                s.sendall(struct.pack('>BBHHHH', 3, 1, 0, 0, self.w, self.h))
            elif t == 2:
                pass
            elif t == 3:
                recvn(s, 3)
                recvn(s, struct.unpack('>I', recvn(s, 4))[0])
            else:
                raise RuntimeError('unexpected VNC message %d' % t)

    def pointer(self, x, y, mask):
        if self.sock:
            try:
                self.sock.sendall(struct.pack('>BBHH', 5, mask, max(0, x), max(0, y)))
            except OSError:
                pass


class App:
    def __init__(self):
        self.vnc = Vnc()
        threading.Thread(target=self.vnc.run, daemon=True).start()
        self.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.held = {}      # keysym -> pending release timer id (None if held)
        self.root = tk.Tk()
        self.root.title('Africa Twin CRF1100 - TFT dashboard emulator')
        self.root.configure(bg='black')
        self.canvas = tk.Canvas(self.root, width=800 * ZOOM, height=480 * ZOOM,
                                bg='black', highlightthickness=0)
        self.canvas.pack()
        self.img_id = self.canvas.create_image(0, 0, anchor='nw')
        self.msg_id = self.canvas.create_text(400 * ZOOM, 240 * ZOOM, fill='white',
                                              font=('Sans', 14))
        self.pressed_lbl = tk.Label(self.root, text='', fg='#29a8e0', bg='black',
                                    font=('Sans', 11, 'bold'), anchor='w')
        self.pressed_lbl.pack(fill='x', padx=6)
        tk.Label(self.root, text=HELP, fg='#bbbbbb', bg='black', font=('Sans', 9),
                 wraplength=800 * ZOOM - 12, justify='left').pack(fill='x', padx=6, pady=(0, 6))
        self.root.bind('<KeyPress>', self.key_down)
        self.root.bind('<KeyRelease>', self.key_up)
        self.canvas.bind('<ButtonPress-1>', lambda e: self.mouse(e, 1))
        self.canvas.bind('<B1-Motion>', lambda e: self.mouse(e, 1))
        self.canvas.bind('<ButtonRelease-1>', lambda e: self.mouse(e, 0))
        self.photo = None
        self.refresh()

    def send(self, sig, val):
        self.udp.sendto(('%s %d' % (sig, val)).encode(), IOC_CTL)

    def keysym(self, e):
        k = e.keysym
        return k.lower() if len(k) == 1 else k

    def key_down(self, e):
        k = self.keysym(e)
        sig = KEYMAP.get(k)
        if not sig:
            return
        if k in self.held:
            # X11 auto-repeat: cancel the pending release, key is still held
            if self.held[k] is not None:
                self.root.after_cancel(self.held[k])
                self.held[k] = None
            return
        self.held[k] = None
        self.send(sig, 1)
        self.show_pressed()

    def key_up(self, e):
        k = self.keysym(e)
        if k not in self.held:
            return
        if self.held[k] is not None:
            self.root.after_cancel(self.held[k])
        self.held[k] = self.root.after(40, lambda: self.release(k))

    def release(self, k):
        self.held.pop(k, None)
        self.send(KEYMAP[k], 0)
        self.show_pressed()

    def show_pressed(self):
        names = sorted({KEYMAP[k][6:-3] for k in self.held})
        self.pressed_lbl.config(text=('Pressed: ' + ', '.join(names)) if names else '')

    def mouse(self, e, mask):
        self.vnc.pointer(e.x // ZOOM, e.y // ZOOM, mask)

    def refresh(self):
        v = self.vnc
        if v.dirty:
            with v.lock:
                ppm = b'P6 %d %d 255\n' % (v.w, v.h) + bytes(v.fb)
                v.dirty = False
            photo = tk.PhotoImage(data=ppm, format='PPM')
            if ZOOM > 1:
                photo = photo.zoom(ZOOM)
            self.photo = photo
            self.canvas.itemconfig(self.img_id, image=photo)
        vm = getattr(self, 'vm_proc', None)
        if vm is not None and vm.poll() is not None:
            v.status = 'The virtual machine stopped (code %s). See the logs folder.' % vm.returncode
        self.canvas.itemconfig(self.msg_id, text=v.status)
        self.root.after(40, self.refresh)


if __name__ == '__main__':
    App().root.mainloop()
