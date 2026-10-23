#!/usr/bin/env python3
"""Blank the Pixel display on the initial ColorOS doze handoff."""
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

JAR_SHA = '13a844d28f30fbbfda7aa82cc102694bb2d13034ed9049ce323ef624e21451e3'
CLASS_SHA = '41b7f13722424e81b6463a5fa30d18cb283319207d0d52db9d6e0ac5de2401c3'
CLASS = Path('com/android/server/dreams/DreamManagerService.smali')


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
    source = args.decoded / 'smali'
    if sha(args.input) != JAR_SHA or sha(source / CLASS) != CLASS_SHA:
        raise ValueError('Unexpected framework JAR or dream manager class')
    args.work.mkdir(parents=True, exist_ok=False)
    before = class_hashes(source)
    assembly = args.work / 'assemble'
    shutil.copytree(source, assembly / 'smali')
    shutil.copyfile(args.decoded / 'apktool.yml', assembly / 'apktool.yml')
    target = assembly / 'smali' / CLASS
    original = target.read_text()
    match = re.search(r'(?ms)^\.method startDozingInternal\(Landroid/os/IBinder;IIFZ\)V\n.*?^\.end method', original)
    if not match:
        raise ValueError('Unexpected doze method')
    anchor = '    .line 1053\n'
    if match[0].count(anchor) != 1 or 'if-ne v1, p1, :cond_0' not in match[0]:
        raise ValueError('Expected existing dream-token validation')
    # Run only after the existing current-token and canDoze checks. An initial
    # UNKNOWN request otherwise leaves this Pixel panel on throughout the OEM
    # 500 ms animation. Later explicit AOD states and all brightness values pass
    # through unchanged; wake/cancellation and credential handling stay stock.
    guard = """    if-nez p2, :pixel_doze_state_ready

    sget-object v1, Landroid/os/Build;->HARDWARE:Ljava/lang/String;
    const-string v2, "panther"
    invoke-virtual {v2, v1}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v1
    if-eqz v1, :pixel_doze_state_ready

    iget-object v1, p0, Lcom/android/server/dreams/DreamManagerService;->mCurrentDream:Lcom/android/server/dreams/DreamManagerService$DreamRecord;
    iget-boolean v2, v1, Lcom/android/server/dreams/DreamManagerService$DreamRecord;->isDozing:Z
    if-nez v2, :pixel_doze_state_ready

    iget-object v1, v1, Lcom/android/server/dreams/DreamManagerService$DreamRecord;->name:Landroid/content/ComponentName;
    if-eqz v1, :pixel_doze_state_ready
    invoke-virtual {v1}, Landroid/content/ComponentName;->getClassName()Ljava/lang/String;
    move-result-object v1
    const-string v2, "com.android.systemui.doze.DozeService"
    invoke-virtual {v2, v1}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v1
    if-eqz v1, :pixel_doze_state_ready

    const/4 p2, 0x1
    const-string v1, "DreamManagerService"
    const-string v2, "Pixel initial doze handoff: UNKNOWN -> OFF"
    invoke-static {v1, v2}, Landroid/util/Slog;->i(Ljava/lang/String;Ljava/lang/String;)I

    :pixel_doze_state_ready

"""
    body = match[0].replace(anchor, guard + anchor, 1)
    target.write_text(original[:match.start()] + body + original[match.end():])
    expected = class_hashes(assembly / 'smali')

    def run(command, name):
        with (args.work / name).open('w') as log:
            subprocess.run([str(a) for a in command], stdout=log, stderr=subprocess.STDOUT, check=True)

    dex_jar = args.work / 'pixel-doze-dex.jar'
    run(['java', '-Xmx2g', '-jar', args.apktool, 'b', assembly, '-o', dex_jar], 'build.log')
    output = args.work / 'services.jar'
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
              'fix': 'panther initial SystemUI doze UNKNOWN -> OFF after token validation',
              'later_aod_states_unchanged': True, 'brightness_and_wake_policy_unchanged': True,
              'android_dexdump_verified': True, 'runtime_verified': False}
    (args.work / 'patch-report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
