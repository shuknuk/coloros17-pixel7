# First boot and recovery

ColorOS 17 reaches its UI on this Pixel 7, but runtime stability is still being repaired. Dev1 reached the
ColorOS animation and restarted before setup. Dev3 and dev4 returned to the
bootloader. Dev5 briefly exposed diagnostic ADB, but shell commands failed before
they could collect Android logs. Dev6 captured a Zygote abort caused by a missing media profile XML; see below.

## Private packages

Packages and device logs live under `.local/`, outside Git. Each package records
image sizes and SHA-256 hashes in `manifest.json` and `SHA256SUMS`.

- `candidate-dev1`: original failed candidate, retained as the immutable base.
- `candidate-dev7`: first UI boot; selects the existing Pixel media profile XML.
- `candidate-dev8`: corrects display resources and retains authenticated diagnostic ADB.
- `candidate-dev9`: repairs physical-slot allocation and a Qualcomm performance callback.
- `rollback-nothing-v27`: previously boot-tested Nothing OS and intact Pixel
  vendor boot image.

Superseded dev2 through dev6 system images were deleted to reclaim disk space. Their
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


## Dev6 media-profile failure

The authorized dev6 clean flash completed at 17:33 MSK on 2026-10-22. Normal ADB
provided a working shell and captured both Android and kernel logs with SELinux
enforcing. Zygote aborted in `MediaProfiles::createInstanceFromXmlFile` while
preloading `CamcorderProfile`, reporting `CHECK((fp = fopen(xml, "r"))) failed`.
After repeated Zygote failures, init requested a reboot before Android completed
startup.

The captured property is
`media.settings.xml=/vendor/etc/media_profiles_vendor.xml`. That donor file is
absent from the retained Pixel vendor image, which instead supplies
`/vendor/etc/media_profiles_V1_0.xml`. `patch_media_profiles.py` validates the
Pixel XML and replaces that single property. It preserves the vendor image and
records the source XML hash and property backup. Dev7 carries this correction
and passed full filesystem decoding and AVB verification. Its system-only flash
preserves the freshly reset test data and all other images.

Logs: `.local/device/coloros-dev6-boot/` and
`.local/device/coloros-dev6-snapshots/`. Older Nothing OS entries precede the
ColorOS connection in that capture; the ColorOS boot IDs and properties are saved
separately in the snapshots.


## First UI boot and runtime fixes

The user confirmed the dev7 UI boot. Its native compositor also logged
`Boot is finished`. A single media-profile property change resolved the Zygote
abort. The phone-service process then crashed when physical SIM slot 1 indexed
an array of length 1. USB disconnected during the transition out of early
bring-up mode, and the user returned the phone to the bootloader.

Dev8 updates system and system_ext without resetting data. Its resource-only
`PixelHardwareBindings.apk` uses the Pixel vendor overlay's corner radii
(47/48 px), cutout paths, 1080×2400 reference size and two physical SIM slots.
The donor display overlay used a 133 px radius and 1440×3216 reference size.
Runtime `cmd overlay lookup` confirms 47 px and two slots. The target framework
APK is not resigned. A private `--keep-debug-usb` option retains normal,
authenticated diagnostic ADB after startup; this mode limits USB to ADB while
hardware integration is unfinished.

Dev8 reports `sys.boot_completed=1`, with SELinux enforcing. The resource
correction alone does not repair telephony: the donor `UiccController`
constructor reads the physical-slot count, then overwrites it with the active
modem count. `patch_telephony_slots.py` removes that overwrite while leaving the
logical modem arrays unchanged.

Another captured restart came from an unhandled missing Qualcomm native
performance callback in system_server. `patch_qperformance.py` routes
`perfGetFeedbackExtn` on panther through its existing unavailable-service
fallback. It retains the native path for other devices and the existing virtual
device fallback. The Qualcomm workload classifier was separately disabled with
`pm disable-user` in this test installation because its unsupported native calls
were crashing. That user-state change is not baked into the ROM.

