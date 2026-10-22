#!/usr/bin/env python3
"""Use Android haptic effects on panther instead of the donor waveform override."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import zipfile
from finalize_framework_jar import canonical_smali as base_normalized
from finalize_framework_jar import APKTOOL_SHA
from dex_hiddenapi import hiddenapi_flags, restore_hiddenapi_flags

JAR_SHA = 'af081a760c95deb4d9256c52fea8b30bfb58fc971db9ab91c899280093f8c476'
CLASS_SHA = '1477bd05b4d3bd58994f36e7e3c12d3e895779291d7488a2a5cdfef1a0520cdd'
CLASS = Path('com/android/server/vibrator/OplusHapticFeedbackVibrationProvider.smali')


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def normalized(text):
    text = base_normalized(text)
    # Numeric hidden-API flags are independently compared before this spelling
    # normalization. Zero whitelist and omitted zero must be numerically equal.
    text = re.sub(r'(?m)^(\.method [^\n]*?)\bwhitelist ', r'\1', text)
    return re.sub(r'(?m)^(\.field .*static .*:[IJ]) = 0x0L?$', r'\1', text)


def class_hashes(root):
    return {str(p.relative_to(root)): hashlib.sha256(normalized(p.read_text()).encode()).hexdigest()
            for p in root.rglob('*.smali')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('input', 'decoded', 'work', 'apktool', 'dexdump'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    if sha(args.apktool) != APKTOOL_SHA:
        raise ValueError('Unexpected apktool build')
    source = args.decoded / 'smali_classes2'
    if sha(args.input) != JAR_SHA or sha(source / CLASS) != CLASS_SHA:
        raise ValueError('Unexpected framework JAR or haptic provider class')
    args.work.mkdir(parents=True, exist_ok=False)
    before = class_hashes(source)
    assembly = args.work / 'assemble'
    shutil.copytree(source, assembly / 'smali')
    shutil.copyfile(args.decoded / 'apktool.yml', assembly / 'apktool.yml')
    target = assembly / 'smali' / CLASS
    original = target.read_text()
    match = re.search(r'(?ms)^\.method public getOverrideVibrationForHapticFeedback\(I\)Landroid/os/VibrationEffect;\n.*?^\.end method', original)
    if not match or match[0].count('    .locals 7\n') != 1:
        raise ValueError('Unexpected haptic override method')
    body = match[0]
    # The new first conditional takes cond_0; retain existing branch targets.
    body = re.sub(r':cond_([0-9a-f]+)', lambda m: ':cond_' + format(int(m[1], 16) + 1, 'x'), body)
    anchor = '    .param p1, "constant"    # I\n'
    if body.count(anchor) != 1:
        raise ValueError('Unexpected parameter metadata')
    body = body.replace(anchor, '''    .param p1, "constant"    # I

    const-string v0, "panther"

    sget-object v1, Landroid/os/Build;->HARDWARE:Ljava/lang/String;

    invoke-virtual {v0, v1}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z

    move-result v0

    if-eqz v0, :cond_0

    sparse-switch p1, :pixel_haptic_ids

    const/4 v0, 0x0
    return-object v0

    :pixel_click
    const/4 v0, 0x0
    goto :pixel_effect

    :pixel_tick
    const/4 v0, 0x2
    goto :pixel_effect

    :pixel_texture
    const/16 v0, 0x15
    goto :pixel_effect

    :pixel_heavy
    const/4 v0, 0x5

    :pixel_effect
    invoke-static {v0}, Landroid/os/VibrationEffect;->get(I)Landroid/os/VibrationEffect;
    move-result-object v0
    return-object v0

    :pixel_triple
    invoke-static {}, Landroid/os/VibrationEffect;->startComposition()Landroid/os/VibrationEffect$Composition;
    move-result-object v0
    const/4 v1, 0x1
    const v2, 0x3f333333    # 0.7f
    const/4 v3, 0x0
    invoke-virtual {v0, v1, v2, v3}, Landroid/os/VibrationEffect$Composition;->addPrimitive(IFI)Landroid/os/VibrationEffect$Composition;
    const/16 v3, 0x2d
    invoke-virtual {v0, v1, v2, v3}, Landroid/os/VibrationEffect$Composition;->addPrimitive(IFI)Landroid/os/VibrationEffect$Composition;
    invoke-virtual {v0, v1, v2, v3}, Landroid/os/VibrationEffect$Composition;->addPrimitive(IFI)Landroid/os/VibrationEffect$Composition;
    invoke-virtual {v0}, Landroid/os/VibrationEffect$Composition;->compose()Landroid/os/VibrationEffect;
    move-result-object v0
    return-object v0

    :cond_0
''', 1)
    # IDs are named in the donor OplusHapticFeedbackConstants class. Native
    # Android IDs keep the existing Android provider; OEM IDs use Pixel effects.
    payload = """
    :pixel_haptic_ids
    .sparse-switch
        0x12c -> :pixel_heavy
        0x12d -> :pixel_tick
        0x12e -> :pixel_texture
        0x12f -> :pixel_click
        0x130 -> :pixel_triple
        0x131 -> :pixel_texture
        0x132 -> :pixel_tick
        0x133 -> :pixel_texture
        0x134 -> :pixel_texture
        0x135 -> :pixel_heavy
    .end sparse-switch
