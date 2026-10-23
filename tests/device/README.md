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
