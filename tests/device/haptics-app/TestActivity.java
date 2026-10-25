package dev.coloros.panther.hapticstest;
public class TestActivity extends android.app.Activity {
 protected void onCreate(android.os.Bundle state) {
  super.onCreate(state);
  android.widget.TextView text=new android.widget.TextView(this);
  text.setText("Testing Pixel haptics");text.setTextSize(22);text.setGravity(17);setContentView(text);
  new Thread(new Runnable(){ public void run(){
   try {
    Object manager=TestActivity.this.getSystemService("linearmotor");
    if(manager==null)throw new AssertionError("OEM service missing");
    Class<?> type=manager.getClass(), waveform=Class.forName("com.oplus.os.WaveformEffect"), builder=Class.forName("com.oplus.os.WaveformEffect$Builder");
    for(int id:new int[]{0,2,156}) {
     Object b=builder.getConstructor().newInstance();
     builder.getMethod("setEffectType",int.class).invoke(b,id);
     builder.getMethod("setEffectStrength",int.class).invoke(b,1600);
     builder.getMethod("setStrengthSettingEnabled",boolean.class).invoke(b,false);
     builder.getMethod("setUsageHint",int.class).invoke(b,13);
     type.getMethod("vibrate",waveform).invoke(manager,builder.getMethod("build").invoke(b));
     android.util.Log.i("PixelHapticsLiveTest","Requested effect "+id);
     Thread.sleep(400);
    }
    android.util.Log.i("PixelHapticsLiveTest","Requests completed");
   } catch(Throwable error) {android.util.Log.e("PixelHapticsLiveTest","FAIL",error);}
   runOnUiThread(new Runnable(){public void run(){finish();}});
  }}).start();
 }
}
