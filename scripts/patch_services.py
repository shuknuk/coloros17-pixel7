#!/usr/bin/env python3
"""Build/test a narrow immutable Pixel shared-UID bridge in pinned services.jar.

No device operations, platform APK re-signing or global signature-check bypass.
The output is an unbooted ROM preparation input, not an installable package.
"""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import zipfile

JAR_SHA = 'f669c8373f10043d674cc3cd7391627de4d6d958fe5ebb8b5dd303ab46e64270'
APKTOOL_SHA = '66cf4524a4a45a7f56567d08b2c9b6ec237bcdd78cee69fd4a59c8a0243aeafa'
CLASS_SHA = '0456a73b53ebacff608af0b3837b2ba0a29c823bf783594c5de27a0f158da103'
CLASS = 'com/android/server/pm/PackageManagerServiceUtils.smali'
HELPER = 'com/android/server/pm/PixelOemSharedUidBridge'
GOOGLE = 'f76b29d3728db38bf9368ebdaf6d3c3065e1f15019cf952d85d5fa0bfc4a0b24'
OEM = 'e49802409584ce53152a9000820a51e4fa8a723b7bcc263e335240acf100bf9e'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(argv, log):
    with log.open('w') as stream:
        subprocess.run([str(a) for a in argv], stdout=stream, stderr=subprocess.STDOUT, check=True)


def certificate(apk, expected, tools, output):
    result = subprocess.run([str(tools / 'apksigner'), 'verify', '--print-certs-pem', str(apk)],
                            capture_output=True, text=True, check=True)
    match = re.search(r'-----BEGIN CERTIFICATE-----\s*(.*?)\s*-----END CERTIFICATE-----',
                      result.stdout, re.S)
    if not match:
        raise ValueError('No verified APK signing certificate')
    der = base64.b64decode(match.group(1))
    if hashlib.sha256(der).hexdigest() != expected:
        raise ValueError('Unexpected OEM certificate')
    output.write_bytes(der)


def normalized(text):
    # String-ID movements can change the encoding width without changing meaning.
    # Debug line numbers are not executable instructions.
    # smali omits explicit false encoded values when writing static booleans;
    # DEX defines the omitted value as false. Keep every other field initializer.
    text = re.sub(r'(?m)^(\.field (?:[^\n]* )?static [^\n]*:Z) = false$', r'\1', text)
    # Switch payloads require 32-bit alignment. String opcode width changes
    # can add/remove the assembler's padding nop immediately before a payload.
    text = re.sub(r'(?m)^    nop\n(?:[ \t]*\n)*(?=    :[ps]switch_data_\d+\n)', '', text)
    return '\n'.join(line for line in text.replace('const-string/jumbo', 'const-string').splitlines()
                     if line.strip() and not line.strip().startswith('.line '))


