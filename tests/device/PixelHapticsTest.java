package dev.coloros.panther;

import android.os.VibrationAttributes;
import android.os.VibrationEffect;
import com.android.server.vibrator.PixelHaptics;
import java.lang.reflect.Field;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/** Pure conversion checks: no vibration, settings writes or background service. */
public final class PixelHapticsTest {
    public static final class Caller {
        public final VibrationAttributes attrs;
        public final String opPkg;
        Caller(int usage, String pkg) { attrs = new VibrationAttributes.Builder().setUsage(usage).build(); opPkg = pkg; }
    }
    private static Object segment(int id, int strength) throws Exception {
        return Class.forName("android.os.vibrator.OplusVibrationEffectSegment").getConstructor(int.class,int.class).newInstance(id,strength);
    }
    private static VibrationEffect composed(List<?> list, int repeat) throws Exception {
        return (VibrationEffect)Class.forName("android.os.VibrationEffect$Composed").getConstructor(List.class,int.class).newInstance(list,repeat);
    }
    private static Object combined(VibrationEffect effect) throws Exception {
        return Class.forName("android.os.CombinedVibration").getMethod("createParallel",VibrationEffect.class).invoke(null,effect);
    }
    private static Object monoEffect(Object combined) throws Exception { return combined.getClass().getMethod("getEffect").invoke(combined); }
    private static List<?> segments(Object effect) throws Exception { return (List<?>)effect.getClass().getMethod("getSegments").invoke(effect); }
    private static void check(boolean condition, String message) { if(!condition)throw new AssertionError(message); }
    public static void main(String[] args) throws Exception {
        Caller touch = new Caller(18,"com.android.systemui");
        check(PixelHaptics.getStrength(18)==2000,"Touch strength uses the wrong units");
        check(PixelHaptics.getStrength(33)==2400,"Ring strength uses the wrong units");
        check(PixelHaptics.getStrength(49)==1800,"Notification strength uses the wrong units");
        check(PixelHaptics.getStrength(999)==-1,"Unknown usage intercepted");
        java.lang.reflect.Method bucket = PixelHaptics.class.getDeclaredMethod("bucket",int.class);
        bucket.setAccessible(true);
        for(int value:new int[]{0,1,400,800,1200,1600,2000,2400}) {
            int intensity=(Integer)bucket.invoke(null,value);
            check(intensity>=0 && intensity<=3,"OEM strength escaped Android intensity range");
            check((value==0)==(intensity==0),"Mute changed during intensity conversion");
        }
        Object hardTick=segments(PixelHaptics.effect(157,2400,true)).get(0);
        check((Integer)hardTick.getClass().getMethod("getPrimitiveId").invoke(hardTick)==1,"Strong crisp feedback still uses a weak tick");
        Object lightTick=segments(PixelHaptics.effect(157,1200,true)).get(0);
        check((Integer)lightTick.getClass().getMethod("getPrimitiveId").invoke(lightTick)==7,"Low-strength tick changed");
        Object otherTick=segments(PixelHaptics.effect(157,2400,false)).get(0);
        check((Integer)otherTick.getClass().getMethod("getPrimitiveId").invoke(otherTick)==7,"Non-touch primitive changed");
        Object strongest=segments(PixelHaptics.effect(153,2400,true)).get(0);
        float peak=(Float)strongest.getClass().getMethod("getScale").invoke(strongest);
        check(peak==1f,"Maximum touch feedback does not reach native full strength");
        Object light=segments(PixelHaptics.effect(153,1200,true)).get(0);
        check(Math.abs((Float)light.getClass().getMethod("getScale").invoke(light)-0.425f)<0.001f,"Lower-half strength changed");
        Object nonTouch=segments(PixelHaptics.effect(153,2400,false)).get(0);
        check(Math.abs((Float)nonTouch.getClass().getMethod("getScale").invoke(nonTouch)-0.85f)<0.001f,"Non-touch strength changed");
        int[] ids = {0,1,2,3,10,152,153,154,156,157,158,159,165,166,272,274,276,277,278,279,280,282,283,284,285,286,287,302,303,304,305,368,407,408,472,490};
        for(int id:ids) {
            Object converted=PixelHaptics.convert(combined(composed(Arrays.asList(segment(id,2000)),-1)),touch);
            check(converted!=null,"OEM ID not translated: "+id);
            VibrationEffect result=(VibrationEffect)monoEffect(converted);
            result.getClass().getMethod("validate").invoke(result);
            for(Object part:segments(result)) {
                check(part.getClass().getSimpleName().equals("PrimitiveSegment"),"Not a Pixel primitive");
                float scale=(Float)part.getClass().getMethod("getScale").invoke(part);
                check(scale>0f && scale<=1f,"Primitive scale outside HAL range");
            }
        }
        for(int id=300;id<=309;id++)check(PixelHaptics.frameworkEffect(id)!=null,"Framework ID missing");
        check(PixelHaptics.frameworkEffect(0)==null,"Standard Android ID overridden");
        check(PixelHaptics.convert(combined(VibrationEffect.createPredefined(0)),touch)==null,"Standard effect replaced");
        check(PixelHaptics.convert(combined(composed(Arrays.asList(segment(99999,2000)),-1)),touch)==null,"Unknown OEM ID changed");
        Object standard=segments(VibrationEffect.createOneShot(20,77)).get(0);
        Object converted=PixelHaptics.convert(combined(composed(Arrays.asList(segment(156,2000),standard),1)),touch);
        Object effect=monoEffect(converted);
        check((Integer)effect.getClass().getMethod("getRepeatIndex").invoke(effect)==2,"Repeat index not remapped");
        check(segments(effect).get(2)==standard,"Standard segment changed");
        Caller ime=new Caller(18,"com.baidu.input_oppo");
        check(PixelHaptics.convert(combined(VibrationEffect.createOneShot(35,-1)),ime)!=null,"Known IME fallback missed");
        check(PixelHaptics.convert(combined(VibrationEffect.createOneShot(36,-1)),ime)==null,"Unrelated pulse replaced");
        check(PixelHaptics.convert(combined(VibrationEffect.createOneShot(35,-1)),new Caller(17,"com.baidu.input_oppo"))==null,"Non-touch usage replaced");
        check(PixelHaptics.convert(combined(VibrationEffect.createOneShot(35,-1)),new Caller(18,"example.other"))==null,"Other app pulse replaced");
        Object muted=PixelHaptics.effect(157,0,true);
        check((Float)segments(muted).get(0).getClass().getMethod("getAmplitude").invoke(segments(muted).get(0))==0f,"Zero strength vibrates");
        Field style=PixelHaptics.class.getDeclaredField("style");style.setAccessible(true);
        Object crisp=PixelHaptics.effect(368,2000,true);style.setInt(null,1);
        Object soft=PixelHaptics.effect(368,2000,true);style.setInt(null,0);
        check(!crisp.equals(soft),"Styles are identical");
        System.out.println("PASS: 36 OEM effects, ten framework effects, repeat/mixed-segment preservation, standard/unknown exclusions, caller/usage guards, mute and styles");
        System.exit(0);
    }
}
