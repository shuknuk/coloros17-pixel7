package dev.coloros.panther;

import android.content.Context;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.hardware.TriggerEvent;
import android.hardware.TriggerEventListener;
import android.os.Handler;
import android.os.Looper;

/** Reports only tilt/pickup values for a bounded manual wake-gesture test. */
public final class WakeSensorProbe {
    public static void main(String[] args) throws Exception {
        Looper.prepareMainLooper();
        Class<?> thread = Class.forName("android.app.ActivityThread");
        Object instance = thread.getMethod("systemMain").invoke(null);
        Context context = (Context)thread.getMethod("getSystemContext").invoke(instance);
        SensorManager manager = (SensorManager)context.getSystemService(Context.SENSOR_SERVICE);
        Handler handler = new Handler(Looper.myLooper());
        Sensor tilt = manager.getDefaultSensor(22, true);
        Sensor pickup = manager.getDefaultSensor(25, true);
        SensorEventListener listener = new SensorEventListener() {
            public void onSensorChanged(SensorEvent event) {
                System.out.println("tilt value=" + event.values[0]);
            }
            public void onAccuracyChanged(Sensor sensor, int accuracy) {}
        };
        TriggerEventListener trigger = new TriggerEventListener() {
            public void onTrigger(TriggerEvent event) {
                System.out.println("pickup value=" + event.values[0]);
                TriggerEventListener self = this;
                handler.postDelayed(new Runnable() {
                    public void run() { manager.requestTriggerSensor(self, pickup); }
                }, 500);
            }
        };
        System.out.println("tilt available=" + (tilt != null) + " registered="
                + (tilt != null && manager.registerListener(listener, tilt, SensorManager.SENSOR_DELAY_NORMAL)));
        System.out.println("pickup available=" + (pickup != null) + " registered="
                + (pickup != null && manager.requestTriggerSensor(trigger, pickup)));
        handler.postDelayed(new Runnable() {
            public void run() {
                manager.unregisterListener(listener);
                manager.cancelTriggerSensor(trigger, pickup);
                System.out.println("Probe complete");
                System.exit(0);
            }
        }, 30000);
        Looper.loop();
    }
}
