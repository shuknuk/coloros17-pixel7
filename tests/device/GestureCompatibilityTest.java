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
  String[] names = {"navigation-pattern", "other-app", "notification-usage", "other-duration", "repeating-pattern", "predefined-effect", "keyboard-35ms", "recents-350ms", "keyboard-other-duration", "keyboard-notification", "keyboard-custom-amplitude"};
  for (int i=0;i<names.length;i++) {
   VibrationEffect effect;
   if(i==5) effect=VibrationEffect.createPredefined(VibrationEffect.EFFECT_TICK);
   else if(i>=6) effect=VibrationEffect.createOneShot(i==7?350:i==8?36:35,i==10?100:-1);
   else effect=VibrationEffect.createWaveform(new long[]{0,i==3?66:65},i==4?0:-1);
   VibrationAttributes attrs = new VibrationAttributes.Builder().setUsage(i==2||i==9?49:18).build();
   String pkg=i==1?"com.android.shell":i==6||i>=8?"com.baidu.input_oppo":"com.android.systemui";
   Object info=ctor.newInstance(attrs,2000,0,pkg,"local compatibility test");
   Object result=convert.invoke(instance,parallel.invoke(null,effect),info);
   boolean translated=i==0||i==6||i==7;
   if((result!=null)!=translated) throw new AssertionError(names[i]+": "+result);
   if(translated&&!result.toString().contains(i==6?"TICK":"CLICK")) throw new AssertionError("Wrong native effect: "+result);
   System.out.println("PASS "+names[i]+(result==null?" unchanged":" -> "+result));
  }
  System.out.println("PASS 11 cases; no vibration submitted to hardware");
 }
}
