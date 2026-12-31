#!/usr/bin/env python3
"""Fall back WakeGestureListener from absent sensor 23 to Pixel pickup sensor 25."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import zipfile
from dex_hiddenapi import hiddenapi_flags, restore_hiddenapi_flags
from patch_pixel_oppo_app_brand import class_hashes

CLASS = Path('com/android/server/policy/WakeGestureListener.smali')


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('input', 'decoded', 'work', 'apktool', 'dexdump'):
        p.add_argument('--' + name, type=Path, required=True)
    args = p.parse_args()
    args.work.mkdir(parents=True, exist_ok=False)
    source = args.decoded / 'smali_classes3'
    if not (source / CLASS).is_file():
        raise FileNotFoundError(source / CLASS)
    before = class_hashes(source)
    assembly = args.work / 'assemble'
    shutil.copytree(source, assembly / 'smali')
    yml = (args.decoded / 'apktool.yml').read_text()
    (assembly / 'apktool.yml').write_text(yml.split('unknownFiles:')[0])

    target = assembly / 'smali' / CLASS
    text = target.read_text()
    anchor = '''    const/16 v1, 0x17

    invoke-virtual {v0, v1}, Landroid/hardware/SensorManager;->getDefaultSensor(I)Landroid/hardware/Sensor;

    move-result-object v0

    iput-object v0, p0, Lcom/android/server/policy/WakeGestureListener;->mSensor:Landroid/hardware/Sensor;'''
    if text.count(anchor) != 1:
        raise ValueError('Unexpected WakeGestureListener sensor lookup')
    replacement = anchor + '''

    if-nez v0, :pixel_wake_has_sensor

    iget-object v0, p0, Lcom/android/server/policy/WakeGestureListener;->mSensorManager:Landroid/hardware/SensorManager;

    const/16 v1, 0x19

    invoke-virtual {v0, v1}, Landroid/hardware/SensorManager;->getDefaultSensor(I)Landroid/hardware/Sensor;

    move-result-object v0

    iput-object v0, p0, Lcom/android/server/policy/WakeGestureListener;->mSensor:Landroid/hardware/Sensor;

    :pixel_wake_has_sensor'''
    target.write_text(text.replace(anchor, replacement, 1))
    expected = class_hashes(assembly / 'smali')

    def run(cmd, log):
        with (args.work / log).open('w') as stream:
            subprocess.run([str(a) for a in cmd], stdout=stream, stderr=subprocess.STDOUT, check=True)

    java = ['java', '-XX:+UseSerialGC', '-XX:ActiveProcessorCount=2', '-Xmx2g']
    built = args.work / 'wake-dex.jar'
    run([*java, '-jar', args.apktool, 'b', assembly, '-o', built], 'build.log')
    output = args.work / 'services.jar'
    with zipfile.ZipFile(args.input) as old, zipfile.ZipFile(built) as compiled, zipfile.ZipFile(output, 'w') as new:
        flags = hiddenapi_flags(old.read('classes3.dex'))
        dex = compiled.read('classes.dex')
        if hiddenapi_flags(dex) != flags:
            dex = restore_hiddenapi_flags(dex, flags)
        assert hiddenapi_flags(dex) == flags
        for info in old.infolist():
            new.writestr(info, dex if info.filename == 'classes3.dex' else old.read(info.filename))
    (args.work / 'verified.dex').write_bytes(dex)
    run([args.dexdump, '-c', args.work / 'verified.dex'], 'dexdump.log')
    with zipfile.ZipFile(built, 'w') as verify:
        verify.writestr('classes.dex', dex)
    run([*java, '-jar', args.apktool, 'd', '-r', '-o', args.work / 'roundtrip', built], 'roundtrip.log')
    after = class_hashes(args.work / 'roundtrip/smali')
    if after != expected or [k for k in before if before[k] != after[k]] != [str(CLASS)]:
        raise ValueError('Unexpected WakeGestureListener roundtrip diff')
    report = {
        'input_sha256': sha(args.input),
        'output_sha256': sha(output),
        'changed_class': str(CLASS),
        'fallback_sensor': 25,
        'hiddenapi_flags_preserved': len(flags),
        'runtime_verified': False,
    }
    (args.work / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
