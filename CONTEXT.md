# ColorOS 17 Pixel 7 (`panther`) — Handoff Context

> **Purpose:** Complete state & handoff document so another agent (e.g., Codex) can pick up immediately without re-discovering the environment or repeating work.

---

## 1. Project & Device Overview
- **Repository:** `/Users/shuknuk/Developer/coloros17-pixel7` (branch `main` at `30abb48` + local patch/test additions).
- **Target Device:** Google Pixel 7 (`panther`, serial `2A181FDH200BDU`), **secondary test device with no SIM**.
- **ROM Base & Donor:**
  - Hardware base: Pixel 7 Android 17 Beta (`panther_beta-dp11.260918.006-factory-a2f235d7.zip`)
  - Userspace donor: OnePlus 13 CN (`PJZ110_17.0.0.103(CN01)`)
- **Current Device State:** Currently booted on Nothing OS (`C5.0-260924-2115`). **The new ColorOS 17 candidate images have NOT been flashed yet.**

---

## 2. Strict Safety Rules (DO NOT VIOLATE)
1. **No autonomous live device mutations:** Never run `fastboot flash`, `fastboot erase`, `fastboot -w`, `fastboot set_active`, `adb reboot`, `pm disable`, or `settings put` without explicit user approval for that step.
2. **Never touch critical Pixel 7 partitions:** `bootloader`, `bl1`, `bl2`, `abl`, `gsa`, `ldfw`, `radio`, `boot`, `init_boot`, `vendor`, `vendor_dlkm`, `system_dlkm`, `dtbo`, or any Slot B (`*_b`) partition.
   - Only `system_a`, `system_ext_a`, `product_a`, `vbmeta_a`, and `vendor_boot_a` (patched via `scripts/patch_vendor_boot.py` for EROFS fstabs) are flashed.
   - Stock `vendor_boot` SHA-256 for rollback: `a06f232c70289a8c33597198197d99b23b2983097decec1ef7665fa1f13e8663`.
3. **Keep `.local/`, images, keys, and device logs out of Git.**
4. **Remote server isolation:** If using the user's remote Linux build server, keep all work strictly inside the dedicated project directory. (Ask the user for the SSH host/credentials if you need to reconnect.)

---

## 3. Environment & Ready-to-Flash Images

### Mac Local (`/Users/shuknuk/Developer/coloros17-pixel7`)
- **`fastboot`:** `.local/tools/platform-tools/` (`34.0.5-10900879`).
- **Unit tests:** `python3 -m unittest discover -s tests -v` — **22/22 passing**.
- **Verified candidate images in `.local/candidate/images/` (`shasum -a 256 -c SHA256SUMS` all `OK`):**
  - `product.img`: `39f26215b0a7270ba5ffeae77e76c95260d9cdfb45e6c657c2b8c7486b6836fe`
  - `system.img`: `289077797e8f493d6f053e761bdc529012bf84e6fe6db6f285d1c777166b18fe`
  - `system_ext.img`: `e948c4e60796a8e9b4ceb5d79e8f2175b8ed3ad9af87b7b7a8c6ac504261099d`
  - `vbmeta.img`: `b7595662d04a9b7e01a02ef3d1554f87065c19598ea899dd2eaf12252a51cad0`
  - `vendor_boot.img`: `441c563c75f4cbbab1c0fdc1ebbe70d45d6b4a8aefa2af7fa78fba09465f3562`

### Remote Build Server (`coloros17-pixel7/` build directory)
- **Toolchain (`.local/tools/` & `.local/py312/`):** `erofs-utils 1.8.5` (`mkfs.erofs`, `fsck.erofs`, `dump.erofs` with `lz4hc`), `apktool 2.12.1` (`apktool.jar`) & `3.0.3`, `dexdump`, `aapt2`, `zipalign`, `d8`, `apksigner`, `avbtool.py`, `payload-dumper-go`, Python `3.12.16`.
- **Staged trees & outputs:**
  - `.local/pixel_images/` (extracted `DP11.260918.006` images)
  - `.local/donor_tree/` (extracted `PJZ110_17.0.0.103(CN01)` tree)
  - `.local/work/build_tree/` (fully patched tree)
  - `.local/work/final_jars/` (rebuilt `framework.jar`, `oplus-framework.jar`, `services.jar`, `oplus-services.jar`, all `dexdump -c` + hidden-API verified)
  - `.local/out_images/` (built & `avbtool verify_image`-verified images matching `.local/candidate/images/`)

