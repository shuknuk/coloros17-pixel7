package dev.coloros.panther;

import java.lang.reflect.Method;

/** Checks telemetry guards in an isolated process; sends no key events. */
public final class PowerKeyTelemetryTest {
    public static void main(String[] args) throws Exception {
        Class<?> build = Class.forName("android.os.Build");
        if (!"panther".equals(build.getField("HARDWARE").get(null))) {
            throw new IllegalStateException("This check requires Pixel 7 hardware");
        }
        Class<?> type = Class.forName("com.android.server.theia.TheiaUtil");
        Method stage = type.getMethod("notePowerkeyProcessStagePoint", String.class);
        Method event = type.getMethod("notePowerkeyProcessEvent", String.class, boolean.class, boolean.class);
        long start = System.nanoTime();
        for (int i = 0; i < 100; i++) {
            stage.invoke(null, "pixel-isolated-test");
            event.invoke(null, "pixel-isolated-test", true, true);
        }
        long millis = (System.nanoTime() - start) / 1_000_000;
        if (millis >= 1000) {
            throw new AssertionError("Telemetry still blocks: " + millis + " ms");
        }
        System.out.println("PASS: 200 guarded telemetry calls in " + millis + " ms");
    }
}
