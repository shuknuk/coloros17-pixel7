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
are not replaced. The user confirms the physical button responds correctly.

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
existing data. The user subsequently confirms the physical power button works.

## Dev21 SIM/eSIM investigation

The user confirms dev20 fixes physical power-button response. Pixel telephony
reports two supported modems and allows DSDS, but only one was active. Calling
the standard ITelephony.switchMultiSimConfig(2) API writes the persistent dsds
configuration. Oppo components with one-slot caches crash during the live
switch; after a normal restart both SIMs load and both subscriptions are visible,
confirmed by the user. No profiles were erased or downloaded.

The first report described no service, but a subsequent user-initiated normal
call succeeds on dev21. Mobile data is still broken. Signal data is LTE while registration responses describe WCDMA.
Dev21 tests IOplusRIL.DEFAULT on panther, retaining existing standard Android HAL
operations and request tracking in place of optional OEM virtual-radio hooks.
It also supplies a fresh-install DSDS property default; persisted user choices
still take precedence. The WCDMA registration/LTE signal mismatch persists, so
the standard extension experiment does not establish the cause or a fix.

The candidate RIL class passes Android VM verification of two constructors and
449 methods in an isolated app_process; this does not establish modem function.
DEX round-trip, hidden-API preservation and full EROFS decode checks also pass.


