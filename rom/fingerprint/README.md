# Pixel fingerprint compatibility

The port retains the Pixel Goodix AIDL HAL, secure enrollment and authentication.
Three donor assumptions need adapting:

* The OEM sensor-type utility replaces the HAL type with an absent Oppo property.
  `patch_pixel_fingerprint_type.py` returns the real optical type on panther.
* AuthService adds a legacy sensor unless an Oppo AIDL property is set.
  `patch_pixel_fingerprint_aidl.py` selects the declared native AIDL service on
  panther. Startup cleanup then completes normally.
* SystemUI routes its overlay to an Oppo handler that never initializes on Pixel.
  `PixelUdfps.java`, called after overlay registration, selects the Android
  overlay already present in that APK. It waits for actual optical properties
  and the existing display-mode provider before changing the routing field.
  Readiness retries are bounded to five seconds and do not continue afterward.

`patch_pixel_udfps_overlay.py` modifies one FingerprintManager call site in
framework.jar and adds the helper as a separate DEX. It pins its input, preserves
other JAR members, audits unchanged classes and restores hidden-API flags.
Compile the helper with the Android SDK, convert with d8 and pass its DEX to
that script. The helper also attaches SystemUI’s existing fingerprint icon to its native
touch overlay at the HAL bounds when the overlay reports it is shown. The
parent retains touch handling and removes the icon when it hides.
The SystemUI APK, sensor properties, display callbacks, biometric
strength, credentials and HAL remain unchanged.

`tests/device/PixelUdfpsOverlayTest.java` checks routing against the installed
SystemUI classes in an isolated process. It makes no HAL requests and does not
enroll or authenticate. A real enrollment and subsequent lock-screen unlock
are required to establish functionality.
