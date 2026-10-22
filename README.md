# ColorOS 17 for Pixel 7

Port work for Pixel 7 (`panther`) on the Google `DP11.260918.006` hardware base.

ColorOS is not usable yet. The first candidate reached its animation and
restarted before setup. Later diagnostics exposed ADB briefly, but recovery ADB
could not start a shell under the normal Android policy. The next offline build
uses normal authenticated ADB with corrected library paths. The ColorOS startup
failure remains unidentified. Nothing OS revision 27 has been restored and reports boot complete.
Verified rollback images remain available.

The Pixel kernel, bootloader, radio, vendor and driver partitions are retained.
The stock vendor ramdisk adds EROFS mount alternatives while preserving its ext4
entries. Donor firmware supplies rebuilt userspace; its hardware images are not
flashed onto the Pixel.

See [bring-up checks](docs/bringup.md) and [first-boot and recovery notes](docs/first-boot.md).
Downloads, images, keys and device logs stay under `.local/` and out of Git.
Diagnostic packages are private and must not be distributed.
