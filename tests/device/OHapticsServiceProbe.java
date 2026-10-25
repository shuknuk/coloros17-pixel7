package dev.coloros.panther;

import android.content.Context;
import android.os.Looper;

/** Reads the real OEM service without submitting vibrations. */
public final class OHapticsServiceProbe {
    public static void main(String[] args) throws Exception {
        Looper.prepareMainLooper();
        Class<?> thread=Class.forName("android.app.ActivityThread");
        Object instance=thread.getMethod("systemMain").invoke(null);
        Context system=(Context)thread.getMethod("getSystemContext").invoke(instance);
        Context shell=system.createPackageContext("com.android.shell",0);
        Object manager=shell.getSystemService("linearmotor");
        if(manager==null)throw new AssertionError("O-Haptics service missing");
        Class<?> type=manager.getClass();
        for(String name:new String[]{"getSettingsTouchEffectStrength","getSettingsRingtoneEffectStrength","getSettingsNotificationEffectStrength","getVibratorTouchStyle"})
            System.out.println(name+"="+type.getMethod(name).invoke(manager));
        System.exit(0);
    }
}