"""
    body = body.removesuffix('.end method') + payload + '.end method'
    target.write_text(original[:match.start()] + body + original[match.end():])
    expected = class_hashes(assembly / 'smali')

    def run(command, name):
        with (args.work / name).open('w') as log:
            subprocess.run([str(a) for a in command], stdout=log, stderr=subprocess.STDOUT, check=True)

    dex_jar = args.work / 'haptics-dex.jar'
    run(['java', '-Xmx2g', '-jar', args.apktool, 'b', assembly, '-o', dex_jar], 'build.log')
    output = args.work / 'oplus-services.jar'
    with zipfile.ZipFile(args.input) as old, zipfile.ZipFile(dex_jar) as built, zipfile.ZipFile(output, 'w') as new:
        dex = built.read('classes.dex')
        original_flags = hiddenapi_flags(old.read('classes2.dex'))
        if hiddenapi_flags(dex) != original_flags:
            dex = restore_hiddenapi_flags(dex, original_flags)
        if original_flags != hiddenapi_flags(dex):
            raise ValueError('Changed numeric hidden-API restrictions')
        for info in old.infolist():
            data = old.read(info.filename)
            if re.match(r'META-INF/.*\.(SF|RSA|DSA|EC)$', info.filename, re.I) or b'-Digest:' in data:
                raise ValueError('Unexpected signed framework JAR')
            new.writestr(info, dex if info.filename == 'classes2.dex' else data)
    with zipfile.ZipFile(dex_jar, 'w') as restored:
        restored.writestr('classes.dex', dex)
    verified_dex = args.work / 'verified.dex'
    verified_dex.write_bytes(dex)
    run([args.dexdump, '-c', verified_dex], 'dexdump.log')
    roundtrip = args.work / 'roundtrip'
    run(['java', '-Xmx2g', '-jar', args.apktool, 'd', '-r', '-o', roundtrip, dex_jar], 'roundtrip.log')
    after = class_hashes(roundtrip / 'smali')
    if expected != after:
        changed = sorted(k for k in expected if expected.get(k) != after.get(k))
        raise ValueError('Unexpected rebuilt class content: ' + str(changed[:20]))
    behavior_changed = [k for k in before if before[k] != after[k]]
    if behavior_changed != [str(CLASS)]:
        raise ValueError('Unexpected behavior scope: ' + str(behavior_changed))
    with zipfile.ZipFile(args.input) as old, zipfile.ZipFile(output) as new:
        if old.namelist() != new.namelist():
            raise ValueError('Changed archive entries')
        for name in old.namelist():
            if name != 'classes2.dex' and old.read(name) != new.read(name):
                raise ValueError('Changed unrelated entry: ' + name)
    report = {'input_sha256': JAR_SHA, 'output_sha256': sha(output),
              'changed_class': str(CLASS), 'other_rebuilt_classes_unchanged': len(before) - 1,
              'only_rebuilt_dex': 'classes2.dex', 'other_archive_entries_identical': True,
              'numeric_hiddenapi_flags_unchanged': len(original_flags),
              'guard': 'Build.HARDWARE == panther', 'haptic_effect_source': 'Android provider plus Pixel effects for OEM IDs 300–309',
              'oem_hardware_capabilities_enabled': False, 'pixel_vibrator_hal_modified': False,
              'android_dexdump_verified': True, 'runtime_verified': False}
    (args.work / 'patch-report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
