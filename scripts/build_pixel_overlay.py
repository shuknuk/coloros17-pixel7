#!/usr/bin/env python3
"""Build the preinstalled Pixel framework overlay without resigning framework-res."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET
import zipfile


def run(*args):
    result = subprocess.run([str(a) for a in args], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True)
    if result.returncode:
        raise RuntimeError(result.stdout[-12000:])
    return result.stdout


def build(args):
    source = args.source or Path(__file__).resolve().parents[1] / 'rom/overlays/framework'
    target = args.target or args.framework
    if args.output.exists():
        raise FileExistsError(args.output)
    overlayable = run(args.tools / 'aapt2', 'dump', 'overlayable', target)
    if re.search(r'(?m)^name="[^"]+"', overlayable):
        raise ValueError('Target overlayable policy requires review')
    resources = run(args.tools / 'aapt2', 'dump', 'resources', target)
    target_bindings = set(re.findall(r'(?m)^\s+resource 0x[0-9a-fA-F]+ (\w+)/([^\s]+)', resources))
    bindings = []
    for values in (source / 'res/values').glob('*.xml'):
        bindings.extend(('array' if item.tag in ('string-array', 'integer-array') else item.tag,
                         item.attrib['name']) for item in ET.parse(values).getroot())
    bindings.extend(('drawable', drawable.stem)
                    for drawable in (source / 'res').glob('drawable*/*.xml'))
    bindings = sorted(set(bindings))
    if not bindings:
        raise ValueError('Empty resource overlay')
    for kind, name in bindings:
        if (kind, name) not in target_bindings:
            raise ValueError('Missing target resource: ' + name)
    args.output.mkdir(parents=True)
    args.keystore.parent.mkdir(parents=True, exist_ok=True)
    if not args.keystore.exists():
        run('keytool', '-genkeypair', '-keystore', args.keystore, '-storepass', 'android',
            '-keypass', 'android', '-alias', 'pixel-overlay', '-keyalg', 'RSA',
            '-keysize', '2048', '-validity', '3650', '-dname', 'CN=Pixel 7 Port')
    compiled = args.output / 'compiled.zip'
    run(args.tools / 'aapt2', 'compile', '--dir', source / 'res', '-o', compiled)
    unsigned, aligned = args.output / 'unsigned.apk', args.output / 'aligned.apk'
    run(args.tools / 'aapt2', 'link', '--no-resource-deduping', '--no-resource-removal',
        '-I', args.framework, '--manifest',
        source / 'AndroidManifest.xml', '-o', unsigned, compiled)
    run(args.tools / 'zipalign', '-f', '4', unsigned, aligned)
    apk = args.output / args.apk_name
    run(args.tools / 'apksigner', 'sign', '--ks', args.keystore, '--ks-key-alias',
        'pixel-overlay', '--ks-pass', 'pass:android', '--key-pass', 'pass:android',
        '--out', apk, aligned)
    (args.output / 'signature.txt').write_text(run(args.tools / 'apksigner', 'verify', '--print-certs', apk))
    with zipfile.ZipFile(apk) as archive:
        if any(n.endswith('.dex') for n in archive.namelist()):
            raise ValueError('Resource overlay contains executable code')
    report = {'apk': str(apk), 'sha256': hashlib.sha256(apk.read_bytes()).hexdigest(),
              'bindings': len(bindings), 'target_sha256': hashlib.sha256(target.read_bytes()).hexdigest(),
              'preinstallation_required': True, 'target_resigned': False, 'runtime_verified': False}
    (args.output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print('Built and signature-verified Pixel overlay:', len(bindings), 'resource bindings.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['tools', 'framework', 'keystore', 'output']:
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--source', type=Path)
    parser.add_argument('--target', type=Path)
    parser.add_argument('--apk-name', default='PixelHardwareBindings.apk')
    build(parser.parse_args())
