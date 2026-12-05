#!/bin/bash
# Build the ARMv7 kernel used by the emulator VM (QEMU "virt" machine, Cortex-A7).
# Run on Linux (or WSL) as root (installs the cross compiler). Output: ../vm/zImage
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
OUT=$HERE/../vm
BUILD=${BUILD:-/tmp/crf1100-kernel}
V=6.6.63

export DEBIAN_FRONTEND=noninteractive
apt-get install -y -qq gcc-arm-linux-gnueabihf make bc bison flex libssl-dev wget xz-utils >/dev/null

mkdir -p "$BUILD" && cd "$BUILD"
[ -d linux-$V ] || { wget -q https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-$V.tar.xz; tar xf linux-$V.tar.xz; }
cd linux-$V
export ARCH=arm CROSS_COMPILE=arm-linux-gnueabihf-
if [ -f "$HERE/kernel.config" ]; then
  cp "$HERE/kernel.config" .config
else
  make -s multi_v7_defconfig
  for o in VIRTIO VIRTIO_MMIO VIRTIO_PCI VIRTIO_BLK VIRTIO_NET VIRTIO_CONSOLE VIRTIO_INPUT HW_RANDOM_VIRTIO \
           PCI PCI_HOST_GENERIC EXT4_FS OVERLAY_FS TMPFS TMPFS_POSIX_ACL DEVTMPFS DEVTMPFS_MOUNT \
           BLK_DEV_INITRD SYSVIPC POSIX_MQUEUE INOTIFY_USER FHANDLE UNIX INET IPV6 PACKET \
           ARM_LPAE CMDLINE_PARTITION; do
    scripts/config -e $o
  done
fi
make -s olddefconfig
make -s -j"$(nproc)" zImage
mkdir -p "$OUT"
cp arch/arm/boot/zImage "$OUT/zImage"
ls -la "$OUT/zImage"
