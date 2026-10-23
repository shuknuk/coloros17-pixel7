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

The six checks cover the navigation waveform, another app, notification usage,
a different duration, a repeating pattern and a predefined effect. Only the
navigation waveform should become a native click. Remove the two temporary JARs
after testing.