The user selected the physical SIM for data testing. Standard ISub and
ITelephony APIs selected its subscription and enabled user data; no carrier
profiles were edited. Both the eSIM and physical Internet APN returned modem
setup failure 0x85, no network interface, and no Connectivity default network.
[T2 documents](https://spb.t2.ru/journal/article/how-to-set-up-internet)
the physical SIM's existing `internet` APN, so there is no basis
for replacing it merely because data fails. A later check reports the physical
SIM absent; reinsertion/confirmation is needed before further physical tests.

## Radio property labels prepared after dev21

The retained Pixel rild process repeatedly fails to read
`telephony.ril.silent_reset`, which resolves to default_prop on the donor.
Stock Pixel property contexts label it telephony_ril_prop and label
`telephony.TnNtn.image_switch` telephony_modem_prop. Both types and their scoped
access rules already exist in the retained vendor policy interface.
`scripts/stage_pixel_radio_properties.py` restores these two exact stock labels
without changing policy access rules. This corrects a demonstrated omission;
it is not evidence that the data failure is resolved. The matching Android
SELinux compiler links the full policy with neverallow checks enabled, and the
rebuilt system_ext image passes a full EROFS decode.

Dev22 flashes system_ext only, without wiping data, and boots successfully.
The on-device context file hash matches the staged file, getprop -Z resolves
silent_reset to telephony_ril_prop, SELinux remains enforcing, and the captured
startup window has no recurrence of the rild access error or Java fatal
exception. A deliberate shell getprop read is still denied by the stock scoped
policy; the modem permission was restored without exposing the property to shell.
The physical SIM still reports ABSENT and the eSIM LOADED. The current default
network is Wi-Fi; mobile data and settled radio registration remain unresolved.
A pending user question asks whether the physical card is still inserted.


## Dev23 app compatibility and follow-up investigation

The existing eSIM remains loaded but not registered after dev22. The user asked
to focus on eSIM; standard APIs select its existing subscription for data,
enable user data and request automatic network selection. The modem already
reports automatic selection. A normal airplane-mode cycle does not restore
registration. No profiles, carrier credentials or APNs were changed.

The temporary non-NR preference test is rejected by the Oppo framework before
it reaches the HAL, and the original mask is restored. This is separate from
the boot-time modem INTERNAL_ERR responses to allowed-network-type requests.
A request to map the eSIM to logical modem zero returns REQUEST_NOT_SUPPORTED;
the original mapping remains intact. Google and donor RadioConfig transaction
numbers and SlotPortMapping parcel field order match. No interface replacement
is justified by those checks.

Account Center opens com.heytap.msp.sdk.brand.BrandEnvActivity and displays
that it only runs on certain devices. Its unchanged MSP SDK hashes Build.BRAND
and accepts OnePlus, OPPO and realme, but rejects the current Google brand.
Dev23 adds a post-fork application-bind compatibility path in oplus-framework:
only system or updated-system packages com.oplus.account, com.heytap.browser
and com.heytap.speechassist retain the donor OnePlus brand inside their process.
The hardware guard remains panther. Global properties, manufacturer, model,
fingerprint, APK signatures and package permissions are unchanged.

Android 17 makes static final fields read-only through Field.set. The framework
uses the VM's resolved field base/offset and reference-store API for this one
process-local field; there are no hardcoded memory offsets or changes to Java
access checks. Nine isolated tests run the exact injection and original MSP
brand predicate, including exclusions for Google services and telephony. DEX
round-trip preserves the other 6,400 classes and 87,888 hidden-API flags. The
system image passes full EROFS decoding. Dev23 is flashed without wiping data
and boots with SELinux enforcing. Its installed JAR hash matches the verified
artifact, global ro.product.brand remains google, and the captured startup
window has no framework fatal marker or compatibility warning. Actual app
validation awaits the user PIN unlock.

Breeno's nickname step logs error 3000400, but the UI advances to the style page.
This is not established as the same local brand error or as a fix for remote AI
service eligibility. User account data stays private in local traces.

Smooth AOD has a separate hardware dependency. SystemUI queries Oppo's
IDisplayPanelFeature service, feature 217 (0xd9); bit 2 enables workshop/smooth
transition, bit 4 panoramic, and bit 8 all-day panoramic. The service is absent
on Pixel. The smooth path also sends panel state values 2/3 (10/11 for gallery
clock) to enter/leave panel-controlled AOD, so advertising the capability with a
no-op service would leave its display handshake incomplete. No feature flag or
panel capability has been enabled by this investigation. A software display
state adapter is still needed before exposing that option.


After dev23, PhoneSwitcher selects eSIM logical modem 1. RadioConfig's
SET_PREFERRED_DATA_MODEM 1 receives a successful response. The eSIM remains
loaded, so missing UI selection and an unaccepted preferred-data-modem command
are not the current registration failure. The physical card is still absent.


## Dev24 English resources

The update adds signed resource overlays for 138 packages and a Breeno asset
pack containing 27 translated display JSON/help files. Four protected packages
retain private SDK strings that their overlayable policies do not expose.
Formatting checks and nine host tests pass. The isolated Android loader test
confirms English asset lookup, original resource/dictionary preservation and
safe failure handling. The framework DEX round trip preserves the other 6,400
classes and all 87,888 hidden-API flags.

Both rebuilt EROFS images pass full decoding and AVB finalization without
filesystem changes. The private package retains 67,399,680 bytes of logical
partition headroom. System and system_ext flashed successfully without wiping
user data; product, vendor_boot and vbmeta are unchanged from dev23. Android reports boot complete with SELinux enforcing and all 138 English
overlays enabled. The installed framework/asset-pack hashes match their build
artifacts; global brand remains Google. A Breeno resource lookup resolves the
English AI Impressions title. Actual app UI checks await PIN unlock.


## Dev25 Breeno captions

After unlock on dev24, Breeno Settings has no Chinese text in its UI snapshot.
The home screen and drawer still use compiled input hints and canned server
greetings. Their selected caption strings are covered by a local exact-match
glossary. Conversation/history views are outside the adapter's allowlist.
Four additional bundled text-card labels are translated without modifying
action payloads. Eleven host checks and a temporary Android test app pass;
the app test confirms editor content and unselected/unmapped text are retained.

The adapter is a small app-local JAR loaded after the guarded Breeno asset
provider. It is not a boot-classpath addition or a background service. The
framework round trip preserves 6,400 other classes and 87,888 hidden-API flags.
Both rebuilt filesystems pass full decoding; the private package retains
67,280,896 bytes of partition headroom. Dev25 flashed without a wipe and reports boot complete with SELinux enforcing.
Installed framework, asset-pack and caption-JAR hashes match their verified
artifacts. The captured startup has no system-process fatal marker. Breeno UI
validation awaits the PIN unlock. A bounded shell diagnostic registers both
Google wake-up tilt and pickup sensors successfully; physical event capture
is still needed before changing wake behavior.


## Dev26–27 camera and haptics

Pixel Camera 9.8.102 installs unchanged. Restoring the original Pixel 7's
PIXEL_2019_EXPERIENCE and PIXEL_2022_EXPERIENCE declarations removes its local
compatibility rejection. The user confirms both rear and front photos save and
open. The donor Oppo Camera still fails in FeatureManager and remains stopped.

The system vibrator adapter maps selected named OEM effects to real Pixel
primitives and exposes software style/strength controls. Conversion and actual
patched-entrypoint tests pass. Dev27 corrects an injection placement error that
left the first dev26 conversion guard behind an earlier return. Runtime records
now show completed native primitives for Settings, SystemUI and three requests
from a normal test APK. Qualcomm/RichTap hardware is not advertised; HE pattern
playback is not implemented.

The fingerprint optical-type correction is active, but enrollment still returns
to Settings. Live startup tracing shows AuthService's Oppo-specific property
fallback adds a legacy sensor and selects HidlToAidlSensorAdapter. Pixel has no
such service; startup cleanup hangs and queues challenge requests. The next
system-only update selects the already running native AIDL service on panther.
No authentication, credential, biometric strength or template checks change.


## Dev28 native fingerprint routing

A panther-only AuthService initializer selects the declared native AIDL HAL.
The rebuilt services.jar changes one class, preserving 6,789 other classes and
89,590 hidden-API flags in its DEX. Other JAR members are retained unchanged.
The filesystem passes full decoding and AVB verification; partition headroom
is 67,268,608 bytes. The system-only flash completes without a data wipe.

On-device services.jar matches the verified SHA-256. Startup now runs the native
FingerprintStartUserClient, enumerates enrollments and completes both cleanup
requests successfully. The scheduler returns to idle with zero HAL deaths and
optical sensor type 3. Android reaches boot complete with SELinux enforcing.
A subsequent real Settings attempt generates a challenge and starts native
enrollment, then cancels without recorded acquisition or completion. SystemUI
uses its own Oppo sensor-type property lookup; the optical UI still needs
validation and adaptation. Enrollment/authentication are not yet verified.
Temporary fingerprint verbose logging was restored after capture.


## Dev29 optical fingerprint overlay

The user confirms that dev28 enrollment has no on-screen target. ColorOS routes
UDFPS requests to an Oppo drawing handler gated by an absent sensor-type
property. The APK also retains Android's standard overlay and native
refresh-rate provider. A panther/SystemUI-only framework hook selects those
existing branches after real optical properties and the provider initialize.
The helper has bounded initialization retries and no persistent background task.

The isolated test uses the installed SystemUI classes and verifies guards plus
property/provider preservation. The framework DEX audit preserves 6,921 other
classes and 84,631 hidden-API flags; other existing JAR members remain unchanged.
Full filesystem decode and AVB checks pass. The system-only flash retains data
and 67,203,072 bytes of logical partition headroom. Android reaches boot complete
with SELinux enforcing, and the installed framework hash matches the build.
SystemUI logs successful selection of its Android optical overlay and native
display-mode provider. The user confirms scanning works; the service records
one enrolled fingerprint and one successful authentication, with zero HAL
deaths. There is still no visible placement marker. Dev30 prepares that marker
using the existing icon and HAL coordinates, plus stronger upper-slider haptics.


## Dev30 placement marker and haptic strength

The Android touch overlay does not draw an enrollment icon itself. On its
native shown event, the helper adds SystemUI's existing fingerprint drawable
at the HAL sensor bounds. The icon does not handle touches or take focus; it
is removed with the native overlay. Coordinate checks cover all four rotations
and preserve the original bounds.

Touch strength gains extra amplitude in the upper half of the slider. Primitive
scales are capped at the native maximum of 1.0; the lower half, mute, non-touch
strengths and standard Android effects retain their behavior. The conversion
test covers these limits and the earlier effect/exclusion cases. Only the
helper DEX changes in oplus-services.jar; existing service DEX files are identical.

The combined system image passes full decoding and AVB verification and flashes
without a wipe. Android reports boot complete with SELinux enforcing. Both JAR
hashes match the verified artifacts; the enrolled fingerprint is retained and
HAL deaths remain zero. SystemUI selects its Android optical overlay. Visual
marker attachment is confirmed by the live helper log, and the service records
two successful post-update authentications with zero HAL deaths. Actual gesture
records finish at LOW_TICK scale 0.76. Visual position and perceived strength
await user confirmation.