---

## 4. Live Device Baseline (Captured Read-Only on Nothing OS `C5.0-260924-2115`)
- **Audio:** `AudioOut_D` 48000 Hz `PCM_FLOAT`; `A2dpOffloadEnabled: false`.
- **Haptics:** `Default HAL Vibrator`, resonant freq `143.01 Hz`, `hapticChannelMaxAmplitude=0.335`.
- **Sensors:** `22` (Tilt), `25` (Device Pickup), `131087` (Quick Pickup), `131083` (Proximity Gated Single Tap).

---

## 5. Fixes Already Built Into `.local/candidate/images/` (Offline-Verified)

### Framework JARs (`dexdump -c` + hidden-API flags preserved)
- **`framework.jar`:**
  - `scripts/patch_boost_framework.py`
  - `rom/fingerprint/java/android/hardware/fingerprint/PixelUdfps.java` (`coreLayoutParams.type = 2009` `TYPE_KEYGUARD_DIALOG`, `onUiEvent(2)` target removal)
- **`oplus-framework.jar`:**
  - `OplusFingerprintSupportUtils.getFingerprintType() = 3` on `panther`
  - `OplusActivityThreadExtImpl.hookBindApplication` (`OnePlus` brand retention for `com.oplus.account`, `com.heytap.browser`, `com.heytap.speechassist`)
  - `OplusActivityThreadExtImpl.hookApplication` (attaches `/system_ext/etc/pixel-localization/BreenoEnglishAssets.apk` for `com.heytap.speechassist`)
- **`services.jar`:**
  - `PixelOemSharedUidBridge` (`scripts/patch_services.py`, 58 trust-boundary checks)
  - `WakeGestureListener` fallback from absent sensor `23` to Pixel pickup sensor `25` (`scripts/patch_pixel_wake_gestures.py`)
  - `MobileRadioPowerStatsCollector` NPE fix (`valueAt`, `scripts/patch_modem_power_stats.py`)
  - `AuthService.<clinit>` native AIDL fingerprint routing (`AIDL_SUPPORT = true` on `panther`)
  - `DreamManagerService.startDozingInternal` initial doze handoff (`UNKNOWN -> OFF` on `panther`)
- **`oplus-services.jar`:**
  - `OplusBatteryService` `notifycode=-1` suppression (`scripts/patch_pixel_charger_notify.py`)
  - `NfcExtnsService` non-blocking (`scripts/patch_oplus_nfc.py`)
  - `O-Haptics` (`scripts/patch_pixel_ohaptics.py` & `rom/haptics/java/com/android/server/vibrator/PixelHaptics.java`): restores `VibrationSettingsExtImpl.mIsLinearMotorVibratorSupported = true` on `panther` and scales primitive strength (`touchGain = 2.2f`, capped at `1.0f`)
  - `TheiaUtil` power-key telemetry bypass (`notePowerkeyProcessStagePoint` / `notePowerkeyProcessEvent` early return on `panther` to eliminate 5-second power button stall)
- **`QPerformance.jar`:**
  - `perfGetFeedbackExtn` fallback on `panther` (`scripts/patch_qperformance.py`)

### Overlays, Apps, Audio, Localization & System Config
- **Audio & BT (`scripts/patch_pixel_audio_bt.py`):** Replaced donor `audio_effects.xml` with Pixel's `vendor/etc/audio_effects.xml`, stripped `audiox_support`/`audioeffect_support`/`route_strategy`, dropped incompatible `audiox_merge`/`spatializer_type=oplus`/`a2dp_aac_abr`/`lhdcv5` props, set `persist.bluetooth.a2dp_offload.disabled=true`.
- **Overlays (`system_ext/overlay/`):**
  - `PixelCapsuleOverlay.apk` (`capsule_height = 32.0dip` for live-activity pill)
  - `PixelFrameworkOverlay.apk` (`config_dozeTapSensorType=com.google.sensor.single_touch`, `config_quickPickupSensorType=com.google.sensor.quick_pickup`, `config_dozePickupGestureEnabled`, `config_dozePulsePickup`, `config_dozeWakeLockScreenSensorAvailable`)
  - `PixelStatusBarOverlay.apk` + `PixelOplusCornersOverlay.apk` + cutout (`506,34:574,102`) + density (`420` dpi)
