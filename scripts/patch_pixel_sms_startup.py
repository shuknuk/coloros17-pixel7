#!/usr/bin/env python3
"""Use standard SMS startup on Pixel instead of the donor OEM handoff."""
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

JAR_SHA = 'a9850b7961730a9437b62840f0fdc2ebcd13a8f8264958b7dd3bfe0d8c32f8c1'
CLASS_SHA = '4bc1155b73a653fd0fa24220fc0c5b97ea299d968986b5d9e5bbad7db4916729'
CLASS = Path('com/android/internal/telephony/SmsBroadcastUndelivered.smali')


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
        raise ValueError('Unexpected framework JAR or SMS startup class')
    args.work.mkdir(parents=True, exist_ok=False)
    before = class_hashes(source)
    assembly = args.work / 'assemble'
    shutil.copytree(source, assembly / 'smali')
    shutil.copyfile(args.decoded / 'apktool.yml', assembly / 'apktool.yml')
    target = assembly / 'smali' / CLASS
    original = target.read_text()
    match = re.search(r'(?ms)^\.method public static blacklist initialize\(.*?^\.end method', original)
    if (not match or match[0].count('    .locals 5\n') != 1
            or match[0].count('    :cond_0\n') != 1
            or '->sendMessage(I)V' not in match[0]
            or '->getFeatureFromCache(' not in match[0]):
        raise ValueError('Unexpected OEM SMS startup handoff')
    guard = """    .locals 5

    const-string v0, "panther"
    sget-object v1, Landroid/os/Build;->HARDWARE:Ljava/lang/String;
    invoke-virtual {v0, v1}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v0
    if-nez v0, :cond_0
"""
    body = match[0].replace('    .locals 5\n', guard, 1)
    target.write_text(original[:match.start()] + body + original[match.end():])
    expected = class_hashes(assembly / 'smali')

    def run(command, name):
        with (args.work / name).open('w') as log:
            subprocess.run([str(a) for a in command], stdout=log, stderr=subprocess.STDOUT, check=True)

    dex_jar = args.work / 'sms-startup-dex.jar'
    run(['java', '-Xmx2g', '-jar', args.apktool, 'b', assembly, '-o', dex_jar], 'build.log')
    output = args.work / 'telephony-common.jar'
    with zipfile.ZipFile(args.input) as old, zipfile.ZipFile(dex_jar) as built, zipfile.ZipFile(output, 'w') as new:
        dex = built.read('classes.dex')
        original_flags = hiddenapi_flags(old.read('classes.dex'))
        if hiddenapi_flags(dex) != original_flags:
            dex = restore_hiddenapi_flags(dex, original_flags)
        if original_flags != hiddenapi_flags(dex):
            raise ValueError('Changed numeric hidden-API restrictions')
        for info in old.infolist():
            data = old.read(info.filename)
            if re.match(r'META-INF/.*\.(SF|RSA|DSA|EC)$', info.filename, re.I) or b'-Digest:' in data:
                raise ValueError('Unexpected signed framework JAR')
            new.writestr(info, dex if info.filename == 'classes.dex' else data)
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
            if name != 'classes.dex' and old.read(name) != new.read(name):
                raise ValueError('Changed unrelated entry: ' + name)
    report = {'input_sha256': JAR_SHA, 'output_sha256': sha(output),
              'changed_class': str(CLASS), 'other_rebuilt_classes_unchanged': len(before) - 1,
              'only_rebuilt_dex': 'classes.dex', 'other_archive_entries_identical': True,
              'numeric_hiddenapi_flags_unchanged': len(original_flags),
              'fix': 'Use existing AOSP scan/start-accepting-SMS path on panther',
              'wakelocks_globally_disabled': False, 'message_storage_modified_by_patch': False,
              'radio_hal_modified': False,
              'android_dexdump_verified': True, 'runtime_verified': False}
    (args.work / 'patch-report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