The rebuilt telephony and performance jars passed round-trip comparison of all
3,865 and 11 classes, respectively. Comparison canonicalizes assembler label
names and default static-field encodings while preserving branch destinations
and string literals; regression tests cover these cases. The original unsigned
JAR metadata is retained. Stale precompiled images and verity sidecars for the
two changed jars are removed so ART can regenerate them. Dev9 contains these jar
changes; all other images match dev8. No additional wipe is needed.

### Dev10–12 hardware corrections

After the owner restored Nothing OS, dev10 was installed with a clean data reset.
It reached ColorOS setup with enforcing SELinux, physical density 420, no forced
density override and a 1080 × 2400 display. The system-server PID remained stable
through setup and initial Settings use. SIM state reached `LOADED`; radio controls,
calls and data are not yet verified.

The standard Android 17 installer replaces the OEM installer APK. Its activity
resolves and opens the normal Android warning dialog. A completed interactive
installation remains unverified. ADB installation separately stalls in the
OEM `allowInterceptAdbInstallInInstallStage` hook; this is still open.

Dev10 audio logs identify a broken `/my_product/etc/audio_policy_configuration.xml`:
its XIncludes cannot resolve and it supplies no primary speaker module. Dev11
removes this donor override so the existing vendor policy can be selected. It also
removes eight unsupported Qualcomm/RichTap/Oplus vibrator feature declarations.
Dev11 is an intermediate package, not a separate on-device test.

