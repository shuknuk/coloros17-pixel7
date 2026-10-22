# ColorOS 17 for Pixel 7

Port work for Pixel 7 (`panther`) on the Google `DP11.260918.006` hardware base.

Current status: a private first-boot candidate is built and passes the offline
checks described in [bring-up notes](docs/bringup.md). It has not been flashed or
boot-tested. The phone remains on Nothing OS, and its revision 27 rollback images
are prepared locally.

The Pixel kernel, bootloader, radio, vendor and driver partitions are retained.
The stock vendor ramdisk adds EROFS mount alternatives while preserving its ext4
entries. Donor firmware supplies rebuilt userspace; its hardware images are not
flashed onto the Pixel.

Downloads, images, keys and device logs stay under `.local/` and out of Git.

The development image trusts one local ADB public key and is not a public release.
See [first-boot instructions](docs/first-boot.md) for package locations and data
handling.
