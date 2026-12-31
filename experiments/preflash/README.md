# Pixel 7 display trials

These experiments are excluded from image assembly. Keep the verified baseline for the first boot.

## Capture after an approved flash

From the repo root run `python3 experiments/preflash/capture.py` with the authorized test Pixel connected. Follow the prompts manually. The script checks the serial, panther device name and Wallpapers package. It reads filtered logcat and service snapshots without clearing logs or changing settings. Keep the private output under `.local/research/`. Window and layer dumps may identify apps or personal content.

Compare the baseline, personal and returned snapshots. Check the foreground component first. For com.oplus.wallpapers.personal.PersonalActivity, compare colorMode, dataspace and HDR headroom against HdrWindowHelper success, skip or failure messages. A missing message alone proves nothing. The base activity can request wide gamut independently. If only the page changes, inspect PersonalTheme and PersonalActivity.T0 background selection before touching display policy.

For AOD compare the initial UNKNOWN to OFF handoff, dream readiness, clock events, DOZE, DOZE_SUSPEND and wake. The markers date each dump, not the physical button press. Sequential dumps cannot measure frame timing. Missing frame or clock signals require further tracing before choosing a timeout. Repeat without USB power for an eventual idle measurement.

## HDR trial on the build server

From the project root with the experiment source available, use a fresh private output directory.

```sh
trial=$(mktemp -d .local/research/hdr.XXXXXX)
wp=.local/donor_tree/my_stock/priv-app/Wallpapers/Wallpapers.apk
python3 experiments/preflash/hdr_trial.py "$wp" "$trial/hdr.dex"
.local/tools/dexdump -c "$trial/hdr.dex"
python3 experiments/preflash/hdr_trial.py --restore "$trial/hdr.dex" "$trial/restored.dex"
unzip -p "$wp" classes6.dex | cmp - "$trial/restored.dex"
```

Only the exact donor classes6.dex is accepted. Three nops replace the void HdrWindowHelper.a(Window) invocation in PersonalActivity.onCreate. The DEX header signature and checksum are recomputed. This is a standalone DEX, not an installable or signed APK. Replacing an APK member invalidates the donor signature. Resolve signing and package compatibility before considering deployment. Do not change global WCG or HDR settings.

## AOD model

Run from the repo root.

```sh
out=$(mktemp -d .local/aod.XXXXXX)
javac --release 11 -d "$out" experiments/preflash/AodTrial*.java
java -cp "$out" AodTrialTest
python3 experiments/preflash/test_capture.py
```

The model emits proposed actions only. A future integration needs a serialized callback queue, deadline timer, token-scoped frame and clock signals, ordinary doze fallback and cancellation of pending actions on wake. The wake action hands control back to stock. It does not animate the reverse transition. The model neither emulates feature 217 nor changes advertised capabilities. SmoothTransitionController.init resets gotoDozeWithOff after capability initialization. OplusDozeServiceExImpl forwards only while dozing. Preserve the existing initial blanking guard until both directions have been measured.

## Power, reverse charging and wake gestures

Run `python3 experiments/preflash/power_probe.py` after an approved ColorOS boot. It selects the test serial and checks panther and the OEM Battery package. It saves two private snapshots under .local/research with no ADB polling between them. Reconnect to the same device after an uninterrupted screen-off period. Keep the battery range, network, temperature and duration similar across trials. Compare ordinary AOD on and off in separate runs if available. The script never toggles settings or resets counters. Reconnecting USB itself wakes the phone and can affect charging statistics. Check for resets and compare on-battery time, wakeup counts and suspend durations before interpreting charge loss. An absent log tag or restricted dump is inconclusive.

### Reverse charging

The staged Battery.apk exposes WirelessReverseChargingActivity and WirelessReverseControService. In t6/n.smali, D4 writes wireless_reverse_charging_state while B4 invokes OplusBatteryManager.setWirelessTXEnable(String) with 1 or 0. In the final oplus-services.jar, OplusBatteryServiceFeature.setWirelessTXEnable returns early if ensureConnect cannot obtain vendor.oplus.hardware.charger.ICharger/default. A stored toggle can disagree with hardware state.

The stock Pixel system_ext SystemUIGoogle APK has a multi-header DEX. Full dexdump disassembly shows IWirelessCharger/default under vendor.google.wireless_charger, isRtxSupported (0x129dd16), registerRtxCallback (0x129f148) and setRtxMode (0x129d388). The Pixel controller also tracks thermal, USB, power saver, NFC conflicts and timeouts. A service listing only establishes visibility to shell. Require actual capability, access from the intended process and status feedback before considering a bridge. Preserve shutdown safeguards and handle disconnected clients. Never infer transmitter state from the OEM preference.

### Gesture routing

Compare Secure oplus_customize_gesture_wake_up_arouse with wake_gesture_enabled and window policy mWakeGestureEnabledSetting. OplusGestureUI uses wake-up tilt type 22 with fallback 65611 and checks for zero in the first value. PhoneWindowManager separately gates WakeGestureListener, whose staged patch falls back from 23 to pickup 25. The Settings LiftToWakePreferenceController still queries 23. Inspect registered clients while the phone is asleep when possible. USB reconnection can remove a one-shot registration, so an empty post-wake snapshot alone proves nothing. Avoid enabling both paths blindly.

For double tap, compare doze events with the OEM screen-off gesture dispatcher and OplusBlackScreenGestureDoubleTapController.onDoubleClick. The single-touch resource mapping does not establish delivery to the OEM recognizer. Test one tap, two taps and proximity covered separately.

### Idle audit

AodUpdateManager schedules exact alarms including UPDATE_TIME, WAKEUP_TIME and HIDE_TIME. Compare delivered wakeups rather than pending entries. CameraActuatorPowerMode normally schedules release after vibration completion. Check the active lock duration after an interrupted long effect in a separate trial. LinkPowerService's repeating alarm is non-wakeup and the USB VDM retry path is bounded. No leak established.

Run offline tests with `python3 -m unittest discover -s experiments/preflash`.
