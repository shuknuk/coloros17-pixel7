# Visual trials

All probes are offline. The candidate and original manifests remain untouched.

## Wallpaper contrast

The staged Wallpapers, Settings and Pixel Tweaks APKs separately passed APK v3 verification with three different signer certificates. Settings declares android.uid.system. Replacing the Wallpapers DEX would invalidate the original signature and a different signer would break normal update continuity. No donor key was sought. Leave package checks intact.

In the final framework.jar, Window.setColorMode and Window.setDesiredHdrHeadroom each call the corresponding LayoutParams setter and dispatch changed attributes. A framework alternative would avoid repackaging Wallpapers, but affects code loaded across the system. HdrDecision.java models a potential filter confined to the exact activity, hardware and observed HDR arguments. It passes through wide gamut, resets and unknown owners. This cannot identify the calling helper by itself. No hook is installed. Verify the actual activity, window owner, HDR application and visible effect first. If a wrapper obscures the activity, leave the request unchanged.

## Fingerprint overlay

Final framework.jar classes7.dex contains the 2024 to 2009 type assignment. SystemUI UdfpsControllerOverlay constructs coreLayoutParams with 2024. Its addViewNowOrLater closure passes those params to addView after updating dimensions. PixelUdfps.onUiEvent(1) posts the change to the main thread. The callback can arrive after the original window has been attached. The assignment alone does not establish that WindowManager accepted a different type. A subsequent updateViewLayout uses the same parameter object. Avoid adding a forced relayout or changing authentication or touch regions.

Compare dumpsys window and SurfaceFlinger layers at lock, notification shade, enrollment, app authentication and dismissal. Record actual UDFPS type, bounds and layer versus the shade. Check for stale views after event 2. If the issue is a lingering icon, review the nested view.post in PixelUdfps, which checks attachment but does not invalidate pending icon work on dismissal. Require an observed race before introducing a session token.

## Pixel Tweaks Settings entry

SettingsLib TileUtils queries IA_SETTINGS for provisioned users, checks ResolveInfo.system and reads com.android.settings.category. CategoryKey includes com.android.settings.category.ia.system. The existing privileged Pixel Tweaks app has only a launcher filter. tile_trial.py adds discovery metadata to a separate manifest, preserving permissions, launcher and activity. OEM category filtering still needs device verification. Keep the launcher as fallback. A manifest-only APK is a compile check, never an installation package.

From this directory run the following tests.

```sh
out=$(mktemp -d ../../../.local/visual.XXXXXX)
python3 test_tile.py
python3 tile_trial.py "$out/AndroidManifest.xml"
sdk="$HOME/Library/Android/sdk"
"$sdk/build-tools/37.0.0/aapt2" link -I "$sdk/platforms/android-37.0/android.jar" --manifest "$out/AndroidManifest.xml" -o "$out/manifest-only.apk"
javac --release 11 -d "$out" HdrDecision.java
java -cp "$out" HdrDecision
```