def main(args):
    if sha(args.input) != JAR_SHA or sha(args.apktool) != APKTOOL_SHA:
        raise ValueError('services.jar or apktool does not match reviewed input')
    if args.work.exists():
        raise FileExistsError('Use a fresh bridge build directory')
    args.work.mkdir(parents=True)
    repo = Path(__file__).resolve().parents[1]
    bridge = repo / 'rom/bridge'
    bridge_source_sha = sha(bridge / 'src' / (HELPER + '.java'))
    google = args.work / 'google-cert.der'
    oem = args.work / 'oem-cert.der'
    certificate(args.pixel_framework, GOOGLE, args.tools, google)
    certificate(args.oem_framework, OEM, args.tools, oem)
    classes = args.work / 'classes'
    classes.mkdir()
    sources = sorted(bridge.rglob('*.java'))
    run(['javac', '--release', '8', '-d', classes, *sources], args.work / 'javac.log')
    run(['java', '-cp', classes, 'com.android.server.pm.PixelOemSharedUidBridgeTest', google, oem],
        args.work / 'tests.log')
    print((args.work / 'tests.log').read_text(), end='', flush=True)
    stub_jar = args.work / 'compile-only-stubs.jar'
    with zipfile.ZipFile(stub_jar, 'w') as archive:
        for source in (bridge / 'test-stubs').rglob('*.java'):
            relative = source.relative_to(bridge / 'test-stubs').with_suffix('.class')
            archive.write(classes / relative, str(relative))
    dex = args.work / 'dex'
    dex.mkdir()
    run([args.tools / 'd8', '--min-api', '34', '--lib', args.android_jar,
         '--classpath', stub_jar, '--output', dex, classes / (HELPER + '.class')],
        args.work / 'd8.log')
    helper_jar = args.work / 'bridge-dex.jar'
    with zipfile.ZipFile(helper_jar, 'w') as archive:
        archive.write(dex / 'classes.dex', 'classes.dex')
    helper_decode = args.work / 'helper-decoded'
    decoded = args.work / 'services-decoded'
    for source, output, name in ((helper_jar, helper_decode, 'decode-helper'),
                                 (args.input, decoded, 'decode-services')):
        run(['java', '-jar', args.apktool, 'd', '-r', '-o', output, source], args.work / (name + '.log'))
    helper_files = list(helper_decode.rglob('*.smali'))
    if len(helper_files) != 1 or not str(helper_files[0]).endswith(HELPER + '.smali'):
        raise ValueError('Unexpected bridge classes; compile/test stubs must not ship')
    matches = list(decoded.glob('smali*/' + CLASS))
    if len(matches) != 1 or sha(matches[0]) != CLASS_SHA:
        raise ValueError('Unexpected decoded PackageManagerServiceUtils')
    target = matches[0]
    original = target.read_text()
    anchor = '    :goto_4\n    if-eqz p1, :cond_11'
    start = original.index('.method public static verifySignatures(')
    end = original.index('.end method', start)
    if original.count(anchor) != 1 or anchor not in original[start:end]:
        raise ValueError('Shared-UID hook is not at the reviewed verification boundary')
    # v0/packageName and v1/compatMatch are preserved. v2 is scratch before the
    # original shared-UID block. All per-package signing checks precede this hook.
    addition = ('    invoke-static {p0, p3, p1}, L' + HELPER
                + ';->allowsImmutableScan(Lcom/android/server/pm/PackageSetting;'
                  'Landroid/content/pm/SigningDetails;Lcom/android/server/pm/SharedUserSetting;)Z\n\n'
                  '    move-result v2\n\n    if-nez v2, :cond_11\n\n')
    changed = original.replace(anchor, '    :goto_4\n' + addition + '    if-eqz p1, :cond_11')
    if changed.replace(addition, '', 1) != original:
        raise ValueError('Unexpected change beyond the scoped hook')
    before = {str(p.relative_to(decoded)): normalized(p.read_text())
              for p in decoded.glob('smali*/**/*.smali')}
    target.write_text(changed)
    helper_target = target.parent / 'PixelOemSharedUidBridge.smali'
    shutil.copyfile(helper_files[0], helper_target)
    output = args.work / 'services-pixel-bridge.jar'
    run(['java', '-jar', args.apktool, 'b', decoded, '-o', output], args.work / 'rebuild.log')
    # apktool omits the ordinary JAR manifest. Restore it only after ruling out
    # legacy signed-JAR/digest metadata that would become stale after patching.
    with zipfile.ZipFile(args.input) as old, zipfile.ZipFile(output, 'a') as new:
        if any(re.match(r'META-INF/[^/]+\.(SF|RSA|DSA|EC)$', n, re.I) for n in old.namelist()):
            raise ValueError('Signed JAR requires separate signature handling')
        if 'META-INF/MANIFEST.MF' not in new.namelist():
            manifest = old.read('META-INF/MANIFEST.MF')
            if b'-Digest:' in manifest:
                raise ValueError('JAR manifest contains obsolete content digests')
            new.writestr('META-INF/MANIFEST.MF', manifest)
    with zipfile.ZipFile(args.input) as old, zipfile.ZipFile(output) as new:
        for item in old.infolist():
            if item.is_dir():
                continue
            name = item.filename
            if not name.endswith('.dex') and old.read(name) != new.read(name):
                raise ValueError('Non-DEX JAR content changed: ' + name)
    rebuilt = args.work / 'roundtrip-decoded'
    run(['java', '-jar', args.apktool, 'd', '-r', '-o', rebuilt, output], args.work / 'roundtrip.log')
    after = {str(p.relative_to(rebuilt)): normalized(p.read_text())
             for p in rebuilt.glob('smali*/**/*.smali')}
    target_relative = str(target.relative_to(decoded))
    helper_relative = str(helper_target.relative_to(decoded))
    if set(after) != set(before) | {helper_relative}:
        raise ValueError('Unexpected rebuilt class inventory')
    unexpected = [name for name in before if name != target_relative and before[name] != after[name]]
    if unexpected:
        (args.work / 'unexpected-class-changes.json').write_text(json.dumps(unexpected, indent=2))
        raise ValueError(f'Unreviewed changes in {len(unexpected)} original classes')
    if after[target_relative] != normalized(changed):
        raise ValueError('Unexpected roundtrip changes within the patched class')
    if after[helper_relative] != normalized(helper_files[0].read_text()):
        raise ValueError('Unexpected roundtrip changes within the bridge helper')
    invoke = '->allowsImmutableScan('
    if after[target_relative].count(invoke) != 1:
        raise ValueError('Scoped helper call missing or duplicated after rebuild')
    report = {'input_sha256': JAR_SHA, 'output_sha256': sha(output),
              'original_classes_verified_unchanged': len(before) - 1,
              'patched_original_class': CLASS, 'new_class': HELPER,
              'bridge_java_sha256': bridge_source_sha,
              'tests': (args.work / 'tests.log').read_text().strip(),
              'global_signature_checks_disabled': False, 'uid_owner_modified': False,
              'candidate_signer': GOOGLE, 'expected_uid_owner_signer': OEM,
              'immutable_system_paths_only': True, 'device_modified': False,
              'runtime_verified': False, 'flashable_on_pixel': False}
    (args.work / 'bridge-build.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2), flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('input', 'apktool', 'tools', 'android-jar', 'pixel-framework', 'oem-framework', 'work'):
        p.add_argument('--' + name, type=Path, required=True)
    main(p.parse_args())
