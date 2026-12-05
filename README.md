# CRF1100 TFT Emulator

Run the **Honda Africa Twin CRF1100 TFT dashboard firmware** (the Garmin-made unit) on a regular PC,
with fake vehicle data and the handlebar switches mapped to your keyboard.

![Dashboard running in the emulator](docs/screenshot.png)

The real firmware (Linux + Qt 5.9 on an ST STA1295 / Cortex-A7) boots inside a QEMU ARM virtual
machine. A small Python program plays the role of the bike's I/O controller, so the dashboard shows
speed, rpm, gear, fuel, temperatures, riding modes and so on, and reacts to the switches.

> **The firmware is not included.** Download the official `CRF1100_vX.XX.update` file from Honda:
> https://powersports.honda.com/africatwin/update/index.html (tested with v3.10).

## Requirements

- **Python 3** with tkinter. On Windows the standard installer from https://www.python.org/downloads/ includes it.
- **QEMU** (`qemu-system-arm`):
  - Windows: https://qemu.weilnetz.de/w64/ or `winget install SoftwareFreedomConservancy.QEMU`.
    The default install path `C:\Program Files\qemu` is detected automatically, or set the `QEMU` environment variable.
  - Linux: `sudo apt install qemu-system-arm`
  - macOS: `brew install qemu`
- The firmware file `CRF1100_vX.XX.update`, from Honda's official update page: https://powersports.honda.com/africatwin/update/index.html
- About 2.5 GB of free disk space and a CPU with 4 or more cores

## Quick start

1. Download or clone this repository.
2. Download `CRF1100_v3.10.update` from https://powersports.honda.com/africatwin/update/index.html
   and put it into the repository folder or its parent folder.
3. Run it:
   - Windows: double-click `start.bat`, or run `start.bat demo` for animated speed, rpm and gear.
   - Any OS: `python3 crf1100.py [path/to/CRF1100_v3.10.update] [--demo] [--zoom 2]`

The first run extracts the root filesystem from the `.update` file to `fw/rootfs.ext4`. This happens
once and takes about a minute. After that the dashboard boots in 20 to 60 seconds. Closing the window
stops the VM.

## Controls

| Key | Handlebar switch (signal) |
|---|---|
| Arrow keys | 4-way selector `SEL_UP` / `SEL_DOWN` / `SEL_LEFT` / `SEL_RIGHT` |
| Enter, Space | `ENTER` |
| Esc, Backspace | `BACK` |
| D | `DISP` |
| Q / E | `CCW` / `CW` |
| V | `VR` |
| F | `FAVORITE` |
| PgUp / PgDn | `MF_UP` / `MF_DOWN` |
| Home / End | `MFMODE_UP` / `MFMODE_DOWN` |
| Mouse | Touchscreen |

Holding a key holds the button, so long presses work. To change the mapping, edit `KEYMAP` in `dashboard.py`.

## Vehicle data

`values.json` is re-read every 0.1 s while the emulator runs, so edits take effect immediately:

```json
{ "METER_GEAR_POSITION": 3, "METER_FUEL_SEG": 2, "METER_MID_DISPLAY_SPEED": 80 }
```

`signals.txt` lists all 153 signal names. They were taken from the IOC firmware inside the update file.
The scaling of some values (for example trip distances) is a guess.

## How it works

```
 PC (Windows/Linux/macOS)                         QEMU ARM VM ("virt", Cortex-A7)
 ┌──────────────────────────┐                     ┌──────────────────────────────────────┐
 │ dashboard.py  (window)   │◄──── VNC :5900 ─────│ hmi_main (Qt 5.9, QT_QPA_PLATFORM=vnc)│
 │   keyboard ──UDP 1143──┐ │                     │      ▲ D-Bus / local socket          │
 │ fake_ioc.py  (vehicle) │◄┼── TCP 10.0.2.2:1142 ─│ signal_service ── app_controller     │
 └────────────────────────┴─┘                     │ firmware rootfs (read-only) + tmpfs   │
                                                  └──────────────────────────────────────┘
```

- `vm/zImage` is a Linux 6.6 kernel for QEMU's `virt` machine with virtio drivers built in.
- `vm/initramfs.cpio.gz` contains busybox plus `vm-src/init`. It mounts the firmware image read-only
  under a tmpfs overlay and runs `vm-src/crf-start.sh` inside it. Every run starts from a clean state,
  so settings changed in the dashboard are not saved.
- `crf-start.sh` starts D-Bus, `signal_service` (pointed at the host), `app_controller_service` and
  `hmi_main`. `hmi_main` renders in software through Qt's VNC platform plugin, because the GPU driver
  (Vivante) cannot run here.
- On the bike, `signal_service` talks to the I/O controller (IOC, a Cortex-M3) at `192.168.10.5:1142`.
  The protocol is a TCP stream of concatenated JSON objects `{"id":"METER_...","value":N}` with no
  delimiters. `fake_ioc.py` implements the IOC side. The dashboard sends requests back the same way,
  for example `MID_REQ_ABS_MODE`.
- `app_controller_service` turns the switch signals (`1` = pressed, `0` = released) into UI navigation.
- Logs are written to `logs/`. `vm-console.log` is the VM's serial console.

## Known limitations

- Bluetooth, media, navigation, CarPlay and Android Auto do not work: their services and hardware are not emulated.
- No switch signal opens the main HOME menu. The HOME button probably comes through the
  `/dev/input/dcoadc-keys` input device, which is not emulated yet.
- The VNC plugin in Qt 5.9 crashes when a client disconnects without having announced the cursor
  pseudo-encoding (-239). `dashboard.py` announces it. Use a regular VNC viewer only if it does the same.

## Rebuilding the VM files

Run these on Linux (or WSL) as root:

```sh
vm-src/build-kernel.sh   # -> vm/zImage (linux 6.6.63, config in vm-src/kernel.config)
vm-src/build-vm.sh       # -> vm/initramfs.cpio.gz
```

## Legal

This is an unofficial hobby project. It is not affiliated with or endorsed by Honda or Garmin.
"Honda" and "Africa Twin" are trademarks of Honda Motor Co., Ltd.; "Garmin" is a trademark of
Garmin Ltd. The firmware is not distributed here and must be obtained by the user. The screenshot
shows the firmware's user interface for illustration only.

The emulator scripts are released under the MIT License (see `LICENSE`). `vm/zImage` (Linux) and the
busybox binary inside `vm/initramfs.cpio.gz` are GPL-2.0 software. See `THIRD_PARTY.md` for their sources.
