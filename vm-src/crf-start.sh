#!/bin/sh
# Runs inside the firmware rootfs (as PID 1) in the QEMU VM.
# The host (10.0.2.2 in QEMU user networking) runs the fake IOC on port 1142;
# the HMI's VNC server (port 5900) is forwarded to the host.
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
mount -t tmpfs run /run
mount -t tmpfs tmp /tmp
mount -t tmpfs vol /var/volatile
mkdir -p /dev/pts /dev/shm && mount -t devpts devpts /dev/pts && mount -t tmpfs shm /dev/shm
mkdir -p /run/user/0 /run/dbus /run/lock /var/volatile/log /var/volatile/tmp \
         /var/garmin/user-data/0/.cache /var/garmin/user-data/0/.config /var/garmin/log

ip link set lo up
ip link set eth0 up
ip addr add 10.0.2.15/24 dev eth0
ip route add default via 10.0.2.2
hostname crf1100

dbus-uuidgen --ensure
dbus-daemon --system --fork

/opt/garmin/bin/signal_service -b ethernet,dbus -a 10.0.2.2:1142 > /var/volatile/log/signal_service.log 2>&1 &
/opt/garmin/bin/app_controller_service > /var/volatile/log/app_controller.log 2>&1 &
sleep 2

export XDG_RUNTIME_DIR=/run/user/0
export XDG_CACHE_HOME=/var/garmin/user-data/0/.cache
export XDG_CONFIG_HOME=/var/garmin/user-data/0/.config
export XDG_DATA_HOME=/var/garmin/user-data/0
export QT_QPA_PLATFORM=vnc:size=800x480:port=5900
export QT_QUICK_BACKEND=software
export QT_LOGGING_RULES="*.debug=false"

echo "[crf] starting hmi_main"
while true; do
  /opt/garmin/bin/hmi_main 2>&1 | grep -v -E "UsbConnectivity|DisplayElement"
  echo "[crf] hmi_main exited, restarting in 3 s"
  sleep 3
done
