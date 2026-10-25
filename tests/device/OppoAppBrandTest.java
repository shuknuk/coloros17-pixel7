package dev.coloros.panther;

import android.content.pm.ApplicationInfo;
import android.os.Build;
import dalvik.system.PathClassLoader;
import java.lang.reflect.Field;
import java.lang.reflect.Method;

/** Run with BrandProbe assembled from the patcher's exact INJECTION body. */
public final class OppoAppBrandTest {
    private static void set(String field, String value) throws Exception {
        Field f = Build.class.getDeclaredField(field);
        Class<?> api = Class.forName("jdk.internal.misc.Unsafe");
        Field singleton = api.getDeclaredField("THE_ONE");
        singleton.setAccessible(true);
        Object unsafe = singleton.get(null);
        long offset = (Long) api.getMethod("staticFieldOffset", Field.class).invoke(unsafe, f);
        Object base = api.getMethod("staticFieldBase", Field.class).invoke(unsafe, f);
        api.getMethod("putReferenceVolatile", Object.class, long.class, Object.class)
                .invoke(unsafe, base, offset, value);
    }

    public static void main(String[] args) throws Exception {
        String brand = Build.BRAND, hardware = Build.HARDWARE;
        String manufacturer = Build.MANUFACTURER, model = Build.MODEL;
        Method apply = Class.forName("dev.coloros.panther.BrandProbe")
                .getMethod("apply", ApplicationInfo.class);
        Method sdk = new PathClassLoader(args[0], ClassLoader.getSystemClassLoader())
                .loadClass("com.heytap.msp.sdk.brand.a.a").getMethod("a");
        String[] packages = {null, "com.oplus.account", "com.oplus.account",
                "com.heytap.browser", "com.heytap.speechassist", "com.google.android.gms",
                "com.android.phone", "com.heytap.browser.fake", "com.oplus.account"};
        int[] flags = {0, 0, 1, 128, 1, 1, 1, 1, 1};
        boolean[] expected = {false, false, true, true, true, false, false, false, false};
        try {
            for (int i = 0; i < packages.length; i++) {
                set("BRAND", "google");
                set("HARDWARE", i == 8 ? "other-device" : "panther");
                ApplicationInfo info = null;
                if (packages[i] != null) {
                    info = new ApplicationInfo();
                    info.packageName = packages[i];
                    info.flags = flags[i];
                }
                apply.invoke(null, info);
                if (!Build.BRAND.equals(expected[i] ? "OnePlus" : "google")) {
                    throw new AssertionError("Process filter failed at case " + i);
                }
                if ((Boolean) sdk.invoke(null) != expected[i]) {
                    throw new AssertionError("Original MSP brand check failed at case " + i);
                }
                if (!manufacturer.equals(Build.MANUFACTURER) || !model.equals(Build.MODEL)) {
                    throw new AssertionError("Unrelated identity fields changed");
                }
            }
            System.out.println("PASS: 9 process filters and original MSP SDK checks");
        } finally {
            set("BRAND", brand);
            set("HARDWARE", hardware);
        }
    }
}
