package android.hardware.fingerprint;

import android.app.Application;
import android.graphics.Rect;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.LayerDrawable;
import android.provider.Settings;
import org.json.JSONObject;
import android.view.View;
import android.widget.FrameLayout;
import android.widget.ImageView;
import java.lang.ref.WeakReference;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import java.lang.reflect.Field;

/** Selects SystemUI's existing Android UDFPS overlay on Pixel 7. */
public final class PixelUdfps {
    private static final String TAG = "PixelUdfps";
    private static final String CONTROLLER = "com.android.systemui.biometrics.UdfpsController";
    private static final String OVERLAY = CONTROLLER + "$UdfpsOverlayController";
    private static WeakReference<Object> active = new WeakReference<>(null);
    private static final String TARGET = "panther-optical-target";
    private PixelUdfps() {}

    public static void configure(Object overlay) {
        if (!"panther".equals(Build.HARDWARE) || overlay == null
                || !OVERLAY.equals(overlay.getClass().getName())) return;
        try {
            Application app = (Application) Class.forName("android.app.ActivityThread")
                    .getMethod("currentApplication").invoke(null);
            if (app == null || !"com.android.systemui".equals(app.getPackageName())
                    || (app.getApplicationInfo().flags & 1) == 0) return;
            Object controller = field(overlay.getClass(), "this$0").get(overlay);
            Handler main = new Handler(Looper.getMainLooper());
            main.post(new Runnable() {
                int remaining = 50;
                public void run() {
                    try {
                        if (adapt(controller)) {
                            active = new WeakReference<>(controller);
                            Log.i(TAG, "Using Android optical overlay and native display-mode provider");
                        } else if (--remaining > 0) {
                            main.postDelayed(this, 100);
                        } else {
                            Log.w(TAG, "Controller not ready; original overlay retained");
                        }
                    } catch (ReflectiveOperationException | RuntimeException error) {
                        Log.e(TAG, "Original overlay retained", error);
                    }
                }
            });
        } catch (ReflectiveOperationException | RuntimeException error) {
            Log.e(TAG, "Cannot configure optical overlay", error);
        }
    }

    public static void onUiEvent(int event) {
        if (active.get() == null) return;
        if (event == 2) {
            new Handler(Looper.getMainLooper()).post(new Runnable() {
                public void run() {
                    try {
                        Object controller = active.get();
                        if (controller == null) return;
                        Object overlay = field(controller.getClass(), "mOverlay").get(controller);
                        if (overlay == null) return;
                        Object touch = overlay.getClass().getMethod("getTouchOverlay").invoke(overlay);
                        if (touch instanceof FrameLayout) {
                            View existing = ((FrameLayout) touch).findViewWithTag(TARGET);
                            if (existing != null) ((FrameLayout) touch).removeView(existing);
                        }
                    } catch (ReflectiveOperationException | RuntimeException error) {
                        Log.w(TAG, "Cannot remove fingerprint target", error);
                    }
                }
            });
            return;
        }
        if (event != 1) return;
        new Handler(Looper.getMainLooper()).post(new Runnable() {
            public void run() {
                try {
                    Object controller = active.get();
                    if (controller == null) return;
                    Object overlay = field(controller.getClass(), "mOverlay").get(controller);
                    if (overlay == null) return;
                    try {
                        android.view.WindowManager.LayoutParams lp = (android.view.WindowManager.LayoutParams)
                                field(overlay.getClass(), "coreLayoutParams").get(overlay);
                        if (lp != null && lp.type == 2024) {
                            // Keep the optical overlay below notification shade and system dialogs.
                            lp.type = 2009;
                        }
                    } catch (ReflectiveOperationException | RuntimeException ignored) {}
                    Object touch = overlay.getClass().getMethod("getTouchOverlay").invoke(overlay);
                    if (!(touch instanceof FrameLayout)) return;
                    FrameLayout view = (FrameLayout) touch;
                    if (view.findViewWithTag(TARGET) != null) return;
                    Object params = field(overlay.getClass(), "overlayParams").get(overlay);
                    Rect original = (Rect) params.getClass().getMethod("getSensorBounds").invoke(params);
                    int rotation = (Integer) params.getClass().getMethod("getRotation").invoke(params);
                    int width = (Integer) params.getClass().getMethod("getNaturalDisplayWidth").invoke(params);
                    int height = (Integer) params.getClass().getMethod("getNaturalDisplayHeight").invoke(params);
                    Rect bounds = targetBounds(original, width, height, rotation);
                    publishGeometry(view, original, height);
                    int resource = view.getResources().getIdentifier("ic_fingerprint", "drawable", "com.android.systemui");
                    if (resource == 0 || bounds.isEmpty()) return;
                    view.post(new Runnable() {
                        public void run() {
                            try {
                            if (!view.isAttachedToWindow() || view.findViewWithTag(TARGET) != null) return;
                            int[] position = new int[2];
                            view.getLocationOnScreen(position);
                            ImageView icon = new ImageView(view.getContext());
                            icon.setTag(TARGET);
                            Drawable glyph = view.getResources().getDrawable(resource, view.getContext().getTheme()).mutate();
                            Drawable shadow = view.getResources().getDrawable(resource, view.getContext().getTheme()).mutate();
                            glyph.setTint(0xffffffff);
                            shadow.setTint(0x99000000);
                            LayerDrawable image = new LayerDrawable(new Drawable[]{shadow, glyph});
                            image.setLayerInset(0, 1, 2, 0, 0);
                            icon.setImageDrawable(image);
                            int padding = Math.min(bounds.width(), bounds.height()) / 5;
                            icon.setPadding(padding, padding, padding, padding);
                            icon.setClickable(false);
                            icon.setFocusable(false);
                            icon.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
                            FrameLayout.LayoutParams layout = new FrameLayout.LayoutParams(bounds.width(), bounds.height());
                            layout.gravity = android.view.Gravity.TOP | android.view.Gravity.LEFT;
                            layout.leftMargin = bounds.left - position[0];
                            layout.topMargin = bounds.top - position[1];
                            view.addView(icon, layout);
                            Log.i(TAG, "Fingerprint target added at native sensor bounds");
                            } catch (RuntimeException error) {
                                Log.w(TAG, "Cannot attach fingerprint target", error);
                            }
                        }
                    });
                } catch (ReflectiveOperationException | RuntimeException error) {
                    Log.w(TAG, "Cannot draw fingerprint target", error);
                }
            }
        });
    }

