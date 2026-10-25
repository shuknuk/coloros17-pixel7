package dev.coloros.panther;

import android.app.Activity;
import android.app.Application;
import android.os.Build;
import android.os.Bundle;
import android.text.Editable;
import android.view.View;
import android.view.ViewGroup;
import android.view.ViewTreeObserver;
import android.widget.TextView;
import org.json.JSONObject;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.util.HashMap;
import java.util.Iterator;
import java.util.Map;
import java.util.WeakHashMap;

/** Localizes known UI captions, never conversation text or editable content. */
public final class BreenoCaptions implements Application.ActivityLifecycleCallbacks {
    private final Map<String, String> translations;
    private final Map<Integer, String> captions = new HashMap<>();
    private final Map<Activity, Watcher> watchers = new WeakHashMap<>();

    private BreenoCaptions(Application app, Map<String, String> translations) {
        this.translations = translations;
        for (String name : new String[]{"greeting_title", "greeting_content",
                "aihome_et_text_input", "v_middle_state", "quick_action_title", "et_text_input"}) {
            int id = app.getResources().getIdentifier(name, "id", "com.heytap.speechassist");
            if (id != 0) captions.put(id, name);
        }
    }

    public static void install(Application app) {
        if (app == null || !"panther".equals(Build.HARDWARE)
                || !"com.heytap.speechassist".equals(app.getPackageName())
                || (app.getApplicationInfo().flags & 0x81) == 0) return;
        try {
            ByteArrayOutputStream bytes = new ByteArrayOutputStream();
            try (InputStream in = app.getAssets().open("pixel/ui-caption-translations.json")) {
                byte[] block = new byte[8192];
                for (int count; (count = in.read(block)) != -1;) {
                    if (bytes.size() + count > 1024 * 1024) throw new IllegalArgumentException("Caption map too large");
                    bytes.write(block, 0, count);
                }
            }
            JSONObject json = new JSONObject(bytes.toString("UTF-8"));
            if (json.length() > 10000) throw new IllegalArgumentException("Too many captions");
            Map<String, String> map = new HashMap<>();
            for (Iterator<String> keys = json.keys(); keys.hasNext();) {
                String key = keys.next();
                Object value = json.get(key);
                if (!(value instanceof String) || key.length() > 2048 || ((String)value).length() > 4096)
                    throw new IllegalArgumentException("Invalid caption entry");
                map.put(key, (String)value);
            }
            app.registerActivityLifecycleCallbacks(new BreenoCaptions(app, map));
        } catch (Exception error) {
            android.util.Log.w("PixelBreenoCaptions", "Caption localization unavailable", error);
        }
    }

    private void update(View view, int[] budget, int depth) {
        if (--budget[0] < 0 || depth > 64) return;
        String role = captions.get(view.getId());
        if (role != null && view instanceof TextView) {
            TextView text = (TextView)view;
            // et_text_input is an actual editor. Its hint may change; its text never may.
            if (!"et_text_input".equals(role) && !(text.getText() instanceof Editable)) {
                CharSequence original = text.getText();
                String replacement = original == null ? null : translations.get(original.toString());
                if (replacement != null && !replacement.contentEquals(original)) text.setText(replacement);
            }
            CharSequence hint = text.getHint();
            String replacement = hint == null ? null : translations.get(hint.toString());
            if (replacement != null && !replacement.contentEquals(hint)) text.setHint(replacement);
            CharSequence description = text.getContentDescription();
            replacement = description == null ? null : translations.get(description.toString());
            if (replacement != null && !replacement.contentEquals(description)) text.setContentDescription(replacement);
        }
        if (view instanceof ViewGroup) {
            ViewGroup group = (ViewGroup)view;
            for (int i = 0; i < group.getChildCount() && budget[0] > 0; i++) update(group.getChildAt(i), budget, depth + 1);
        }
    }

    private final class Watcher implements ViewTreeObserver.OnGlobalLayoutListener, Runnable {
        private final View root;
        private boolean pending, active = true;
        Watcher(View root) { this.root = root; root.getViewTreeObserver().addOnGlobalLayoutListener(this); onGlobalLayout(); }
        public void onGlobalLayout() {
            if (active && !pending) { pending = true; root.postDelayed(this, 100); }
        }
        public void run() { pending = false; if (active) update(root, new int[]{2048}, 0); }
        void stop() {
            active = false;
            root.removeCallbacks(this);
            ViewTreeObserver observer = root.getViewTreeObserver();
            if (observer.isAlive()) observer.removeOnGlobalLayoutListener(this);
        }
    }

    public void onActivityResumed(Activity activity) {
        Watcher old = watchers.remove(activity);
        if (old != null) old.stop();
        if (activity.getWindow() != null) watchers.put(activity, new Watcher(activity.getWindow().getDecorView()));
    }
    public void onActivityStopped(Activity activity) { Watcher old = watchers.remove(activity); if (old != null) old.stop(); }
    public void onActivityDestroyed(Activity activity) { onActivityStopped(activity); }
    public void onActivityCreated(Activity a, Bundle b) {}
    public void onActivityStarted(Activity a) {}
    public void onActivityPaused(Activity a) { onActivityStopped(a); }
    public void onActivitySaveInstanceState(Activity a, Bundle b) {}
}
