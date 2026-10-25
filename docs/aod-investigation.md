# Pixel smooth AOD investigation

The current build supports ordinary AOD. The donor's workshop/smooth and
panoramic options are disabled by a separate display-panel capability check.
This investigation has not enabled either option.

## Capability gate

`SmoothTransitionController.initSmoothTransitionState()` reads feature 217
(`0xd9`) through `vendor.oplus.hardware.displaypanelfeature.IDisplayPanelFeature`.
An absent/empty result disables the features and selects `gotoDozeWithOff`.
The result's bits select:

| Bit | Meaning in the donor client |
| --- | --- |
| 1 | Changes the OFF-to-doze policy |
| 2 | Workshop/smooth transition |
| 4 | Panoramic AOD |
| 8 | All-day panoramic AOD |

The client publishes its workshop result as the secure setting
`oplus_keyguard_workshop_aod_support`; it is 0 on dev23. The Pixel has neither
the AIDL service nor the donor HIDL fallback. Clock base, personality clocks,
style widgets and the AOD app are installed, so the gate is not explained by
an absent base clock package.

## Screen-state path

Ordinary requests follow this chain:

```
AODDisplayUtil.requestScreenState
  -> BaseDisplayUtil.setScreenState
  -> BaseDisplayUtil.SetDozeScreenStateRunnable
  -> OplusDozeServiceExImpl.setDozeScreenState
  -> DozeService.setDozeScreenState / DreamService
```

The extension only forwards while the doze service exists and `isDozing()` is
true. It is not a general screen-on/screen-off API. Requests made before dream
initialization can be dropped. The fixed physical power-button path remains a
separate input issue and must not be replaced with panel emulation.

Workshop mode additionally writes feature 217 to the absent panel service:
2 selects the workshop display policy, 3 enters panel-controlled transition,
and returning to 2 exits it. Gallery-clock equivalents are 10/11. These writes
occur in `setDisplayStateByCurrentAodStyleType`,
`enterTransitionScreenStateControl` and its corresponding exit path.
Advertising bit 2 and returning success from empty setters would not reproduce
that handshake or guarantee that the renderer can draw through the transition.

The built-in display lists 60 and 90 Hz normal modes. This does not establish
which low-power panel modes exist, and it is not evidence that Oppo's LTPO/1 Hz
or panoramic brightness interfaces are available.

## Implementation direction

A software transition adapter can use the existing Android doze path once its
lifecycle is ready. It must coordinate a bounded render interval, clock-service
completion, final doze/suspend state and cancellation on wake. If the clock or
dozer disappears, it must return to the existing normal transition promptly.
Panel capability bits should describe only the functionality that adapter
actually implements; panoramic/all-day/PWM/LTPO support must be investigated
separately.

The next prototype should first demonstrate timed entry and exit with the
current clock through the normal doze service, then measure idle behaviour.
Only after that should it publish workshop support to the AOD app. No panel
capabilities, brightness controls, suspend policy or secure-lock behaviour were
changed by this investigation.
