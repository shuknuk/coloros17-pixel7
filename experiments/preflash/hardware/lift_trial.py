"""Offline A/B variant for a pinned Pixel build. Run from the server .local directory."""
import hashlib
from pathlib import Path
import subprocess
import sys
import zipfile

sys.path.insert(0, str(Path("../scripts").resolve()))
from dex_hiddenapi import hiddenapi_flags, restore_hiddenapi_flags
from patch_pixel_oppo_app_brand import class_hashes

KEY = '"wake_gesture_enabled"'
OEM = '"oplus_customize_gesture_wake_up_arouse"'
BASE = "com/android/server/policy/PhoneWindowManager"
TARGETS = {BASE + ".smali": ("updateSettings", "v0", "getIntForUser"),
           BASE + "$SettingsObserver.smali": ("observe", "v1", "getUriFor")}


def edit(text, target):
    method, reg, consumer = TARGETS[target]
    anchor = f'const-string/jumbo {reg}, {KEY}'
    if text.count(KEY) != 1 or text.count(anchor) != 1 or OEM in text:
        raise ValueError("Unexpected setting references")
    before, after = text.split(anchor)
    if before.split(".method ")[-1].splitlines()[0] != method + "()V":
        raise ValueError("Unexpected method")
    if "Landroid/provider/Settings$Secure;->" + consumer not in after.strip().splitlines()[0]:
        raise ValueError("Unexpected setting consumer")
    return text.replace(KEY, OEM)


def build(out):
    src = Path("work/final_jars/services.jar")
    tool = Path("tools/apktool.jar")
    for path, digest in [(src, "0a8572f63c3bc4e0106e2b7fa18378021f8fd868beef03cec5988082a00d4741"),
                         (tool, "66cf4524a4a45a7f56567d08b2c9b6ec237bcdd78cee69fd4a59c8a0243aeafa")]:
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("Unexpected input " + str(path))
    out.mkdir()
    java = ["java", "-Djava.io.tmpdir=" + str(out.resolve()), "-Xmx3g", "-jar", tool]
    def decode(dex, name):
        jar = out / (name + ".jar")
        with zipfile.ZipFile(jar, "x") as z:
            z.writestr("classes.dex", dex)
        subprocess.run([*java, "d", "-j", "4", "-r", "-p", out/"fw", "-o", out/name, jar], check=True)
        return out/name/"smali"

    with zipfile.ZipFile(src) as old:
        raw = old.read("classes3.dex")
        flags = hiddenapi_flags(raw)
        root = decode(raw, "trial")
        before = class_hashes(root)
        for target in TARGETS:
            path = root/target
            path.write_text(edit(path.read_text(), target))
        expected = class_hashes(root)
        subprocess.run([*java, "b", "-j", "4", "-p", out/"fw", "-o", out/"built.jar", root.parent], check=True)
        with zipfile.ZipFile(out/"built.jar") as z:
            dex = z.read("classes.dex")
        if hiddenapi_flags(dex) != flags:
            dex = restore_hiddenapi_flags(dex, flags)
        if hiddenapi_flags(dex) != flags:
            raise ValueError("Hidden API mismatch")
        (out/"trial.dex").write_bytes(dex)
        subprocess.run(["tools/dexdump", "-c", out/"trial.dex"], check=True)
        after = class_hashes(decode(dex, "check"))
        if after != expected or {k for k in before if before[k] != after[k]} != set(TARGETS):
            raise ValueError("Unexpected class diff")
        with zipfile.ZipFile(out/"services-lift-trial.jar", "x") as new:
            for info in old.infolist():
                new.writestr(info, dex if info.filename == "classes3.dex" else old.read(info))
        print("Round trip OK", len(after), "classes,", len(flags), "flags, two key substitutions")


if __name__ == "__main__":
    build(Path(sys.argv[1]))
