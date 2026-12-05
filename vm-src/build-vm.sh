#!/bin/bash
# Build ../vm/initramfs.cpio.gz: a static busybox (from Ubuntu's busybox-static armhf
# package) plus our init scripts. Contains no Honda/Garmin files.
# Run on Linux (or WSL). The kernel is built separately by build-kernel.sh.
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
OUT=$HERE/../vm
BUSYBOX_DEB=busybox-static_1.37.0-7ubuntu1.2_armhf.deb
W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT
cd "$W"
wget -q "http://ports.ubuntu.com/pool/main/b/busybox/$BUSYBOX_DEB"
dpkg-deb -x "$BUSYBOX_DEB" deb
mkdir -p root/bin
cp deb/usr/bin/busybox root/bin/busybox
sed 's/\r$//' "$HERE/init" > root/init
sed 's/\r$//' "$HERE/crf-start.sh" > root/crf-start.sh
chmod +x root/init root/crf-start.sh root/bin/busybox
mkdir -p "$OUT"
(cd root && find . | cpio -o -H newc --quiet | gzip -9) > "$OUT/initramfs.cpio.gz"
ls -la "$OUT/initramfs.cpio.gz"