The initial Pixel corner overlay enabled successfully but did not replace the
330 px graphics: `cmd overlay lookup --verbose` selected the donor's xxhdpi
variant over the replacement nodpi resource. Updated vectors use anydpi-v21.
Resource configuration selection follows the [Android overlay rules](https://source.android.com/docs/core/runtime/rros).

Dev12 combines those changes with a panther guard in `BoostFramework.initFunctions`.
It skips the absent Qualcomm backend while retaining existing fallback values.
The framework rebuild changes only `classes4.dex`; other archive entries match.
Round-trip checks verify 7,909 other classes unchanged, and 99,872 numeric hidden-API
flags are preserved. Android dexdump accepts the result. Fifteen stale framework
precompiled/profile/verity artifacts are removed. The unsupported Qualcomm
workload-classifier preload is excluded from system_ext. These are pending
runtime checks; dev12 updates the three userspace images without wiping userdata.

Rebuilding product also required reclaiming superseded generated images.
Dev7/dev8 system images and the old shared dev1–9 product image were removed after
checksum verification; their manifests and deletion records remain. These older
ColorOS packages are incomplete. Donor sources and the complete Nothing rollback
remain available. Dev10 product was also removed after verification. Complete dev11/dev12 packages
and their shared images remain available.


### Dev12 results and dev13 product update

The user confirms audible sound and corrected black corner masks on dev12.
O-Haptics regressed to generic buzzing and its settings page disappeared; the
feature removal is an incomplete fallback. Physical SIM and eSIM remain unusable
according to the user, despite a LOADED state in diagnostics.

Dev13 corrects both Oplus camera-hole property definitions to the Pixel cutout
bounds, removes the optional OEM ADB-install approval feature, and imports the
two unmodified Pixel eUICC hardware declarations omitted by the initial support
stage. The initial staging script now includes these declarations as well.
This update changes product only and preserves userdata. Build and filesystem
checks pass; runtime results must be recorded after flashing.

### Dev14 system corrections

Dev12 logs contain a system-server fatal exception in the battery-statistics
handler. `MobileRadioPowerStatsCollector.collectModemActivityInfo` iterates up to
`SparseArray.size()` but reads `get(index)`; modem state keys need not be dense.
The correction uses `valueAt(index)` and retains battery accounting. The checked
DEX rebuild preserves 6,393 other classes, 71,413 numeric hidden-API flags and
all other JAR entries.

The Oplus haptic override returns generic waveform patterns when OEM capabilities
are absent. On panther it now returns null, allowing the existing Android haptic
provider to supply the requested click/tick/long-press effect. This rebuild
preserves 3,373 other classes, 49,175 numeric hidden-API flags and all other JAR
entries. It does not restore the O-Haptics page or claim support for donor
hardware effects. Both changes pass dexdump and full smali round-trip checks;
on-device verification is pending.

### Dev13 verification and dev15 eSIM crash correction

Dev13 reports the corrected camera-hole property. System UI now has symmetric
50 px horizontal padding instead of a 433 px right inset. eUICC and MEP features
are visible, both eSIM controllers register, and the Google LPA reads profiles
successfully. Normal ADB installation of a local no-code test APK succeeds; the
test package was removed afterward. Interactive installer flow remains to test.

Profile enumeration exposed a phone-process crash: the OEM `getEsimCarrierName`
returns null, which `SubscriptionInfoInternal.Builder.setDisplayName` rejects.
Dev15 skips that assignment when the resolver returns null, retaining the
existing display name. It preserves 3,864 other classes, 46,160 numeric hidden-API
flags and other JAR entries. It includes the two dev14 system corrections;
dev14 was built and validated but not flashed separately. Carrier profiles,
radio firmware and user data are not changed by these patches.

### Dev15 results and dev17 follow-up

Dev15 system_server and phone PIDs remained unchanged for eight minutes; the
previous eSIM-name and modem-statistics failures did not recur in that interval.
This is bounded observation, not a claim of long-term stability. Android haptic
requests produce native CLICK and HEAVY_CLICK effects. OEM feedback IDs still
need mapping. The user reports speaker audio sounds clean after force-stopping
the repeatedly crashing Oplus Camera process; this is evidence of a contributor,
not proof that every audio issue is resolved.

Pixel Health reports GOOD and a normal battery voltage. Kernel charging alternates
between charging and paused under boot load, then reports charging with positive
battery current. The OEM sticky broadcast incorrectly carries notifycode=-1 from
an unavailable Oplus charger service. Dev17 normalizes negative service errors
only on panther; nonnegative fault flags, standard Health data and native charging
controls remain unchanged.

Dev17 maps named Oplus haptic IDs 300–309 to supported Pixel click/tick/texture/
heavy-click effects and a three-click primitive composition. Native Android IDs
retain the Android provider. It does not restore the O-Haptics settings page.
The charger and haptic DEX files are independently round-trip checked, then merged
with all other JAR entries preserved. Their private reports record the merge.

The Oplus cutout provider sizes its image using the corner radius, placing a
47 px donor mask above the real camera hole. Five transparent cutout variants
remove that extra mask; Android's real cutout path and protections remain.
Static overlays cannot be upgraded through normal APK installation, so this
change requires the system_ext update.

Oplus Camera repeatedly fails to load CameraAdapterUtils. That class exists in
the donor SDK JAR, but its optional shared library points into an unmounted
product-overlay layout and is absent from the runtime library registry. Dev17
stages both unchanged SDK JARs at reachable system framework paths and registers
the three original library names with valid permission XML. Camera functionality
requires further runtime tests. Dev16 was packaged but not flashed separately;
its unused system image supersedes dev14, whose unique system image was removed
after checksum verification. Complete dev15 and Nothing rollback images remain.

### Dev17 follow-up and dev18

The user confirms screen-lock PIN creation and Google sign-in now work. No
credential reset, FRP change or account-state bypass was performed. Android
reports a PIN credential, the user is unlocked, and FRP is inactive. The Settings
message about an already-changed screen lock is a generic credential-save error.

Dev17 system-server and phone PIDs stayed unchanged for more than ten hours.
Two SMS-handler wake locks nevertheless remained held since boot. The OEM
`SmsBroadcastUndelivered.initialize` handoff can skip the standard startup path.
Dev18 selects the existing AOSP path on panther, including raw-table scanning
and the start-accepting-SMS messages. It does not suppress wake locks globally,
modify radio firmware or directly edit message storage. Release of the startup
wake locks and SMS behaviour still need on-device verification.

Bluetooth selects AAC hardware offload and repeatedly disconnects during media
playback. Shell cannot set the protected Bluetooth property, and the donor
Settings hides the offload preference. Dev18 sets software A2DP through a scoped
init action after persistent properties load. Pairings and Bluetooth firmware
remain unchanged; audible playback is pending verification.

A controlled power test measures roughly 580 ms between sleep and display OFF.
With AOD temporarily disabled this falls to about 180 ms; the original settings
are restored afterward. Dev18 keeps AOD enabled and sets Android's supported
`debug.force_blanking` transition flag before System UI starts. This tests the
conservative blank-before-doze path; it is not yet a verified power-button fix.

System UI's navigation helper emits a nonrepeating [0,65] ms default-amplitude
waveform when its OEM motor interface is absent. Dev18 translates only this
System UI TOUCH pattern to a native CLICK on panther. A separate Android process
passes six conversion tests, preserving other callers, notification usage,
other durations, repeat patterns and predefined effects. The DEX round trip and
numeric hidden-API checks also pass. Keyboard feedback is a separate unresolved
path; the selected IME is the donor Baidu keyboard.

To make build space, checksum-verified dev11/dev12 product images and the unused
dev16 system image were removed. Their manifests and deletion records remain;
those packages are now incomplete. Complete dev15/dev17 and Nothing rollback
packages were retained. Diagnostic input capture monitors only the physical
power-key device, not touchscreen coordinates or PIN input.

## Dev19 power transition

Disabling the OEM VFX effect leaves the same roughly 580 ms delay. The doze
service first requests UNKNOWN, then OFF about 500 ms later. Android's
force-blanking flag does not change this path and is removed from dev19.

A scoped DreamManagerService change maps the first UNKNOWN request to OFF
only on panther, for SystemUI's DozeService, after current-token and canDoze
validation. Subsequent explicit AOD states, brightness, wake cancellation,
credentials and unrelated dreams retain their existing handling. The rebuilt
classes2.dex passes Android dexdump, a full smali round trip, unchanged numeric
hidden-API checks (70,152 entries), and comparison of 6,553 other classes.
Dev19 live traces now show sleep-to-OFF of 199 ms and 87 ms; wake-to-ON is
28 ms and 24 ms. Both cycles enter DOZE_SUSPEND afterward. Physical-key
confirmation and longer screen-off testing remain open.

Dev18 Bluetooth playback is confirmed by the user after restarting. AudioPolicy
selects the Pixel software-A2DP configuration. Dev19 sets the property directly
after load_persist_props, before AudioPolicy can select its configuration.
The keyboard/Recents extension passes eleven isolated Android VM cases; these
do not establish the physical feel of the feedback.

Oppo MyDevices cards crashes in com.nearme.instant.xcard.CardBuilder.build.
The separate Quick App platform (com.nearme.instant.platform) had been omitted
by the optional-preload list. Its original signed APK installs without changing
certificate checks and is restored to the next build's input. The user confirms widgets now work after this dependency restoration.

## Dev20 physical power-key path

Physical input differs from injected KEYCODE_SLEEP/WAKEUP. A four-press capture
on s2mpg12-power-keys shows about five seconds between kernel KEY_POWER DOWN
and policy handling; one delayed short press is even treated as a long press.
libbinder reports the absent vendor.oplus.hardware.stability.oplus_project
service did not start. lib_inputflingerEx.saupwkProcessKey calls that service
on power-key down before dispatch.

The native implementation checks persist.sys.saupwk_test before making that
lookup. Dev20 enables this existing diagnostic early-return path during init
and skips the two Java Theia power-key telemetry writers only on panther.
Input dispatch, power semantics, emergency shortcuts and credential checks
are not replaced. Device validation remains pending.

The product update also restores Quick App platform (widgets confirmed working
after installing its original signed APK) and removes alert-slider/three-stage
key declarations and both donor slider-location properties.

Dev20's restored Quick App runtime increases product size. The private test
package uses an explicit 64 MiB logical reserve (the packaging default remains
128 MiB); the measured final reserve is recorded in its manifest. Existing
working apps were retained. This is not a public release package. Obsolete
checksummed dev1–dev16 image links were cleaned to build it; dev15/dev17/dev18/
dev19 and the Nothing rollback remain available. The Java telemetry guard
passes 200 calls in 0 ms in an isolated Android process.

Dev20 boots successfully. persist.sys.saupwk_test is true; AudioPolicy selects
the Pixel software-A2DP XML on this first boot. Both slider feature queries
return false, the three-stage feature is absent from pm list features, and the
slider-location property is empty. The Quick App runtime is retained with its
existing data. Physical power-button confirmation is still pending.
