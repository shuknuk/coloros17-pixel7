# First boot

The development package is `.local/candidate-dev1/`. Its `manifest.json` records
the five images and their SHA-256 hashes; `validation/` contains the build and
AVB check results. The first flash completed on 2026-10-22 at 12:51 MSK,
including userdata and metadata erasure. The user confirmed the ColorOS boot
animation, followed by a bootloop. Boot completion failed. A follow-up system
image keeps init in control of USB for authenticated early ADB diagnostics. The command log is
`.local/device/first-coloros-flash.log`.

This is a private test image for the connected Pixel 7 on `DP11.260918.006`.
It retains authenticated ADB using the development computer's public key. It
must not be published as a general release.

The first installation factory-resets the phone. Back up apps, account recovery
information, photos and other internal storage before running it. Neither the
rollback images nor the ROM package back up personal data.

## Validation

From the project directory:

```sh
python3 scripts/flash_candidate.py \
  --package .local/candidate-dev1 \
  --serial PIXEL_SERIAL \
  --adb /home/leo/Android/Sdk/platform-tools/adb \
  --fastboot .local/tools/flash-tools/fastboot \
  --log .local/device/first-coloros-flash.log
```

This checks the image hashes and runs no device commands. Adding both
`--execute --wipe-data` starts the clean installation. The script checks Pixel 7
identity, slot A, unlocked state and the expected bootloader before resizing or
writing any partition. Smaller logical partitions are resized before larger
ones. Transfers use the previously reliable fastboot 34 with `-S 16M`.

Only `system_a`, `system_ext_a`, `product_a`, `vendor_boot_a`, `vbmeta_a` and
userdata/metadata are written. Keep the bootloader unlocked.

## Rollback

`.local/rollback-nothing-v27/` contains the verified revision 27 Nothing OS
images and the original Pixel vendor boot image. Use the same installer with
that directory as `--package`. A cross-ROM rollback also uses `--wipe-data`.
The original compressed release and revision 24 fallback remain in the previous
workspace.

If USB fails during a transfer, keep the phone in fastbootd and finish or restore
the images before rebooting. The flash log records completed commands.

## First attempt result

The initial five-image flash and factory reset completed successfully. The phone
showed the ColorOS animation, then restarted before setup. Normal Android ADB
never enumerated. Forcing init USB control in a second system image did not
restore it. The underlying startup failure remains unidentified.

A temporary stock-based recovery with the local ADB public key provided an
authenticated shell with SELinux enforcing. Attempts to retrieve pstore through
that shell and scoped recovery copy actions did not produce a readable crash
record. Diagnostic recovery builds remain private under `.local/work/`.

Restore the original vendor boot image from the bootloader before entering
fastbootd from these diagnostic recoveries: their recovery UI service is disabled,
so it cannot dispatch the normal fastbootd startup path. No logical partition was
written during the interrupted first rollback command. The subsequent restore
log is `.local/device/restore-nothing-manual.log`.

The next diagnostic image needs ADB before `post-fs-data`, independent of APEX
activation and framework USB control. The existing init trigger starts too late
to diagnose a failed data mount or incomplete APEX activation. Neither is a
confirmed cause of this bootloop. Capture early init/vold/apexd logs before
changing framework behavior or policy.

The Nothing OS revision 27 restore completed on 2026-10-22 at approximately
13:15 MSK. All three logical images, the original Pixel vendor boot image and
Nothing OS vbmeta were restored, followed by a clean data reset and slot A reboot.
The user confirmed the phone reaches setup and stays running. ADB also works;
zygote is running and SELinux is enforcing.
