# Third-party software

## vm/zImage — Linux kernel 6.6.63 (GPL-2.0)

- Source: https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-6.6.63.tar.xz (unmodified)
- Configuration: `vm-src/kernel.config` (based on `multi_v7_defconfig` + virtio, ext4, overlayfs)
- Build script: `vm-src/build-kernel.sh`

## busybox inside vm/initramfs.cpio.gz — BusyBox 1.37.0 (GPL-2.0)

- Binary from Ubuntu's `busybox-static_1.37.0-7ubuntu1.2_armhf.deb`
  (http://ports.ubuntu.com/pool/main/b/busybox/)
- Source: https://launchpad.net/ubuntu/+source/busybox/1:1.37.0-7ubuntu1.2 and https://busybox.net/
- Build script: `vm-src/build-vm.sh`

## Not included

The Honda/Garmin firmware is **not** part of this repository. The emulator reads it from the
user's own `CRF1100_vX.XX.update` file at run time.
