package com.android.server.vibrator;

import android.content.Context;
import android.database.ContentObserver;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.VibrationEffect;
import android.provider.Settings;
import java.lang.reflect.Constructor;
import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.List;

/** Converts OEM effect segments at the system vibration boundary on panther. */
public final class PixelHaptics {
    private static volatile Context context;
    private static volatile float touchScale = 2000f / 2400f;
    private static volatile int style;
    private static volatile int touchStrength = 2000, ringStrength = 2400, notificationStrength = 1800;
    private static boolean settingsLoaded;
    private static final String STRENGTH = "touch_stepless_vibration_intensity";
    private static final String STYLE = "pixel_ohaptics_style";
    private static final Object LOCK = new Object();

    public static void init(Context value) {
        if (!"panther".equals(Build.HARDWARE) || value == null || context != null) return;
        synchronized (LOCK) {
            if (context != null) return;
            context = value;
            Handler handler = new Handler(Looper.getMainLooper());
            // SettingsProvider may not have started when the vibrator service is constructed.
            handler.post(new Runnable() {
                public void run() {
                    try {
                        ContentObserver observer = new ContentObserver(handler) {
                            public void onChange(boolean selfChange) { refresh(); }
                        };
                        value.getContentResolver().registerContentObserver(Settings.System.getUriFor(STRENGTH), false, observer);
                        value.getContentResolver().registerContentObserver(Settings.System.getUriFor(STYLE), false, observer);
                        value.getContentResolver().registerContentObserver(Settings.System.getUriFor("ring_stepless_vibration_intensity"), false, observer);
                        value.getContentResolver().registerContentObserver(Settings.System.getUriFor("notification_stepless_vibration_intensity"), false, observer);
                        refresh();
                    } catch (RuntimeException exception) {
                        android.util.Log.w("PixelHaptics", "Could not observe haptic settings", exception);
                    }
                }
            });
        }
    }

    private static void refresh() {
        Context current = context;
        if (current == null) return;
        touchStrength = clamp(Settings.System.getInt(current.getContentResolver(), STRENGTH, 2000));
        touchScale = touchStrength / 2400f;
        style = Settings.System.getInt(current.getContentResolver(), STYLE, 0) == 1 ? 1 : 0;
        int ring = Settings.System.getInt(current.getContentResolver(), "ring_stepless_vibration_intensity", -1);
        int notification = Settings.System.getInt(current.getContentResolver(), "notification_stepless_vibration_intensity", -1);
        if (ring >= 0 && (!settingsLoaded || ringStrength != clamp(ring))) {
            ringStrength = clamp(ring);
            Settings.System.putInt(current.getContentResolver(), "ring_vibration_intensity", bucket(ringStrength));
        }
        if (notification >= 0 && (!settingsLoaded || notificationStrength != clamp(notification))) {
            notificationStrength = clamp(notification);
            Settings.System.putInt(current.getContentResolver(), "notification_vibration_intensity", bucket(notificationStrength));
        }
        settingsLoaded = true;
    }

    // Keep the lower half unchanged; the upper half reaches full 1.0 native actuator strength.
    private static float touchGain(float value) { return value + 2.2f * Math.max(0f, value - 0.5f); }
    private static float amplitude(float value) { return Math.max(0.01f, Math.min(1f, value)); }
    private static int clamp(int value) { return Math.max(0, Math.min(2400, value)); }
    private static int bucket(int value) { return value == 0 ? 0 : Math.max(1, Math.min(3, (value + 400) / 800)); }
    public static int getStrength(int usage) {
        return usage == 18 ? touchStrength : usage == 33 ? ringStrength : usage == 49 ? notificationStrength : -1;
    }
    public static void setStrength(int value) {
        if (context != null && value >= 0 && value <= 2400) {
            Settings.System.putInt(context.getContentResolver(), STRENGTH, value);
            refresh();
        }
    }

