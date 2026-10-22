# Pixel 7 bring-up

## Inputs

- Hardware base: Google `panther`, `DP11.260918.006`, Android 17 / SDK 37.
- Donor: OnePlus 13 China, `PJZ110_17.0.0.103(CN01)`, Android 17 / SDK 37.
- Donor build: 2026-10-08; security patch: 2026-09-01.
- Factory ZIP SHA-256:
  `a2f235d773da922fe5f8ee6dea1fbea7f5fb9badc5b3856aa5ca5f20ed7fa278`.
- Donor catalog MD5: `ef71905c53243c0f2c75c2b64ac6edde`.

The donor comes from the OEM CDN, using a download link resolved through the
[firmware archive](https://roms.danielspringer.at/index.php?view=ota).
The complete OTA download matches its catalog MD5. Its SHA-256 is
`ea38f8e57201e4d0809a8f133769607d1d03c285de4de8fb34931eb25ec7a13e`.
All eleven selected userspace partitions have passed operation and final-image
SHA-256 checks and are fully extracted.

ColorOS boots through System UI and opens Settings. Dev9 fixes the observed
physical-SIM-slot crash and one Qualcomm performance callback crash, but basic
hardware and UI failures remain. The phone has been restored to Nothing OS.
See the [current issue list](issues.md) and [first-boot notes](first-boot.md).

## Storage

The Pixel kernel is `6.1.172-android14-11` and reports EROFS support.
The dynamic partition group allows 8,527,020,032 bytes. Retained stock partitions:

| Partition | Bytes |
| --- | ---: |
| vendor | 848,027,648 |
| vendor_dlkm | 58,191,872 |
| system_dlkm | 11,739,136 |

This leaves 7,609,061,376 bytes before AVB/build reserves. Donor userspace,
including its `my_*` partitions, originally totals 8,208,347,136 bytes.
The finalized three-partition image set uses 7,449,247,744 bytes including AVB
footers, leaving 152.41 MiB. Custom trees reside under `/product/my_*`, with root
symlinks preserving their original paths. The exact optional-preload exclusions
are in `rom/optional-preloads.json`.

The previous workspace cleanup reclaimed 33.93 GiB. Source, signing keys,
revision 27 release images, revision 24 rollback images and the Pixel factory
archive were retained. The deletion record is `.local/research/nothing-cleanup.json`.

## Offline checks

- Stock Pixel policy compiles with the retained Android policy compiler.
- Donor framework policy plus Pixel vendor policy initially failed on conflicting
  genfs labels. Retaining Pixel labels for `/proc/fs/f2fs` and the two sysfs
  powercap paths resolves the conflicts. The resulting policy compiles with
  neverallow checks enabled; no permissive domains or extra allow rules added.
- Importing the stock Pixel radio app and native hardware-service policy domains
  also passes compilation with neverallow checks enabled.
- Android 17 libvintf core checks pass in both directions. Adding four stock
  Pixel framework matrices also passes direct vendor HAL matching. A deliberately
  undeclared HAL is rejected by the negative control. This is not full
  `checkvintf`: runtime kernel, AVB and deprecation checks remain.
- An initial ELF audit checks 2,376 objects and 68 process roots. All checked roots
  have complete flattened dependency/symbol closures. A separate model using the
  current phone's linker configuration also resolves all 68 roots. Candidate
  linker generation, JNI registration and runtime loading remain untested.
- Both Android and OPlus system-server JNI libraries pass the same dependency
  audit. The OPlus NFC extension lookup was changed from an indefinite wait to
  a nonblocking lookup, retaining its existing null fallback. The rebuilt jar
  contains all 14,677 classes and the patched class survives a decode round trip.
- A rootless EROFS rebuild of the original system tree passes full-file decoding.
  All 4,508 entries retain the original owners, groups, modes, capabilities and
  SELinux labels. This is a filesystem build check, not a Pixel port image.
- Final `system`, `system_ext` and `product` images pass full decoding checks.
  The assembled native audit passes all 76 roots, including the restored Pixel
  Wi-Fi service and its matching keystore/keymint interface libraries.
- Both stock first-stage fstabs now try EROFS before the retained ext4 entries.
  Repacking preserves all 534 ramdisk entries apart from those two fstab bodies;
  DTB, kernel and boot parameters stay intact.
- Filesystem content hashes remain unchanged when adding the final AVB footers.
  Root vbmeta disables verification for the unlocked development build; this
  package does not provide authenticated production Verified Boot.
- Candidate installer validation passes without issuing any device commands.
  Revision 27 Nothing OS rollback images are decompressed and match their
  published hashes.

Evidence is under `.local/research/`: `layout-audit.json`,
`policy-stock-control/`, `policy-patched-v1/`, `vintf-pixel-matrices/`,
`native-unmodified/` and `namespaces-current-baseline/`.

## Remaining work

1. Capture the startup failure using the normal ADB diagnostic build.
2. Resolve boot/runtime failures and test Pixel hardware on the device.
3. Remove device-specific development access before preparing a public release.

Keep Pixel bootloader, kernel, radio and vendor firmware. Donor hardware images
are reference inputs only. The first installation uses a clean userdata partition
to avoid cross-ROM package and signing-state conflicts.