- **CN → Global English & Debloat:**
  - `138` English localization overlays (`built: 138, blocked: 4, failed: 0`)
  - `BreenoEnglishAssets.apk` (`system_ext/etc/pixel-localization/BreenoEnglishAssets.apk`, 27 files / 1,937 nodes)
  - `ro.product.locale=en-US` in `scripts/assemble.py`
  - `42` CN `my_stock` apps excluded via `rom/optional-preloads.json` (keeping `Instant`, `InstantService`, `AIMemory`, `ColorDirectService` for Quick App widgets & Breeno Touch/Memory)
- **Custom Tweaks (`system_ext/priv-app/PixelTweaks/PixelTweaks.apk`):** `rom/tweaks/` — toggles Google Circle to Search vs Breeno Touch on navbar hold, Breeno Touch/Memory, and O-Haptics strength/style.
- **Installer, Camera SDK, Media, Misc:**
  - Replaced `OppoPackageInstaller` with `GooglePackageInstaller.apk` (from `panther_beta-dp11.260918.006`, `apksigner verify` passed) + `privapp-permissions-pixel-installer.xml`
  - Staged Camera SDK JARs (`com.oplus.camera.unit.sdk.jar`, `adapter.jar`, `panther-camera-sdk.xml`)
  - Selected Pixel `media_profiles_V1_0.xml` (`scripts/patch_media_profiles.py`)
  - Removed alert slider (`scripts/stage_pixel_no_alert_slider.py`)
  - Staged Mac `adbkey.pub` (`scripts/prepare_debug_adb.py`)
  - Patched `vendor_boot.img` (`scripts/patch_vendor_boot.py`, 534 entries preserved)

---

## 6. Remaining Open / Runtime-Only Items
1. **Seamless AOD ↔ Lock Screen (`IDisplayPanelFeature` feature `217`):** Needs `SmoothTransitionController` software adapter per `docs/aod-investigation.md` using live ColorOS doze/suspend timing.
2. **Wallpaper & style screen contrast:** `ColorModeFragment` / `ScreenColorSpaceController` located in `Settings.apk` (decoded on the remote build server under `.local/decoded/Settings/`), needs live UI dump to inspect.
3. **Hardware/HAL-limited:**
   - **Reverse Wireless Charging:** Pixel `vendor.img` uses `vendor.google.wireless_charger`; ColorOS Settings has no client.
   - **Face Unlock:** Pixel 7 has no `android.hardware.biometrics.face` HAL in `vendor/etc/vintf/manifest.xml`.
   - **OEM Camera (`com.oplus.camera`):** Incompatible with Pixel camera HALs; Pixel Camera (`9.8.102`) works via `panther-pixel-camera.xml`.
4. **Deprioritized by user:** Mobile data / SIM (`0x85`) and Play Integrity / bootloader relocking.

---

## 7. Next Immediate Steps (Once User Approves Flashing)
1. Confirm the Pixel 7 (`2A181FDH200BDU`) is plugged in and user approves rebooting to bootloader / flashing.
2. Flash **only** `vendor_boot_a`, `vbmeta_a`, `system_a`, `system_ext_a`, `product_a` from `.local/candidate/images/` (using `.local/tools/platform-tools/fastboot`, Slot A only, never touching critical partitions or Slot B).
3. Boot ColorOS 17, verify ADB, and capture live `logcat` / `dumpsys` (`media.audio_flinger`, `vibrator_manager`, `sensorservice`, `SurfaceFlinger`, `window`, `display`, `uiautomator`) to verify all offline fixes and gather timing/UI data for Seamless AOD (`217`) and Wallpaper & style contrast.
