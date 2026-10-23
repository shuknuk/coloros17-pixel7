# ColorOS 17 for Pixel 7

Port work for Pixel 7 (`panther`) on the Google `DP11.260918.006` hardware base.

Dev17 boots with enforcing SELinux and authenticated ADB. Its framework and
phone service stayed up for more than ten hours. The user confirms screen-lock
PIN setup and Google sign-in work. Charging is active; the invalid OEM warning
code is corrected. Speaker audio sounded clean after stopping the camera crash
loop. Bluetooth media now works, confirmed by the user. Dev18 releases stuck
SMS wake locks and restores native Back feedback. Dev19 is being tested for
the screen-off delay, keyboard and Recents haptics. Activity-pill positioning,
O-Haptics controls and the OEM camera remain incomplete.
Verified Nothing OS revision 27 rollback images remain available.

The Pixel kernel, bootloader, radio, vendor and driver partitions are retained.
The stock vendor ramdisk adds EROFS mount alternatives while preserving its ext4
entries. Donor firmware supplies rebuilt userspace; its hardware images are not
flashed onto the Pixel.

See [known issues](docs/issues.md), [bring-up checks](docs/bringup.md) and
[first-boot and recovery notes](docs/first-boot.md).
Downloads, images, keys and device logs stay under `.local/` and out of Git.
Diagnostic packages are private and must not be distributed.
