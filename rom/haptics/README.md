# Pixel haptics adapter

`PixelHaptics.java` translates 36 named OEM effects and framework feedback IDs
300–309 at the system vibrator boundary. Pixel 7 supplies native tick, click,
rise/fall and related primitives; it does not supply the donor Qualcomm or
RichTap interfaces. Unknown effects and ordinary Android effects retain their
original path. This is a software translation, not a RichTap HE player.

The adapter observes OEM touch strength and style settings without polling.
It keeps OEM strength values separate from Android intensity buckets, preserves
repeat indices in mixed effects, and applies a narrow fallback for the donor
keyboard and navigation waveforms. Standard vibration policy still applies.

Build the helper against the Android framework containing the OEM segment
classes, convert it with d8, then use `scripts/patch_pixel_ohaptics.py` with the
pinned original JAR and decoded sources. The patch audits other classes and
hidden-API flags after assembly. `scripts/stage_pixel_hardware.py` stages the
result and software feature declarations.

`tests/device/PixelHapticsTest.java` checks conversions and exclusions;
`OHapticsEntryTest.java` checks the actual patched extension methods in an
isolated process. End-to-end playback must come from a normal APK with VIBRATE
permission and matching UID/package attribution. An app_process shell test
cannot impersonate the Android package for AppOps. On dev27, three normal-app
requests and actual Settings/SystemUI feedback finish as native primitives in
`dumpsys vibrator_manager`.

The upper half of the touch-strength slider now has extra gain, with each
primitive capped at its native 1.0 scale. The lower half and non-touch strengths
retain their original mapping. This changes primitive amplitude, not waveform
duration or hardware limits. `update_pixel_haptics_helper.py` replaces only the
helper DEX in the verified dev27 service JAR and checks other members unchanged.
