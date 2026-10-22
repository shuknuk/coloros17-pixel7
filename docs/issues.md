# ColorOS hardware issues

Reported after dev9. The phone is currently back on Nothing OS; the next
ColorOS flash must use a complete, verified image set. No fixes below are
considered complete solely because they build.

| Issue | Evidence and next check |
| --- | --- |
| Early framework restarts | Dev8 system-server crash in Qualcomm Performance callback was patched in dev9. Follow-up framework guard skips the absent Qualcomm backend on panther and retains existing defaults. DEX round trip verifies 7,909 other classes and 99,872 hidden-API flags unchanged. Directly crashing Qualcomm workload-classifier preload excluded from the next system_ext image. Pending runtime stress/idle checks. |
| Black corners and misplaced status bar | System UI loads OnePlus corner graphics from the Oplus framework, creating 330 px masks despite Android radii of 47/48 px. Dev10 lookup proves density-specific donor graphics beat the initial nodpi overlay. Replacement vectors now use anydpi-v21. A cutout-emulation overlay displaced the camera hole in dev9; fresh dev10 has the Pixel cutout. Pending updated mask and status-bar checks. |
| Control-centre scaling | Fixed late product density from 640 to 420 dpi. Dev10 reports physical density 420 with no forced-density override; display is 1080 × 2400. Control-centre layout still needs visual testing. |
| App installation fails after scanning | Staged the signed Android 17 installer from the working Nothing installation, with its existing privilege allowlist, in place of the OEM frontend. No shared UID or required library dependency. Package signature checks unchanged. Pending runtime installation test. |
| No sound | Donor audio-policy loader searches `/my_product/etc` before `/vendor/etc`; its donor XML lacks a primary speaker module. Follow-up product build removes that override so the retained Pixel policy can be selected. Pending runtime routing and playback checks. |
| SIM detected but cannot be enabled | Dev9 phone process survives, SIM reports LOADED; this does not prove radio activation, calls or data. Capture Settings and radio logs on the next test. |
| Incomplete O-Haptics | Donor declares Qualcomm, RichTap and Oplus vibrator interfaces absent on Pixel. The inspected OEM haptic provider has standard waveform/null fallbacks when those declarations are absent. Follow-up product build removes eight declarations across two XML files. Pending vibration and UI checks. |
| Power button delay | Measure input-to-wake/sleep timing after framework crash fixes. |
| Bluetooth disconnects with screen off | Compare working Bluetooth/audio settings; capture disconnect reasons and power/freezer state during idle. |
| Breeno and AI reject device | Establish whether rejection is local capability detection, missing services or remote eligibility before changing it. |
| OEM camera crashes | Missing OCS camera SDK classes remain unresolved. Force-stopping it during dev9 diagnosis was temporary. |

Working Nothing audio, power, vibrator and display dumps are retained privately
under `.local/research/nothing-baseline/`; they may contain personal device data.
