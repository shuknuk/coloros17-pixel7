# OEM Camera stability investigation

Keep the baseline intact. The dev15 crash loop and dev25 FeatureManager failure in the repo predate this candidate. No saved fatal stack trace was available in the reviewed project material. A speculative null guard could hide the first actionable failure.

## Evidence from the staged build

* The staged and donor OplusCamera.apk both hash to `d048384ed3dbef0abdf6236be0fa4478640db33ede0e2fe83ad4504b1f9a7228`. Its application is `com.oplus.camera.MyApplication`. Its manifest lists `com.oplus.camera.unit.sdk` as optional. Both staged SDK JARs match the hashes in `scripts/stage_camera_sdk.py`. The main JAR defines `com.oplus.ocs.camera.appinterface.adapter.CameraAdapterUtils`, and `panther-camera-sdk.xml` registers it. Confirm actual class loading from the package dump if the old missing-class exception recurs.
* All direct ELF dependencies of the 37 packaged arm64 libraries matched a filename in the APK or staged userspace tree. This check cannot establish linker namespace access, ABI compatibility, dynamic loads, or HAL compatibility.
* Camera's `smali/gb/x0.smali` identifies itself as FeatureManager.java. Its method `f` handles a missing temporary map by logging `doActionWhenModeExit, mTempFeatureMap is null!!` and returning. Its method `p` returns a map lookup that may be null. A caller stack is needed to locate an actual dereference. The warning alone is insufficient.
* The manifest exports EntryProvider under `com.oplus.camera.entry`. SystemUI's `OplusSwitchCameraPreviewStartable.updateCameraPreviewStatus` can acquire this provider for preview pause/resume. The server policy `StrategyVolumeKeyLaunchCamera` also references the OEM component. Neither static route establishes the caller responsible for repeated starts. No BOOT_COMPLETED receiver appeared in the app manifest.

## Check after an approved flash

Record an untouched idle interval before opening either camera. Preserve AndroidRuntime, ActivityManager and crash buffer output with timestamps and PIDs. Compare process start reasons with fatal stacks and process deaths. If repeating, isolate the first complete cause chain and the component immediately preceding each restart. Check for native tombstone summaries separately. A repeated start without a fatal block does not establish a crash loop.

From the repo root, run the following against a private, already saved threadtime or epoch log. The script never invokes ADB or writes files.

```sh
python3 experiments/preflash/stability/camera_report.py .local/research/camera.log
python3 experiments/preflash/stability/test_camera_report.py
```

Counts are observations in the supplied file. Only complete Java fatal headers with a matching process and PID are attributed. Missing tags, rotated buffers, native crashes, or a truncated trace can yield zero. The summary omits exception messages. Keep raw logs and any reports inside ignored private storage.
