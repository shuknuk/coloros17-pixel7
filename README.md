# ColorOS 17 for Pixel 7

Port work for Pixel 7 (`panther`) on the Google `DP11.260918.006` hardware base.

Dev9 boots ColorOS, opens Settings and loads the SIM with enforcing SELinux and
authenticated ADB. Correcting a media-profile path fixed the Zygote boot failure;
framework patches address the observed physical-slot and Qualcomm callback
crashes. Audio, SIM activation, display layout and other hardware issues remain.
Dev10 has been flashed and reaches setup. The next update combines audio routing,
haptic fallbacks, corrected corner-resource variants and a broader Qualcomm
backend guard. These still require on-device verification.
Verified Nothing OS revision 27 rollback images remain available.

The Pixel kernel, bootloader, radio, vendor and driver partitions are retained.
The stock vendor ramdisk adds EROFS mount alternatives while preserving its ext4
entries. Donor firmware supplies rebuilt userspace; its hardware images are not
flashed onto the Pixel.

See [known issues](docs/issues.md), [bring-up checks](docs/bringup.md) and
[first-boot and recovery notes](docs/first-boot.md).
Downloads, images, keys and device logs stay under `.local/` and out of Git.
Diagnostic packages are private and must not be distributed.
