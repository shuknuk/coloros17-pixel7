"""Take paired read-only snapshots. Nothing polls the device during the idle gap."""
from pathlib import Path
import subprocess
import tempfile
from capture import ADB, ROOT, SERIAL

QUERIES = {
    "boot": "cat /proc/sys/kernel/random/boot_id",
    "uptime": "cat /proc/uptime",
    "battery": "dumpsys battery",
    "power": "dumpsys power",
    "alarms": "dumpsys alarm",
    "stats": "dumpsys batterystats --charged",
    "suspend": "dumpsys suspend_control_internal",
    "sensors": "dumpsys sensorservice",
    "policy": "dumpsys window policy",
    "services": "service list",
    "lift": "settings get secure oplus_customize_gesture_wake_up_arouse",
    "wake": "settings get secure wake_gesture_enabled",
    "tap": "settings get secure doze_tap_gesture",
    "double": "settings get secure doze_double_tap_gesture",
    "aod": "settings get secure doze_always_on",
    "reverse": "settings get system wireless_reverse_charging_state",
    "logs": "logcat -d -t 1500 -v epoch GestureLog_ScreenOffGestureService:V OplusBatteryServiceFeature:V DozeTriggers:V OplusBlackScreenGestureDoubleTapController:V *:S",
}


def read(command):
    return subprocess.check_output([str(ADB), "-s", SERIAL, "shell", *command.split()],
                                   timeout=60, stderr=subprocess.STDOUT).decode(errors="replace").strip()


def snapshot(out, run):
    if run("getprop ro.product.device") != "panther" or "package:com.oplus.battery" not in run(
            "pm list packages com.oplus.battery").splitlines():
        raise RuntimeError("Expected a Pixel 7 with ColorOS Battery installed")
    out.mkdir()
    data = {}
    for name, command in QUERIES.items():
        try:
            value = run(command)
        except subprocess.SubprocessError:
            value = ""
        (out / (name + ".txt")).write_text(value)
        if not value or any(s in value for s in ("Permission Denial", "Can't find service", "SecurityException")):
            print("Check unavailable or restricted output:", name)
        else:
            data[name] = value
    return data


def compare(first, second):
    notes = []
    if not first.get("boot") or first["boot"] != second.get("boot"):
        notes.append("Same boot unconfirmed. Discard cumulative counter comparisons.")
    if first.get("aod") != second.get("aod"):
        notes.append("AOD setting changed during the sample.")
    if second.get("lift") == "1" and second.get("wake") in ("0", "null"):
        notes.append("OEM lift enabled, Android wake gate off or unset. Check active sensor 22 and 25 clients.")
    if "vendor.google.wireless_charger.IWirelessCharger/default" in second.get("services", ""):
        notes.append("Google charger listed. Reverse capability and client access remain unverified.")
    if "CameraActuatorPowerMode" in second.get("power", ""):
        notes.append("Check CameraActuatorPowerMode in the active wake lock section and compare duration.")
    return notes


if __name__ == "__main__":
    private = ROOT / ".local/research"
    private.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="power-", dir=private))
    print("Private results", folder)
    before = snapshot(folder / "before", read)
    input("Disconnect USB, leave the screen off and untouched, then reconnect and press Enter. ")
    after = snapshot(folder / "after", read)
    for message in compare(before, after):
        print(message)
