# ColorOS 17 for Pixel 7

Port work for Pixel 7 (`panther`) on the Google `DP11.260918.006` hardware base.

Current status: a private first-boot candidate is built and passes the offline
checks described in [bring-up notes](docs/bringup.md). It was flashed on 2026-10-22 with an authorized factory reset. The device
reaches the ColorOS boot animation but restarts before setup. An early USB
diagnostic build also failed to expose Android ADB. Nothing OS revision 27 has
been restored and the user confirmed it stays on the setup screen. ColorOS is not a usable ROM yet.

The Pixel kernel, bootloader, radio, vendor and driver partitions are retained.
The stock vendor ramdisk adds EROFS mount alternatives while preserving its ext4
entries. Donor firmware supplies rebuilt userspace; its hardware images are not
flashed onto the Pixel.

Downloads, images, keys and device logs stay under `.local/` and out of Git.

A new private diagnostic package, `candidate-dev3`, adds ADB before data mounting.
It passes the build and dependency checks but has not been boot-tested.

The development image trusts one local ADB public key and is not a public release.
See [first-boot instructions](docs/first-boot.md) for package locations and data
handling.
