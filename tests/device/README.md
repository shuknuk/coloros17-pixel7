# Device compatibility checks

`GestureCompatibilityTest.java` checks a candidate `oplus-services.jar` in a
separate `app_process` process. It creates an isolated extension instance without
system-server initialization and calls only its effect-conversion method. It
does not submit vibrations or change the running system service.

Compile with Android SDK 36 and Java 17, convert the class with `d8`, and package
`classes.dex` into a JAR. Push that JAR and the candidate service JAR to
`/data/local/tmp`, then run:

```sh
adb shell 'CLASSPATH=/data/local/tmp/pixel-gesture-test.jar:/data/local/tmp/pixel-gesture-oplus-services.jar:/system/framework/services.jar:/system/framework/oplus-framework.jar app_process /system/bin dev.coloros.panther.GestureCompatibilityTest'
```

The eleven checks cover navigation and Recents waveforms, the donor keyboard's
35 ms feedback, and negative cases for other callers, usage, duration, repeat,
custom amplitude and predefined effects. Navigation and Recents become native
clicks; the keyboard pattern becomes a native tick. Remove the two temporary
JARs after testing.

`PowerKeyTelemetryTest.java` checks the two Pixel telemetry guards in an
isolated Android process. Compile/package it the same way, push its JAR and the
candidate `oplus-services.jar`, then run:

```sh
adb shell 'CLASSPATH=/data/local/tmp/pixel-power-key-test.jar:/data/local/tmp/pixel-power-key-oplus.jar:/system/framework/services.jar:/system/framework/oplus-framework.jar app_process /system/bin dev.coloros.panther.PowerKeyTelemetryTest'
```

It sends no key events. The 200 calls must complete within one second; this
checks the Java guards, not the native input-reader configuration. Remove both
temporary JARs afterward. Physical-key timing must be tested separately.

`OppoAppBrandTest.java` checks the app-brand injection against the unchanged
Account Center MSP SDK in an isolated process. Generate `BrandProbe.smali` from
`patch_pixel_oppo_app_brand.INJECTION`, replacing its `p1` parameter with `p0`,
inside a public static `apply(ApplicationInfo)V` method with five locals. Assemble
that helper with apktool. Compile the test with the Android SDK and Java 8 target,
then merge its class and the helper DEX with `d8 --min-api 29`. Push the resulting
test JAR and the original Account Center APK, then run:

```sh
adb shell 'CLASSPATH=/data/local/tmp/oppo-brand-test.jar app_process /system/bin dev.coloros.panther.OppoAppBrandTest /data/local/tmp/oppo-brand-sdk.apk'
```

The nine cases cover system preloads, signed updates, non-system installations,
Google services, telephony, similar package names, null application info and
other hardware. Each case runs the original MSP brand predicate. Only the three
selected preloads on panther receive OnePlus as their process-local brand.
Manufacturer and model must remain unchanged. This does not test account
authentication, remote AI eligibility or an actual app launch after flashing.
The helper restores its own process fields afterward. Remove both temporary
files when finished.


`BreenoAssetLoaderTest.java` checks the English asset loader in an isolated
Android process without starting Breeno. Generate `AssetProbe.apply(Application,
String)` from the exact injection in `patch_pixel_breeno_assets.py`, replacing
only the production asset-pack path with its second argument. Compile the Java
test and merge its DEX with the assembled helper, as above. Run with the signed
asset pack in `/data/local/tmp`:

```sh
adb shell 'CLASSPATH=/data/local/tmp/breeno-asset-test.jar app_process /system/bin dev.coloros.panther.BreenoAssetLoaderTest /data/local/tmp/breeno-english-assets.apk'
```

The test verifies English fallback assets, access to the original Chinese help
page, unchanged app resources and command dictionaries, and safe handling of
null/wrong apps, non-system installs, missing files and invalid APKs. It does not
exercise WebView or server responses. Remove both temporary files afterward.


`BreenoCaptionsTest.run(Context)` should run from a temporary Android Activity
compiled with `rom/localization/java/dev/coloros/panther/BreenoCaptions.java`.
Use a manifest query for `com.heytap.speechassist` so the test can create its
resource context. No permissions are needed. This checks named captions, editor
hints, untouched editable/unselected/unmapped content, repeated application
and traversal limits. Use a normal app process: standalone app_process does
not receive the donor's normal font initialization. Remove the test APK after
the run. The test does not send a chat message or change user account data.


`WakeSensorProbe.java` is a bounded, read-only diagnostic for the next gesture
check. Compile and package with d8 as above, then run through app_process. It
registers the wake-up tilt and pickup sensors for 30 seconds and reports only
registration status and event values. It changes no gesture settings, holds no
wake lock and requests no screen wake. Physically lifting the phone during
that interval is required to evaluate the sensor path. Remove its JAR afterward.


`PixelHapticsTest.java` checks primitive conversion, named effects, standard and
unknown-effect exclusions, mute, repeat remapping and strength buckets.
`OHapticsEntryTest.java` exercises the candidate extension methods through an
isolated child-first loader. Neither submits vibrations. Build them against the
Android/OEM framework and helper, then package using d8 as above.

`OHapticsServiceProbe.java` reads the running `linearmotor` service's style and
strength getters. It deliberately does not submit vibrations: shell app_process
cannot supply normal app attribution for this OEM client.

For actual playback, compile `haptics-app/TestActivity.java` against android.jar,
package its DEX with `haptics-app/AndroidManifest.xml`, align and sign the APK
with a disposable test key. Install and start
`dev.coloros.panther.hapticstest/.TestActivity`. It requests three short OEM
effects and finishes. Verify all three requests finish as native primitives in
`dumpsys vibrator_manager`, with the test package's UID, and check
`PixelHapticsLiveTest` for errors. A successful request alone does not establish
motor playback. Uninstall the test APK after checking.


`PixelUdfpsOverlayTest.java` loads the installed SystemUI APK in a separate
process, allocates isolated controller objects and checks the optical overlay
routing helper. It checks null/incomplete inputs, non-optical sensors,
repeat application and preservation of the native properties/display provider.
Build it with `rom/fingerprint/java/android/hardware/fingerprint/PixelUdfps.java`
and package both DEX outputs using d8. Run through app_process with the test
JAR and the installed oplus-framework.jar on CLASSPATH. Pass the test JAR path
as its first argument; its child-first helper loader tests the candidate even
when an older helper is already on the boot classpath. It also checks marker
geometry for all four rotations and unchanged source bounds. These isolated objects
never register an overlay or access a biometric HAL. Remove the test JAR after
running it; verify enrollment separately on the actual Settings screen.
