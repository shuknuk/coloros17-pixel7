package dev.coloros.panther.tweaks;

import android.app.Activity;
import android.content.ContentResolver;
import android.content.Intent;
import android.os.Bundle;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.provider.Settings;
import android.view.View;
import android.widget.Button;
import android.widget.CompoundButton;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.SeekBar;
import android.widget.Switch;
import android.widget.TextView;
import android.widget.Toast;

public class MainActivity extends Activity {
    private static final String GOOGLE_ASSIST =
            "com.google.android.googlequicksearchbox/com.google.android.voiceinteraction.GsaVoiceInteractionService";
    private static final String BREENO_ASSIST =
            "com.heytap.speechassist/com.heytap.speechassist.service.VoiceInteractionService";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setTitle("Pixel 7 ColorOS Tweaks");

        ScrollView scroll = new ScrollView(this);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        int pad = (int) (20 * getResources().getDisplayMetrics().density);
        root.setPadding(pad, pad, pad, pad);
        scroll.addView(root);

        ContentResolver cr = getContentResolver();

        addHeader(root, "Assistant & Navigation Bar");
        Switch ctsSwitch = new Switch(this);
        ctsSwitch.setText("Replace Breeno Touch (navbar hold) with Google Circle to Search");
        boolean ctsEnabled = Settings.Secure.getInt(cr, "pixel_circle_to_search", 1) == 1
                || GOOGLE_ASSIST.equals(Settings.Secure.getString(cr, "assistant"));
        ctsSwitch.setChecked(ctsEnabled);
        ctsSwitch.setOnCheckedChangeListener(new CompoundButton.OnCheckedChangeListener() {
            @Override
            public void onCheckedChanged(CompoundButton buttonView, boolean isChecked) {
                try {
                    Settings.Secure.putInt(cr, "pixel_circle_to_search", isChecked ? 1 : 0);
                    Settings.Secure.putInt(cr, "assist_touch_gesture_enabled", 1);
                    Settings.Secure.putString(cr, "assistant", isChecked ? GOOGLE_ASSIST : BREENO_ASSIST);
                    Toast.makeText(MainActivity.this,
                            isChecked ? "Circle to Search enabled on navbar hold" : "Breeno Touch restored on navbar hold",
                            Toast.LENGTH_SHORT).show();
                } catch (SecurityException e) {
                    Toast.makeText(MainActivity.this, "Missing WRITE_SECURE_SETTINGS", Toast.LENGTH_LONG).show();
                }
            }
        });
        root.addView(ctsSwitch);

        addHeader(root, "Breeno Touch & Breeno Memory (Any Content)");
        Switch anyContentSwitch = new Switch(this);
        anyContentSwitch.setText("Enable Breeno Touch & Breeno Memory on any screen content");
        anyContentSwitch.setChecked(Settings.System.getInt(cr, "colordirect_enable", 1) == 1);
        anyContentSwitch.setOnCheckedChangeListener(new CompoundButton.OnCheckedChangeListener() {
            @Override
            public void onCheckedChanged(CompoundButton buttonView, boolean isChecked) {
                try {
                    Settings.System.putInt(cr, "colordirect_enable", isChecked ? 1 : 0);
                    Settings.Secure.putInt(cr, "pixel_breeno_any_content", isChecked ? 1 : 0);
                } catch (SecurityException e) {
                    Toast.makeText(MainActivity.this, "Grant WRITE_SETTINGS / WRITE_SECURE_SETTINGS", Toast.LENGTH_SHORT).show();
                }
            }
        });
        root.addView(anyContentSwitch);

        Button openBreenoTouch = new Button(this);
        openBreenoTouch.setText("Open Breeno Touch Settings");
        openBreenoTouch.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                launchPackage("com.coloros.colordirectservice");
            }
        });
        root.addView(openBreenoTouch);

        Button openBreenoMemory = new Button(this);
        openBreenoMemory.setText("Open Breeno Memory");
        openBreenoMemory.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                launchPackage("com.coloros.aimemory");
            }
        });
        root.addView(openBreenoMemory);

        addHeader(root, "O-Haptics (Pixel 7 Actuator)");
        final TextView strengthLabel = new TextView(this);
        int currentStrength = Settings.System.getInt(cr, "touch_stepless_vibration_intensity", 2000);
        strengthLabel.setText("Touch Haptic Strength: " + currentStrength + " / 2400");
        root.addView(strengthLabel);

        SeekBar strengthBar = new SeekBar(this);
        strengthBar.setMax(2400);
        strengthBar.setProgress(currentStrength);
        strengthBar.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override
            public void onProgressChanged(SeekBar seekBar, int progress, boolean fromUser) {
                strengthLabel.setText("Touch Haptic Strength: " + progress + " / 2400");
                if (fromUser) {
                    try {
                        Settings.System.putInt(cr, "touch_stepless_vibration_intensity", progress);
                    } catch (SecurityException ignored) {}
                }
            }
            @Override public void onStartTrackingTouch(SeekBar seekBar) {}
            @Override public void onStopTrackingTouch(SeekBar seekBar) {
                Vibrator v = getSystemService(Vibrator.class);
                if (v != null) v.vibrate(VibrationEffect.createPredefined(VibrationEffect.EFFECT_CLICK));
            }
        });
        root.addView(strengthBar);

        Switch gentleSwitch = new Switch(this);
        gentleSwitch.setText("Gentle O-Haptics Style (off = Crisp)");
        gentleSwitch.setChecked(Settings.System.getInt(cr, "pixel_ohaptics_style", 0) == 1);
        gentleSwitch.setOnCheckedChangeListener(new CompoundButton.OnCheckedChangeListener() {
            @Override
            public void onCheckedChanged(CompoundButton buttonView, boolean isChecked) {
                try {
                    Settings.System.putInt(cr, "pixel_ohaptics_style", isChecked ? 1 : 0);
                } catch (SecurityException ignored) {}
            }
        });
        root.addView(gentleSwitch);

        setContentView(scroll);
    }

    private void addHeader(LinearLayout parent, String title) {
        TextView tv = new TextView(this);
        tv.setText(title);
        tv.setTextSize(16f);
        int top = (int) (18 * getResources().getDisplayMetrics().density);
        int bot = (int) (6 * getResources().getDisplayMetrics().density);
        tv.setPadding(0, top, 0, bot);
        parent.addView(tv);
    }

    private void launchPackage(String pkg) {
        Intent intent = getPackageManager().getLaunchIntentForPackage(pkg);
        if (intent != null) {
            startActivity(intent);
        } else {
            Toast.makeText(this, pkg + " has no launcher activity", Toast.LENGTH_SHORT).show();
        }
    }
}
