#!/usr/bin/env python3
"""Translate known donor gesture and keyboard fallback pulses to Pixel effects."""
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

JAR_SHA = '34cce75c2be59f80adc0553923064c981ad7fd4ec9dc8b11b87eee9020c2a355'
CLASS_SHA = '436d81efdacd414d305f02be3c5858d488774ed1a46552e3968c13affd71e34e'
CLASS = Path('com/android/server/vibrator/VibratorManagerServiceExtImpl.smali')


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
        raise ValueError('Unexpected framework JAR or vibrator extension class')
    args.work.mkdir(parents=True, exist_ok=False)
    before = class_hashes(source)
    assembly = args.work / 'assemble'
    shutil.copytree(source, assembly / 'smali')
    shutil.copyfile(args.decoded / 'apktool.yml', assembly / 'apktool.yml')
    target = assembly / 'smali' / CLASS
    original = target.read_text()
    match = re.search(r'(?ms)^\.method public convertVibrationEffect\(Landroid/os/CombinedVibration;Lcom/android/server/vibrator/VibrationSession\$CallerInfo;\)Landroid/os/CombinedVibration;\n.*?^\.end method', original)
    if not match or match[0].count('    .locals 4\n') != 1:
        raise ValueError('Unexpected effect conversion method')
    anchor = '    .param p2, "callerInfo"    # Lcom/android/server/vibrator/VibrationSession$CallerInfo;\n'
    if match[0].count(anchor) != 1:
        raise ValueError('Unexpected caller metadata')
    guard = """
    const-string v0, "panther"
    sget-object v1, Landroid/os/Build;->HARDWARE:Ljava/lang/String;
    invoke-virtual {v0, v1}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v0
    if-eqz v0, :pixel_original_effect

    const-string v0, "com.android.systemui"
    iget-object v1, p2, Lcom/android/server/vibrator/VibrationSession$CallerInfo;->opPkg:Ljava/lang/String;
    invoke-virtual {v0, v1}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v0
    const/4 v5, 0x0
    if-nez v0, :pixel_haptic_caller
    const-string v0, "com.baidu.input_oppo"
    invoke-virtual {v0, v1}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v0
    if-eqz v0, :pixel_original_effect
    const/4 v5, 0x1

    :pixel_haptic_caller
    iget-object v0, p2, Lcom/android/server/vibrator/VibrationSession$CallerInfo;->attrs:Landroid/os/VibrationAttributes;
    if-eqz v0, :pixel_original_effect
    invoke-virtual {v0}, Landroid/os/VibrationAttributes;->getUsage()I
    move-result v0
    const/16 v1, 0x12
    if-ne v0, v1, :pixel_original_effect
    instance-of v0, p1, Landroid/os/CombinedVibration$Mono;
    if-eqz v0, :pixel_original_effect
    move-object v0, p1
    check-cast v0, Landroid/os/CombinedVibration$Mono;
    invoke-virtual {v0}, Landroid/os/CombinedVibration$Mono;->getEffect()Landroid/os/VibrationEffect;
    move-result-object v0
    instance-of v1, v0, Landroid/os/VibrationEffect$Composed;
    if-eqz v1, :pixel_original_effect
    check-cast v0, Landroid/os/VibrationEffect$Composed;
    invoke-virtual {v0}, Landroid/os/VibrationEffect$Composed;->getRepeatIndex()I
    move-result v1
    const/4 v2, -0x1
    if-ne v1, v2, :pixel_original_effect
    invoke-virtual {v0}, Landroid/os/VibrationEffect$Composed;->getSegments()Ljava/util/List;
    move-result-object v0
    invoke-interface {v0}, Ljava/util/List;->size()I
    move-result v1
    const/4 v2, 0x1
    if-eq v1, v2, :pixel_single_pulse
    const/4 v2, 0x2
    if-ne v1, v2, :pixel_original_effect
    if-nez v5, :pixel_original_effect

    const/4 v1, 0x0
    invoke-interface {v0, v1}, Ljava/util/List;->get(I)Ljava/lang/Object;
    move-result-object v3
    instance-of v4, v3, Landroid/os/vibrator/StepSegment;
    if-eqz v4, :pixel_original_effect
    check-cast v3, Landroid/os/vibrator/StepSegment;
    invoke-virtual {v3}, Landroid/os/vibrator/StepSegment;->getDuration()J
    move-result-wide v8
    const-wide/16 v10, 0x0
    cmp-long v4, v8, v10
    if-nez v4, :pixel_original_effect
    invoke-virtual {v3}, Landroid/os/vibrator/StepSegment;->getAmplitude()F
    move-result v3
    const/4 v4, 0x0
    cmpl-float v4, v3, v4
    if-nez v4, :pixel_original_effect
    const/4 v6, 0x1
    const/4 v7, 0x0
    const-wide/16 v10, 0x41
    goto :pixel_final_pulse

    :pixel_single_pulse
    const/4 v6, 0x0
    const/4 v7, 0x0
    const-wide/16 v10, 0x15e
    if-eqz v5, :pixel_conditional_final_pulse
    const/4 v7, 0x2
    const-wide/16 v10, 0x23

    :pixel_conditional_final_pulse
    :pixel_final_pulse
    invoke-interface {v0, v6}, Ljava/util/List;->get(I)Ljava/lang/Object;
    move-result-object v3
    instance-of v4, v3, Landroid/os/vibrator/StepSegment;
    if-eqz v4, :pixel_original_effect
    check-cast v3, Landroid/os/vibrator/StepSegment;
    invoke-virtual {v3}, Landroid/os/vibrator/StepSegment;->getDuration()J
    move-result-wide v8
    cmp-long v4, v8, v10
    if-nez v4, :pixel_original_effect
    invoke-virtual {v3}, Landroid/os/vibrator/StepSegment;->getAmplitude()F
    move-result v3
    const/high16 v4, -0x40800000    # -1.0f
    cmpl-float v4, v3, v4
    if-nez v4, :pixel_original_effect
    invoke-static {v7}, Landroid/os/VibrationEffect;->get(I)Landroid/os/VibrationEffect;
    move-result-object v0
    invoke-static {v0}, Landroid/os/CombinedVibration;->createParallel(Landroid/os/VibrationEffect;)Landroid/os/CombinedVibration;
    move-result-object v0
    return-object v0

    :pixel_original_effect
"""
    body = match[0].replace('    .locals 4\n', '    .locals 12\n').replace(anchor, anchor + guard)
    target.write_text(original[:match.start()] + body + original[match.end():])
    expected = class_hashes(assembly / 'smali')

    def run(command, name):
        with (args.work / name).open('w') as log:
            subprocess.run([str(a) for a in command], stdout=log, stderr=subprocess.STDOUT, check=True)

    dex_jar = args.work / 'gesture-haptics-dex.jar'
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
              'fix': 'Pixel TOUCH: System UI [0,65] or 350ms becomes CLICK; Baidu 35ms becomes TICK',
              'other_waveforms_preserved': True, 'keyboard_path_modified': 'Only donor Baidu default-amplitude 35ms TOUCH pulses',
              'android_dexdump_verified': True, 'runtime_verified': False}
    (args.work / 'patch-report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
