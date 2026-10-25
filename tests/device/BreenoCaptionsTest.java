package dev.coloros.panther;

import android.app.Application;
import android.content.Context;
import android.content.ContextWrapper;
import android.os.Looper;
import android.view.View;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.lang.reflect.Constructor;
import java.lang.reflect.Method;
import java.util.HashMap;
import java.util.Map;

public final class BreenoCaptionsTest {
    public static void main(String[] args) throws Exception {
        Looper.prepareMainLooper();
        // app_process has not received the normal app-bind shared-memory region.
        Class<?> memory = Class.forName("com.android.internal.os.ApplicationSharedMemory");
        memory.getMethod("setInstance", memory).invoke(null, memory.getMethod("create").invoke(null));
        Class.forName("android.graphics.Typeface").getMethod("loadNativeSystemFonts").invoke(null);
        Class<?> thread = Class.forName("android.app.ActivityThread");
        Object instance = thread.getMethod("systemMain").invoke(null);
        Context system = (Context)thread.getMethod("getSystemContext").invoke(instance);
        run(system);
        System.exit(0);
    }

    public static void run(Context system) throws Exception {
        Context context = system.createPackageContext("com.heytap.speechassist", 0);
        TestApplication app = new TestApplication();
        app.attach(context);
        Map<String, String> dictionary = new HashMap<>();
        dictionary.put("发消息问小布...", "Send a message to Breeno...");
        Constructor<BreenoCaptions> constructor = BreenoCaptions.class.getDeclaredConstructor(Application.class, Map.class);
        constructor.setAccessible(true);
        BreenoCaptions captions = constructor.newInstance(app, dictionary);
        LinearLayout root = new LinearLayout(context);
        TextView caption = new TextView(context);
        caption.setId(context.getResources().getIdentifier("aihome_et_text_input", "id", context.getPackageName()));
        if (caption.getId() == 0) throw new AssertionError("Missing test resource");
        caption.setText("发消息问小布..."); root.addView(caption);
        EditText input = new EditText(context);
        input.setId(context.getResources().getIdentifier("et_text_input", "id", context.getPackageName()));
        input.setText("发消息问小布..."); input.setHint("发消息问小布..."); root.addView(input);
        TextView other = new TextView(context);
        other.setText("发消息问小布..."); root.addView(other);
        TextView unknown = new TextView(context);
        unknown.setId(context.getResources().getIdentifier("greeting_content", "id", context.getPackageName()));
        unknown.setText("Unmapped personal content"); root.addView(unknown);
        Method update = BreenoCaptions.class.getDeclaredMethod("update", View.class, int[].class, int.class);
        update.setAccessible(true);
        update.invoke(captions, root, new int[]{2048}, 0);
        if (!"Send a message to Breeno...".contentEquals(caption.getText())) throw new AssertionError("Caption unchanged");
        if (!"发消息问小布...".contentEquals(input.getText())) throw new AssertionError("Editor text changed");
        if (!"Send a message to Breeno...".contentEquals(input.getHint())) throw new AssertionError("Editor hint unchanged");
        if (!"发消息问小布...".contentEquals(other.getText())) throw new AssertionError("Unselected view changed");
        if (!"Unmapped personal content".contentEquals(unknown.getText())) throw new AssertionError("Unmapped text changed");
        update.invoke(captions, root, new int[]{2048}, 0);
        if (!"Send a message to Breeno...".contentEquals(caption.getText())) throw new AssertionError("Not idempotent");
        caption.setText("发消息问小布...");
        update.invoke(captions, root, new int[]{0}, 0);
        if (!"发消息问小布...".contentEquals(caption.getText())) throw new AssertionError("Budget ignored");
        System.out.println("PASS: named caption, editor hint, editable/unselected/unmapped preservation, idempotence and traversal budget");
    }

    private static final class TestApplication extends Application {
        void attach(Context context) { attachBaseContext(context); }
    }
}
