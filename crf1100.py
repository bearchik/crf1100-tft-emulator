"""Africa Twin CRF1100 TFT dashboard emulator - launcher (Windows / Linux / macOS).

Needs: Python 3 (with tkinter) and QEMU (qemu-system-arm). No WSL.
Usage:  python crf1100.py [path\\to\\CRF1100_vX.XX.update] [--demo] [--zoom 2]

1. Extracts the firmware root filesystem from your .update file (once, ~2 GB).
2. Boots it in a QEMU ARM virtual machine (vm/zImage + vm/initramfs.cpio.gz).
3. Runs the fake IOC (vehicle data: fake_ioc.py, values.json) on this PC.
4. Opens the dashboard window (dashboard.py): keyboard = handlebar switches, mouse = touch.
"""
import glob, hashlib, os, shutil, socket, subprocess, sys, time, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
FW_DIR = os.path.join(HERE, 'fw')
LOG_DIR = os.path.join(HERE, 'logs')
IMAGE = os.path.join(FW_DIR, 'rootfs.ext4')
ROOTFS_NAME = 'gear-image-garmin-sta1295-lawrence-mksa.ext4'
IOC_PORT = 1142     # the VM connects to 10.0.2.2:1142 (= this PC)


def die(msg):
    print('\nERROR: ' + msg)
    if os.name == 'nt':
        input('Press Enter to exit...')
    sys.exit(1)


def find_update(args):
    for a in args:
        if a.lower().endswith('.update'):
            return a
    cands = glob.glob(os.path.join(HERE, '*.update')) + glob.glob(os.path.join(HERE, '..', '*.update'))
    return cands[0] if cands else None


def extract_rootfs(update):
    if os.path.exists(IMAGE):
        return
    if not update or not os.path.exists(update):
        die('Firmware file *.update not found.\n'
            'Download it from https://powersports.honda.com/africatwin/update/index.html\n'
            'and put CRF1100_vX.XX.update into the emulator folder (or next to it), or pass its path.')
    os.makedirs(FW_DIR, exist_ok=True)
    print('Extracting the root filesystem from', os.path.basename(update), '(one time, ~2 GB)...')
    z = zipfile.ZipFile(update)
    if ROOTFS_NAME not in z.namelist():
        die('%s not found in the file - is this a CRF1100 (Garmin TFT) firmware?' % ROOTFS_NAME)
    manifest = z.read('manifest.xml').decode(errors='replace') if 'manifest.xml' in z.namelist() else ''
    tmp = IMAGE + '.part'
    h = hashlib.sha256()
    with z.open(ROOTFS_NAME) as src, open(tmp, 'wb') as dst:
        done = 0
        while True:
            b = src.read(8 << 20)
            if not b:
                break
            dst.write(b)
            h.update(b)
            done += len(b)
            print('\r  %d MB' % (done >> 20), end='', flush=True)
    print()
    if manifest and h.hexdigest() not in manifest:
        os.remove(tmp)
        die('Image checksum does not match manifest.xml - the file is corrupted.')
    os.replace(tmp, IMAGE)


def find_qemu():
    exe = 'qemu-system-arm' + ('.exe' if os.name == 'nt' else '')
    cands = [os.environ.get('QEMU', ''), shutil.which(exe) or '',
             os.path.join(r'C:\Program Files\qemu', exe), '/opt/homebrew/bin/' + exe, '/usr/local/bin/' + exe]
    for c in cands:
        if c and os.path.isfile(c):
            return c
    die('QEMU (qemu-system-arm) not found.\n'
        'Windows: install from https://qemu.weilnetz.de/w64/ (or: winget install SoftwareFreedomConservancy.QEMU)\n'
        'Linux: sudo apt install qemu-system-arm    macOS: brew install qemu')


def free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    p = s.getsockname()[1]
    s.close()
    return p


def port_busy(p):
    s = socket.socket()
    try:
        s.bind(('127.0.0.1', p))
        return False
    except OSError:
        return True
    finally:
        s.close()


PID_FILE = os.path.join(LOG_DIR, 'running.pids')
_job = None


