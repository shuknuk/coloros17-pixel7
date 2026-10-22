# ColorOS 17 for Pixel 7

Port work for Pixel 7 (`panther`) on the Google `DP11.260918.006` hardware base.

Dev12 boots ColorOS with enforcing SELinux and authenticated ADB. The user
confirms sound works and the oversized black corner masks are gone. Physical
SIM, eSIM, status-bar layout, haptics and screen-off behaviour still need work.
Dev13 corrects camera-hole coordinates, restores stock eUICC declarations and
removes the OEM ADB-install approval hook; on-device verification is pending.
Verified Nothing OS revision 27 rollback images remain available.

The Pixel kernel, bootloader, radio, vendor and driver partitions are retained.
The stock vendor ramdisk adds EROFS mount alternatives while preserving its ext4
entries. Donor firmware supplies rebuilt userspace; its hardware images are not
flashed onto the Pixel.

See [known issues](docs/issues.md), [bring-up checks](docs/bringup.md) and
[first-boot and recovery notes](docs/first-boot.md).
Downloads, images, keys and device logs stay under `.local/` and out of Git.
Diagnostic packages are private and must not be distributed.