    public static int getStyle() { return style; }
    public static void setStyle(int value) {
        if (context != null && (value == 0 || value == 1)) {
            Settings.System.putInt(context.getContentResolver(), STYLE, value);
            refresh();
        }
    }

    // Framework haptic-feedback IDs are a different namespace from WaveformEffect IDs.
    public static VibrationEffect frameworkEffect(int id) {
        switch (id) {
            case 300: return primitive(1, 0.85f);
            case 301: return primitive(7, 0.5f);
            case 302: case 305: case 307: case 308: return primitive(8, 0.45f);
            case 303: return primitive(1, 0.55f);
            case 304: return sequence(new int[]{1, 1, 1}, new float[]{0.5f, 0.5f, 0.5f}, 35);
            case 306: return primitive(7, 0.35f);
            case 309: return primitive(1, 0.9f);
            default: return null;
        }
    }

    public static VibrationEffect effect(int id, int strength, boolean touch) {
        float scale = strength < 0 ? (touch ? touchScale : 0.8f) : Math.max(0f, Math.min(1f, strength / 2400f));
        if (scale == 0f) return VibrationEffect.createWaveform(new long[]{1}, new int[]{0}, -1);
        boolean strong = touch && style == 0 && scale >= 2000f / 2400f;
        if (touch) scale = touchGain(scale);
        int primitive = style == 1 && touch ? 8 : 1;
        float level = 0.65f;
        switch (id) {
            case 0: case 1: case 157: case 158: case 159:
            case 302: case 303: case 304: case 305:
                primitive = style == 1 ? 8 : 7; level = id == 159 ? 0.8f : id == 157 ? 0.35f : 0.5f; break;
            case 10: case 152: case 408: primitive = 8; level = 0.3f; break;
            case 153: case 154: primitive = 1; level = 0.85f; break;
            case 3: return scaledSequence(new int[]{1,1}, new float[]{0.65f,0.65f}, 45, scale, strong);
            case 156: case 284: case 407:
                return scaledSequence(new int[]{7,1}, new float[]{0.45f,0.75f}, 30, scale, strong);
            case 280: primitive = 1; level = 0.75f; break;
            case 287: primitive = 8; level = 0.65f; break;
            case 286: return scaledSequence(new int[]{4,6}, new float[]{0.35f,0.55f}, 0, scale, strong);
            case 165: return scaledSequence(new int[]{5,6}, new float[]{0.25f,0.3f}, 0, scale, strong);
            case 166: return scaledSequence(new int[]{7,1}, new float[]{0.35f,0.65f}, 50, scale, strong);
            case 2: case 282: case 283: case 285: case 272: case 274: case 276: case 277: case 278: case 279:
            case 368: case 472: case 490: break;
            default:
                // IDs outside the mapped UI catalog retain the OEM path.
                return null;
        }
        return VibrationEffect.startComposition().addPrimitive(tactilePrimitive(primitive, strong), amplitude(level * scale)).compose();
    }

    private static int tactilePrimitive(int id, boolean strong) {
        return strong && (id == 7 || id == 8) ? 1 : id;
    }
    private static VibrationEffect primitive(int id, float scale) {
        if (touchScale == 0f) return VibrationEffect.createWaveform(new long[]{1}, new int[]{0}, -1);
        return VibrationEffect.startComposition().addPrimitive(tactilePrimitive(style == 1 && id == 1 ? 8 : id, style == 0 && touchScale >= 2000f / 2400f), amplitude(scale * touchGain(touchScale))).compose();
    }
    private static VibrationEffect sequence(int[] ids, float[] scales, int delay) {
        return scaledSequence(ids, scales, delay, touchGain(touchScale), style == 0 && touchScale >= 2000f / 2400f);
    }
    private static VibrationEffect scaledSequence(int[] ids, float[] scales, int delay, float scale, boolean strong) {
        if (scale == 0f) return VibrationEffect.createWaveform(new long[]{1}, new int[]{0}, -1);
        VibrationEffect.Composition composition = VibrationEffect.startComposition();
        for (int i = 0; i < ids.length; i++) composition.addPrimitive(tactilePrimitive(ids[i], strong), amplitude(scales[i] * scale), i == 0 ? 0 : delay);
        return composition.compose();
    }

