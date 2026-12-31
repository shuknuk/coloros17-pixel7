"""Read-only capture for an already connected, authorized Pixel 7 running ColorOS."""
from datetime import datetime
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
ADB = ROOT / ".local/tools/platform-tools/adb"
SERIAL = "2A181FDH200BDU"
TAGS = ("AndroidRuntime", "ActivityManager", "HdrWindowHelper", "SmoothTransitionController", "DreamManagerService",
        "DozeService", "DozeMachine", "OplusDozeServiceExImpl", "AODDisplayUtil",
        "BaseDisplayUtil", "DisplayPowerController", "DisplayPowerController2",
        "PowerManagerService", "SurfaceFlinger", "OplusAodControllerEx", "KeyguardViewMediator")
PHASES = (
    ("baseline", "Open Settings before entering Wallpaper & style"),
    ("personal", "Open Wallpaper & style and leave it visible"),
    ("returned", "Return to Settings"),
    ("aod", "Lock with the power button and wait for ordinary AOD"),
    ("wake", "Wake to the lock screen"),
    ("interrupt", "Try a rapid sleep/wake, then wait for the display to settle"),
)


def capture(adb, private, prompt=input):
    base = [str(adb), "-s", SERIAL]
    def read(*command):
        return subprocess.check_output(base + ["shell", *command], timeout=25)

    if read("getprop", "ro.product.device").strip() != b"panther":
        raise RuntimeError("Unexpected device")
    if b"package:com.oplus.wallpapers" not in read("pm", "list", "packages").splitlines():
        raise RuntimeError("ColorOS Wallpapers package missing")
    private.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(dir=private, prefix="display-"))
    print("Private capture directory", out)
    errors = []
    with (out / "events.log").open("wb") as log, (out / "markers.txt").open("w") as marks:
        command = base + ["logcat", "-v", "epoch", "-T", "1", *[t + ":V" for t in TAGS], "*:S"]
        process = subprocess.Popen(command, stdout=log)
        try:
            for label, instruction in PHASES:
                prompt(instruction + ". Press Enter when ready. ")
                if process.poll() is not None:
                    raise RuntimeError("Log stream stopped")
                for service in ("window", "display", "SurfaceFlinger", "dreams", "power"):
                    try:
                        stamp = read("date", "+%s.%N").decode().strip()
                        print(label, service, stamp, datetime.now().isoformat(), file=marks, flush=True)
                        data = read("dumpsys", service)
                        if not data.strip() or b"Permission Denial" in data or b"Can't find service" in data:
                            errors.append((label, service))
                        (out / (label + "-" + service + ".txt")).write_bytes(data)
                    except subprocess.SubprocessError:
                        errors.append((label, service))
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
        if log.tell() == 0:
            errors.append(("events", "empty"))
    if errors:
        raise RuntimeError(f"Partial capture, inspect {errors}")
    return out


if __name__ == "__main__":
    capture(ADB, ROOT / ".local/research")