    private static void publishGeometry(View view, Rect bounds, int height) {
        try {
            android.content.ContentResolver resolver = view.getContext().getContentResolver();
            int size = bounds.height();
            int centerMargin = height - bounds.centerY();
            if (Settings.Secure.getInt(resolver, "fingerprint_pressed_icon_size", -1) != size)
                Settings.Secure.putInt(resolver, "fingerprint_pressed_icon_size", size);
            if (Settings.Secure.getInt(resolver, "fingerprint_icon_margin_bottom", -1) != centerMargin)
                Settings.Secure.putInt(resolver, "fingerprint_icon_margin_bottom", centerMargin);
            String before = Settings.Global.getString(resolver, "fingerprint_icon_info");
            JSONObject info = before == null ? new JSONObject() : new JSONObject(before);
            android.app.KeyguardManager keyguard = view.getContext().getSystemService(android.app.KeyguardManager.class);
            info.put("fpIconShouldShowOnKeyguard", keyguard != null && keyguard.isKeyguardLocked() ? 1 : 0);
            info.put("fpIconSize", size);
            info.put("fpDownMarginBottomStatic", height - bounds.bottom);
            if (!info.toString().equals(before))
                Settings.Global.putString(resolver, "fingerprint_icon_info", info.toString());
        } catch (org.json.JSONException | RuntimeException error) {
            Log.w(TAG, "Cannot publish native fingerprint layout", error);
        }
    }

    private static Rect targetBounds(Rect source, int width, int height, int rotation) {
        switch (rotation) {
            case 0: return new Rect(source);
            case 1: return new Rect(source.top, width - source.right, source.bottom, width - source.left);
            case 2: return new Rect(width - source.right, height - source.bottom, width - source.left, height - source.top);
            case 3: return new Rect(height - source.bottom, source.left, height - source.top, source.right);
            default: return new Rect();
        }
    }

    private static Field field(Class<?> owner, String name) throws ReflectiveOperationException {
        Field result = owner.getDeclaredField(name);
        result.setAccessible(true);
        return result;
    }

    /** Returns false until the existing authenticator callback has supplied both fields. */
    private static boolean adapt(Object controller) throws ReflectiveOperationException {
        if (controller == null || !CONTROLLER.equals(controller.getClass().getName())) return false;
        Class<?> owner = controller.getClass();
        Object props = field(owner, "mSensorProps").get(controller);
        Object mode = field(owner, "mUdfpsDisplayMode").get(controller);
        if (props == null || mode == null) return false;
        if (field(props.getClass(), "sensorType").getInt(props) != 3) return false;
        // Null selects the original Android branches for show/hide/progress/touch.
        // Sensor properties, display mode, callbacks and all authentication remain native.
        field(owner, "mControl").set(controller, null);
        return true;
    }
}
