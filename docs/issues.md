# ColorOS hardware issues

Reported after dev9 and retested on dev12. Sound and corner masks are confirmed
working by the user. Other changes require the checks listed below.

| Issue | Evidence and next check |
| --- | --- |
| Early framework restarts | Dev8 system-server crash in Qualcomm Performance callback was patched in dev9. Follow-up framework guard skips the absent Qualcomm backend on panther and retains existing defaults. DEX round trip verifies 7,909 other classes and 99,872 hidden-API flags unchanged. Directly crashing Qualcomm workload-classifier preload excluded from the next system_ext image. Dev12 also restarts in MobileRadioPowerStatsCollector: a size-bounded SparseArray loop uses get(index) instead of valueAt(index), passing null to getStateRxTime. A checked one-call correction is being prepared; stress/idle verification remains open. |
| Black corners and misplaced status bar | System UI loads OnePlus corner graphics from the Oplus framework, creating 330 px masks despite Android radii of 47/48 px. Dev10 lookup proves density-specific donor graphics beat the initial nodpi overlay. Replacement vectors now use anydpi-v21. A cutout-emulation overlay displaced the camera hole in dev9; fresh dev10 has the Pixel cutout. Dev12 selects the replacement vectors; user confirms the black corners are gone. Status icons remain misplaced: Oplus uses donor camera-hole coordinates 679,39:761,121. Dev13 changes both property definitions to the Pixel cutout bounds 506,34:574,102; pending runtime check. |
| Control-centre scaling | Fixed late product density from 640 to 420 dpi. Dev10 reports physical density 420 with no forced-density override; display is 1080 × 2400. Control-centre layout still needs visual testing. |
| App installation fails after scanning | Staged the signed Android 17 installer from the working Nothing installation, with its existing privilege allowlist, in place of the OEM frontend. No shared UID or required library dependency. Package signature checks unchanged. Standard frontend opens. ADB install also stalls in an OEM approval hook whose frontend was removed. Dev13 removes its optional feature declaration; Android verification stays enabled. Completed installations remain unverified. |
| No sound | Donor audio-policy loader searches `/my_product/etc` before `/vendor/etc`; its donor XML lacks a primary speaker module. Follow-up product build removes that override so the retained Pixel policy can be selected. Dev12 selects the vendor policy and exposes the primary output. User confirms sound works. |
| SIM detected but cannot be enabled | Dev9 phone process survives, SIM reports LOADED; this does not prove radio activation, calls or data. User reports an unusable toggle, a phantom SIM 1 and missing eSIM. Stock LPA apps were staged without their eUICC hardware declarations; dev13 adds the two original Pixel XML files. Radio activation, calls and data remain broken/unverified. |
| Incomplete O-Haptics | Donor declares Qualcomm, RichTap and Oplus vibrator interfaces absent on Pixel. Removing eight unsupported declarations produces generic buzzing and hides O-Haptics, confirmed by the user. This fallback is incomplete. Work is underway to retain Android predefined effects and provide compatible settings/effect translation before restoring OEM UI capabilities. |
| Power button delay | Still present per user. Injected sleep takes roughly 600–900 ms to reach OFF, then transitions through DOZE; wake is much quicker. Investigate display/doze policy and physical-key timing separately. |
| Bluetooth disconnects with screen off | Compare working Bluetooth/audio settings; capture disconnect reasons and power/freezer state during idle. |
| Breeno and AI reject device | Establish whether rejection is local capability detection, missing services or remote eligibility before changing it. |
| OEM camera crashes | Missing OCS camera SDK classes remain unresolved. Force-stopping it during dev9 diagnosis was temporary. |

Working Nothing audio, power, vibrator and display dumps are retained privately
under `.local/research/nothing-baseline/`; they may contain personal device data.
