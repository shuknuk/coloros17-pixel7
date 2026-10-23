package dev.coloros.panther;
import android.os.VibrationAttributes;
import android.os.VibrationEffect;
import java.lang.reflect.*;
public final class GestureCompatibilityTest {
 public static void main(String[] args) throws Exception {
  Class<?> ext = Class.forName("com.android.server.vibrator.VibratorManagerServiceExtImpl");
  Class<?> unsafeClass = Class.forName("sun.misc.Unsafe");
  Field field = unsafeClass.getDeclaredField("theUnsafe"); field.setAccessible(true);
  Object instance = unsafeClass.getMethod("allocateInstance", Class.class).invoke(field.get(null), ext);
  Class<?> combined = Class.forName("android.os.CombinedVibration");
  Class<?> caller = Class.forName("com.android.server.vibrator.VibrationSession$CallerInfo");
  Constructor<?> ctor = caller.getDeclaredConstructor(VibrationAttributes.class,int.class,int.class,String.class,String.class); ctor.setAccessible(true);
  Method parallel = combined.getMethod("createParallel", VibrationEffect.class);
  Method convert = ext.getMethod("convertVibrationEffect", combined, caller);
  String[] names = {"navigation-pattern", "other-app", "notification-usage", "other-duration", "repeating-pattern", "predefined-effect"};
  for (int i=0;i<names.length;i++) {
   VibrationEffect effect = i==5 ? VibrationEffect.createPredefined(VibrationEffect.EFFECT_TICK)
     : VibrationEffect.createWaveform(new long[]{0, i==3?66:65}, i==4?0:-1);
   VibrationAttributes attrs = new VibrationAttributes.Builder().setUsage(i==2?49:18).build();
   Object info = ctor.newInstance(attrs,2000,0,i==1?"com.android.shell":"com.android.systemui","local compatibility test");
   Object result = convert.invoke(instance, parallel.invoke(null,effect), info);
   if ((result!=null)!=(i==0)) throw new AssertionError(names[i]+": "+result);
   if(i==0 && !result.toString().contains("CLICK")) throw new AssertionError("Expected native click: "+result);
   System.out.println("PASS "+names[i]+(result==null?" unchanged":" -> "+result));
  }
  System.out.println("PASS 6 cases; no vibration submitted to hardware");
 }
}