def kill_with_parent(proc):
    """Windows: put proc into a job object that is killed when this launcher exits
    in any way (window closed, console closed, crash), so no orphans keep the ports."""
    global _job
    if os.name != 'nt':
        return
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.CreateJobObjectW.restype = wintypes.HANDLE
    k32.OpenProcess.restype = wintypes.HANDLE
    if _job is None:
        class IO(ctypes.Structure):
            _fields_ = [(n, ctypes.c_ulonglong) for n in
                        ('r', 'w', 'o', 'rt', 'wt', 'ot')]

        class Basic(ctypes.Structure):
            _fields_ = [('PerProcessUserTimeLimit', ctypes.c_longlong),
                        ('PerJobUserTimeLimit', ctypes.c_longlong),
                        ('LimitFlags', wintypes.DWORD),
                        ('MinimumWorkingSetSize', ctypes.c_size_t),
                        ('MaximumWorkingSetSize', ctypes.c_size_t),
                        ('ActiveProcessLimit', wintypes.DWORD),
                        ('Affinity', ctypes.c_size_t),
                        ('PriorityClass', wintypes.DWORD),
                        ('SchedulingClass', wintypes.DWORD)]

        class Ext(ctypes.Structure):
            _fields_ = [('Basic', Basic), ('Io', IO),
                        ('ProcessMemoryLimit', ctypes.c_size_t), ('JobMemoryLimit', ctypes.c_size_t),
                        ('PeakProcessMemoryUsed', ctypes.c_size_t), ('PeakJobMemoryUsed', ctypes.c_size_t)]

        job = k32.CreateJobObjectW(None, None)
        info = Ext()
        info.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
        _job = job
    h = k32.OpenProcess(0x0001 | 0x0100, False, proc.pid)  # TERMINATE | SET_QUOTA
    if h:
        k32.AssignProcessToJobObject(wintypes.HANDLE(_job), wintypes.HANDLE(h))
        k32.CloseHandle(wintypes.HANDLE(h))


def kill_leftovers():
    """Stop processes left over from a previous run (recorded in PID_FILE)."""
    try:
        pids = [int(x) for x in open(PID_FILE).read().split()]
    except (OSError, ValueError):
        return
    for pid in pids:
        try:
            if os.name == 'nt':
                subprocess.run(['taskkill', '/F', '/T', '/PID', str(pid)],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                os.kill(pid, 15)
        except OSError:
            pass
    try:
        os.remove(PID_FILE)
    except OSError:
        pass
    time.sleep(1)


def main():
    args = sys.argv[1:]
    try:
        import tkinter  # noqa: F401
    except ImportError:
        die('This Python has no tkinter. Install Python from python.org (with the "tcl/tk" option).')
    extract_rootfs(find_update(args))
    qemu = find_qemu()
    os.makedirs(LOG_DIR, exist_ok=True)
    if port_busy(IOC_PORT) or port_busy(IOC_PORT + 1):
        print('Stopping a previous emulator instance...')
        kill_leftovers()
    if port_busy(IOC_PORT) or port_busy(IOC_PORT + 1):
        die('Port %d or %d is used by another program. Close it (or the other emulator window) and retry.'
            % (IOC_PORT, IOC_PORT + 1))
    vnc_port = free_port()

    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
    ioc_cmd = [sys.executable, os.path.join(HERE, 'fake_ioc.py'), os.path.join(HERE, 'signals.txt')]
    if '--demo' in args:
        ioc_cmd.append('--demo')
    ioc = subprocess.Popen(ioc_cmd, stdout=open(os.path.join(LOG_DIR, 'fake_ioc.log'), 'w'),
                           stderr=subprocess.STDOUT, creationflags=flags)
    kill_with_parent(ioc)

    vm = os.path.join(HERE, 'vm')
    qemu_cmd = [
        qemu, '-M', 'virt', '-cpu', 'cortex-a7', '-smp', '4', '-m', '1024',
        '-accel', 'tcg,thread=multi',
        '-kernel', os.path.join(vm, 'zImage'), '-initrd', os.path.join(vm, 'initramfs.cpio.gz'),
        '-append', 'console=ttyAMA0 rdinit=/init loglevel=4',
        '-drive', 'file=%s,format=raw,if=none,id=fw,readonly=on' % IMAGE,
        '-device', 'virtio-blk-device,drive=fw',
        '-netdev', 'user,id=n0,hostfwd=tcp:127.0.0.1:%d-:5900' % vnc_port,
        '-device', 'virtio-net-device,netdev=n0',
        '-display', 'none', '-monitor', 'none',
        '-serial', 'file:' + os.path.join(LOG_DIR, 'vm-console.log'),
    ]
    print('Starting the virtual machine (QEMU)... the dashboard takes ~20-60 s to boot.')
    vmp = subprocess.Popen(qemu_cmd, stdout=open(os.path.join(LOG_DIR, 'qemu.log'), 'w'),
                           stderr=subprocess.STDOUT, creationflags=flags)
    kill_with_parent(vmp)
    with open(PID_FILE, 'w') as f:
        f.write('%d %d\n' % (ioc.pid, vmp.pid))
    try:
        sys.path.insert(0, HERE)
        import dashboard
        dashboard.VNC = ('127.0.0.1', vnc_port)
        dashboard.IOC_CTL = ('127.0.0.1', IOC_PORT + 1)
        if '--zoom' in args:
            dashboard.ZOOM = int(args[args.index('--zoom') + 1])
        app = dashboard.App()
        app.vm_proc = vmp
        app.root.mainloop()
    finally:
        for p in (vmp, ioc):
            p.terminate()
        for p in (vmp, ioc):
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
        try:
            os.remove(PID_FILE)
        except OSError:
            pass


if __name__ == '__main__':
    main()
