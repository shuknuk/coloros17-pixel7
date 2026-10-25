package dev.coloros.panther;

import android.os.VibrationAttributes;
import android.os.VibrationEffect;
import dalvik.system.PathClassLoader;
import java.lang.reflect.Constructor;
import java.lang.reflect.Field;
import java.util.Arrays;
import java.util.List;

/** Calls the candidate service's actual entry points without starting a service. */
public final class OHapticsEntryTest {
    private static final class CandidateLoader extends PathClassLoader {
        CandidateLoader(String path) { super(path, OHapticsEntryTest.class.getClassLoader()); }
        protected synchronized Class<?> loadClass(String name, boolean resolve) throws ClassNotFoundException {
            if (name.equals("com.android.server.vibrator.VibratorManagerServiceExtImpl")
                    || name.equals("com.android.server.vibrator.OplusHapticFeedbackVibrationProvider")
                    || name.startsWith("com.android.server.vibrator.PixelHaptics")) {
                Class<?> found = findLoadedClass(name);
                if (found == null) found = findClass(name);
                if (resolve) resolveClass(found);
                return found;
            }
            return super.loadClass(name, resolve);
        }
    }
    private static Object blank(Class<?> type) throws Exception {
        Class<?> unsafe=Class.forName("jdk.internal.misc.Unsafe");
        Field field=unsafe.getDeclaredField("THE_ONE");field.setAccessible(true);
        return unsafe.getMethod("allocateInstance",Class.class).invoke(field.get(null),type);
    }
    private static void primitive(Object effect) throws Exception {
        if(effect==null)throw new AssertionError("No override");
        List<?> list=(List<?>)effect.getClass().getMethod("getSegments").invoke(effect);
        if(list.isEmpty() || !list.get(0).getClass().getSimpleName().equals("PrimitiveSegment"))
            throw new AssertionError("Entry point bypassed the Pixel adapter");
    }
    public static void main(String[] args) throws Exception {
        CandidateLoader loader=new CandidateLoader(args[0]);
        Class<?> service=loader.loadClass("com.android.server.vibrator.VibratorManagerServiceExtImpl");
        Object instance=blank(service);
        Class<?> segment=Class.forName("android.os.vibrator.OplusVibrationEffectSegment");
        Object oem=segment.getConstructor(int.class,int.class).newInstance(156,1600);
        Class<?> composed=Class.forName("android.os.VibrationEffect$Composed");
        Object effect=composed.getConstructor(List.class,int.class).newInstance(Arrays.asList(oem),-1);
        Class<?> combined=Class.forName("android.os.CombinedVibration");
        Object mono=combined.getMethod("createParallel",VibrationEffect.class).invoke(null,effect);
        Class<?> caller=Class.forName("com.android.server.vibrator.VibrationSession$CallerInfo");
        Constructor<?> constructor=caller.getDeclaredConstructor(VibrationAttributes.class,int.class,int.class,String.class,String.class);
        constructor.setAccessible(true);
        Object info=constructor.newInstance(new VibrationAttributes.Builder().setUsage(18).build(),2000,0,"com.android.shell","entry test");
        Object result=service.getMethod("convertVibrationEffect",combined,caller).invoke(instance,mono,info);
        if(result==null)throw new AssertionError("Conversion entry returned null");
        primitive(result.getClass().getMethod("getEffect").invoke(result));
        Class<?> provider=loader.loadClass("com.android.server.vibrator.OplusHapticFeedbackVibrationProvider");
        Object feedback=blank(provider);
        primitive(provider.getMethod("getOverrideVibrationForHapticFeedback",int.class).invoke(feedback,301));
        if(provider.getMethod("getOverrideVibrationForHapticFeedback",int.class).invoke(feedback,0)!=null)
            throw new AssertionError("Standard Android haptic ID changed");
        System.out.println("PASS: candidate conversion and feedback entry points reach Pixel primitives; standard feedback IDs preserved");
        System.exit(0);
    }
}
