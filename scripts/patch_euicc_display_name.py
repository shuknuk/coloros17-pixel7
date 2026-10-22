#!/usr/bin/env python3
"""Retain the existing eSIM display name when the OEM resolver returns null."""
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

JAR_SHA = '4ffaba8c41c6a7450232c0e6bcca21e6c5cbe4be5556745b2ae55435d444b024'
CLASS_SHA = '3cbb68e40a506aaf06de73037e5b6e6f25568a1058746486774da2053aa59248'
CLASS = Path('com/android/internal/telephony/subscription/SubscriptionManagerService.smali')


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
        raise ValueError('Unexpected framework JAR or subscription manager class')
    args.work.mkdir(parents=True, exist_ok=False)
    before = class_hashes(source)
    assembly = args.work / 'assemble'
    shutil.copytree(source, assembly / 'smali')
    shutil.copyfile(args.decoded / 'apktool.yml', assembly / 'apktool.yml')
    target = assembly / 'smali' / CLASS
    original = target.read_text()
    match = re.search(r'(?ms)^\.method private synthetic blacklist lambda\$updateEmbeddedSubscriptions\$11\(Ljava/lang/Runnable;Ljava/util/List;\)V\n.*?^\.end method', original)
    if not match:
        raise ValueError('Unexpected embedded subscription update method')
    anchor = '    invoke-virtual {v14, v8}, Lcom/android/internal/telephony/subscription/SubscriptionInfoInternal$Builder;->setDisplayName(Ljava/lang/String;)Lcom/android/internal/telephony/subscription/SubscriptionInfoInternal$Builder;'
    if (match[0].count(anchor) != 1 or '->getEsimCarrierName(' not in match[0]
            or match[0].count('    :cond_a\n') != 1):
        raise ValueError('Unexpected eSIM carrier-name resolution')
    body = match[0].replace(anchor, '    if-eqz v8, :cond_a\n\n' + anchor)
    target.write_text(original[:match.start()] + body + original[match.end():])
    expected = class_hashes(assembly / 'smali')

    def run(command, name):
        with (args.work / name).open('w') as log:
            subprocess.run([str(a) for a in command], stdout=log, stderr=subprocess.STDOUT, check=True)

    dex_jar = args.work / 'esim-name-dex.jar'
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
              'fix': 'Keep existing display name if OEM eSIM carrier name is null',
              'radio_hal_modified': False, 'carrier_profiles_modified': False,
              'android_dexdump_verified': True, 'runtime_verified': False}
    (args.work / 'patch-report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
