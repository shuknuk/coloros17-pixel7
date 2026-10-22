# First boot and recovery

ColorOS 17 does not boot successfully on this Pixel 7 yet. Dev1 reached the
ColorOS animation and restarted before setup. Dev3 and dev4 returned to the
bootloader. Dev5 briefly exposed diagnostic ADB, but shell commands failed before
they could collect Android logs. The startup failure remains unidentified.

## Private packages

Packages and device logs live under `.local/`, outside Git. Each package records
image sizes and SHA-256 hashes in `manifest.json` and `SHA256SUMS`.

- `candidate-dev1`: original failed candidate, retained as the immutable base.
- `candidate-dev4` and `candidate-dev5`: failed private recovery-ADB diagnostics.
- `candidate-dev6`: normal authenticated ADB at the corrected library path;
  offline checks only, not boot-tested.
- `rollback-nothing-v27`: previously boot-tested Nothing OS and intact Pixel
  vendor boot image.

Superseded dev2 and dev3 system images were deleted to reclaim disk space. Their
manifests and validation reports remain; those packages cannot be flashed.

Development packages must not be published. Normal ADB trusts a local host public
key. The recovery-ADB variants bypass host authentication on an unlocked device;
that is [AOSP recovery behavior](https://android.googlesource.com/platform/packages/modules/adb/+/refs/heads/main/daemon/main.cpp).
They are diagnostic artifacts, not release images.

## Validate or install

Validation runs no device commands:

```sh
python3 scripts/flash_candidate.py \
  --package .local/candidate-dev6 \
  --serial PIXEL_SERIAL \
  --adb /home/leo/Android/Sdk/platform-tools/adb \
  --fastboot .local/tools/flash-tools/fastboot \
  --log .local/device/coloros-flash.log
```

Adding `--execute --wipe-data` performs a clean installation, erasing apps,
accounts and internal storage. Preserve personal data first. The script verifies
all image hashes, Pixel 7 identity, slot A, unlocked state and the expected
`cloudripper-17.0-16334835` bootloader before resizing or flashing. Smaller logical
partitions are resized before larger ones. Transfers use fastboot 34 and `-S 16M`.

Only `system_a`, `system_ext_a`, `product_a`, `vendor_boot_a`, `vbmeta_a` and
userdata/metadata are written. Pixel kernel, radio, bootloader and vendor driver
partitions remain intact. Keep the bootloader unlocked.

## Rollback

Use `.local/rollback-nothing-v27` as `--package`, with `--execute --wipe-data`.
For a phone already at the bootloader, add:

```sh
--start-mode bootloader --restore-recovery-first
```

The latter option requires the exact original Pixel vendor boot image and
restores it before entering fastbootd. Private diagnostic recoveries disable the
recovery UI, which also prevents dispatching fastbootd. If neither ADB nor
fastboot is reachable, hold Power + Volume Down until the bootloader appears.

If a transfer fails, leave the phone in fastbootd and complete or restore the
images before rebooting. The flash log streams progress and completed commands.
Rollback images do not back up personal data.

The first Nothing OS restore reached setup and stayed running, confirmed by the
user. Following the authorized dev3 factory reset and dev4/dev5 system-only
updates, another restore completed at 17:21 MSK on 2026-10-22. Android reported
boot complete at 17:23 MSK, with zygote running and SELinux enforcing. Its log is
`.local/device/restore-nothing-after-dev5.log`.

## Diagnostic findings

The private stock-based recovery exposes non-root ADB with SELinux enforcing.
Three narrowly scoped recovery policy changes permit ADB file transfer to read
pstore and init to inspect its directory. The retrieved record says “No kernel
logs” and contains bootloader output, so it does not diagnose ColorOS.

Dev5 moves the diagnostic library bundle to
`/system/lib64/hw/pixel_debug_adb`, permitted by the captured system namespace.
The previous `/data/local/tmp` probe used a less restricted namespace and missed
this problem. The static namespace model also treated search paths as recursive;
it now distinguishes direct search directories from permitted subtrees, with
regression tests. See the
[AOSP system namespace paths](https://android.googlesource.com/platform/system/linkerconfig/+/refs/heads/main/contents/namespace/systemdefault.cc).

After that correction, dev5 exposed ADB briefly. Shell commands failed with
`Could not set SELinux context for subprocess`. The
[ADB shell source](https://android.googlesource.com/platform/packages/modules/adb/+/refs/heads/main/daemon/shell_service.cpp)
performs an explicit recovery-only switch to the shell domain. Dev6 uses normal
ADB to avoid that switch, without relaxing platform SELinux policy.

The diagnostic service starts at `early-fs`, before the data mount but after
`apexd-bootstrap`. Failures before that point can still prevent diagnostics.
Embedded RUNPATHs avoid dependence on `LD_LIBRARY_PATH`; patches verify executable
sections and needed-library lists remain unchanged. Filesystems undergo full
EROFS decoding and AVB checks. The corrected namespace model still passes for the 76 previously audited native
roots. These offline checks do not prove a successful ColorOS boot.

`capture_boot.py` records logcat and startup state across reconnects. It limits
retries after shell failure to avoid rapidly spawning failing subprocesses:

```sh
python3 scripts/capture_boot.py \
  --adb /home/leo/Android/Sdk/platform-tools/adb \
  --serial PIXEL_SERIAL \
  --output .local/device/coloros-next-boot
```