    public static Object convert(Object combined, Object caller) {
        if (!"panther".equals(Build.HARDWARE) || combined == null) return null;
        try {
            if (!combined.getClass().getName().equals("android.os.CombinedVibration$Mono")) return null;
            Object original = combined.getClass().getMethod("getEffect").invoke(combined);
            if (!original.getClass().getName().equals("android.os.VibrationEffect$Composed")) return null;
            List<?> segments = (List<?>)original.getClass().getMethod("getSegments").invoke(original);
            int repeat = (Integer)original.getClass().getMethod("getRepeatIndex").invoke(original);
            if (segments.size() > 254) return null;
            int usage = -1;
            if (caller != null) {
                Object attrs = caller.getClass().getField("attrs").get(caller);
                if (attrs != null) usage = (Integer)attrs.getClass().getMethod("getUsage").invoke(attrs);
            }
            List<Object> converted = new ArrayList<>();
            int newRepeat = -1;
            boolean changed = false;
            for (int i = 0; i < segments.size(); i++) {
                if (repeat == i) newRepeat = converted.size();
                Object segment = segments.get(i);
                String type = segment.getClass().getName();
                if (type.equals("android.os.vibrator.OplusVibrationEffectSegment") || type.equals("android.os.vibrator.OplusPrebakedSegment")) {
                    int id = (Integer)segment.getClass().getMethod("getEffectId").invoke(segment);
                    int strength = (Integer)segment.getClass().getMethod("getEffectStrength").invoke(segment);
                    if (strength < 0 && (usage == 33 || usage == 49)) strength = getStrength(usage);
                    VibrationEffect replacement = effect(id, strength, (usage & 15) == 2);
                    if (replacement == null) return null;
                    List<?> parts = (List<?>)replacement.getClass().getMethod("getSegments").invoke(replacement);
                    converted.addAll(parts); changed = true;
                } else converted.add(segment);
                if (converted.size() > 254) return null;
            }
            if (!changed) {
                // Match only the donor's known short UI/IME fallback pulses.
                if (repeat != -1 || caller == null || usage != 18 || segments.isEmpty() || segments.size() > 2) return null;
                String packageName = (String)caller.getClass().getField("opPkg").get(caller);
                boolean ime = "com.baidu.input_oppo".equals(packageName);
                if (!ime && !"com.android.systemui".equals(packageName)) return null;
                if (ime && segments.size() != 1) return null;
                for (int i = 0; i < segments.size(); i++) {
                    Object segment = segments.get(i);
                    if (!segment.getClass().getName().equals("android.os.vibrator.StepSegment")) return null;
                    long duration = (Long)segment.getClass().getMethod("getDuration").invoke(segment);
                    float amplitude = (Float)segment.getClass().getMethod("getAmplitude").invoke(segment);
                    if (i == 0 && segments.size() == 2) { if (duration != 0 || amplitude != 0f) return null; }
                    else if (amplitude != -1f || duration != (ime ? 35 : segments.size() == 2 ? 65 : 350)) return null;
                }
                return combined.getClass().getEnclosingClass().getMethod("createParallel", VibrationEffect.class)
                        .invoke(null, primitive(ime ? 7 : 1, ime ? 0.4f : 0.6f));
            }
            Constructor<?> constructor = original.getClass().getConstructor(List.class, int.class);
            Object replacement = constructor.newInstance(converted, newRepeat);
            original.getClass().getMethod("validate").invoke(replacement);
            return combined.getClass().getEnclosingClass().getMethod("createParallel", VibrationEffect.class).invoke(null, replacement);
        } catch (ReflectiveOperationException | IllegalArgumentException exception) {
            return null;
        }
    }
}
