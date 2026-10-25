package dev.coloros.panther;

import android.app.Application;
import android.content.Context;
import android.content.ContextWrapper;
import android.os.Looper;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.lang.reflect.Method;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Arrays;

/** Run with AssetProbe generated from the exact application-hook injection. */
public final class BreenoAssetLoaderTest {
    private static Application application(Context context) throws Exception {
        Application app = new Application();
        Method attach = ContextWrapper.class.getDeclaredMethod("attachBaseContext", Context.class);
        attach.setAccessible(true);
        attach.invoke(app, context);
        return app;
    }

    private static byte[] asset(Context context, String name) throws Exception {
        try (InputStream in = context.getAssets().open(name)) {
            java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
            byte[] block = new byte[8192];
            for (int count; (count = in.read(block)) != -1;) out.write(block, 0, count);
            return out.toByteArray();
        }
    }

    private static byte[] hash(Context context, String name) throws Exception {
        return MessageDigest.getInstance("SHA-256").digest(asset(context, name));
    }

    private static int loaders(Context context) throws Exception {
        return ((java.util.List<?>) context.getResources().getClass()
                .getMethod("getLoaders").invoke(context.getResources())).size();
    }

    public static void main(String[] args) throws Exception {
        if (Looper.myLooper() == null) Looper.prepareMainLooper();
        Class<?> threadClass = Class.forName("android.app.ActivityThread");
        Object thread = threadClass.getMethod("systemMain").invoke(null);
        Context system = (Context) threadClass.getMethod("getSystemContext").invoke(thread);
        Context context = system.createPackageContext("com.heytap.speechassist", 0);
        Application app = application(context);
        Method apply = Class.forName("dev.coloros.panther.AssetProbe")
                .getMethod("apply", Application.class, String.class);
        int originalLoaders = loaders(context);
        int label = context.getResources().getIdentifier("app_name", "string", "com.heytap.speechassist");
        String originalLabel = context.getString(label);
        byte[] dictionary = hash(context, "dict/dict.txt");
        byte[] commands = hash(context, "aichat_offline_command_config.json");

        apply.invoke(null, null, args[0]);
        apply.invoke(null, application(system), args[0]);
        apply.invoke(null, app, args[0] + ".missing");
        if (loaders(context) != originalLoaders)
            throw new AssertionError("A negative case attached a loader");

        apply.invoke(null, app, args[0]);
        if (loaders(context) != originalLoaders + 1)
            throw new AssertionError("English asset loader was not attached");
        String marker = new String(asset(context, "pixel/locale-marker.txt"), StandardCharsets.UTF_8);
        if (!marker.equals("Breeno English assets\n")) throw new AssertionError("New asset unavailable");
        String greeting = new String(asset(context, "aichat_local_default_recommend.json"), StandardCharsets.UTF_8);
        if (!greeting.contains("Breeno") || greeting.matches("(?s).*[\\u3400-\\u9fff].*"))
            throw new AssertionError("Fallback greeting is not English");
        String policy = new String(asset(context, "breeno_privacy_statement.html"), StandardCharsets.UTF_8);
        if (!policy.contains("Original Chinese")) throw new AssertionError("Original-page link missing");
        if (asset(context, "pixel_original/breeno_privacy_statement.html").length == 0)
            throw new AssertionError("Original policy unavailable");
        if (!Arrays.equals(dictionary, hash(context, "dict/dict.txt"))
                || !Arrays.equals(commands, hash(context, "aichat_offline_command_config.json")))
            throw new AssertionError("A command dictionary changed");
        if (!originalLabel.equals(context.getString(label)))
            throw new AssertionError("Asset pack changed the original resource table");

        int count = loaders(context);
        int flags = context.getApplicationInfo().flags;
        try {
            context.getApplicationInfo().flags = 0;
            apply.invoke(null, app, args[0]);
        } finally {
            context.getApplicationInfo().flags = flags;
        }
        if (loaders(context) != count)
            throw new AssertionError("Non-system app was not excluded");

        File bad = File.createTempFile("invalid-breeno-assets", ".apk", new File("/data/local/tmp"));
        try {
            try (FileOutputStream out = new FileOutputStream(bad)) { out.write(1); }
            apply.invoke(null, app, bad.toString());
            if (loaders(context) != count)
                throw new AssertionError("Invalid asset pack was attached");
        } finally { bad.delete(); }
        System.out.println("PASS: asset override, original resources/dictionaries, and five exclusion/failure cases");
        System.exit(0);
    }
}
