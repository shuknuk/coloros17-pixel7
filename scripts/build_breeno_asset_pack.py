#!/usr/bin/env python3
"""Build a resource-only Breeno asset pack with links to original Chinese pages."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import zipfile
from build_pixel_overlay import run


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('source', 'original-apk', 'framework', 'tools', 'keystore', 'output'):
        p.add_argument('--' + name, type=Path, required=True)
    args = p.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    report = json.loads((args.source / 'source-report.json').read_text())
    if digest(args.original_apk) != report['source_apk_sha256']:
        raise ValueError('Breeno APK version mismatch')
    args.output.mkdir(parents=True)
    assembly = args.output / 'source'
    assembly.mkdir()
    shutil.copytree(args.source / 'assets', assembly / 'assets')
    with zipfile.ZipFile(args.original_apk) as original:
        for record in report['files']:
            name = record['path']
            if not name.startswith('assets/') or '..' in Path(name).parts:
                raise ValueError('Unsafe original asset path')
            if not name.endswith('.html'):
                continue
            data = original.read(name)
            if hashlib.sha256(data).hexdigest() != record['source_sha256']:
                raise ValueError('Original asset checksum mismatch')
            path = assembly / 'assets/pixel_original' / name.removeprefix('assets/')
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    values = assembly / 'res/values'
    values.mkdir(parents=True)
    (values / 'strings.xml').write_text('<resources><string name="pixel_language_assets">English</string></resources>\n')
    manifest = assembly / 'AndroidManifest.xml'
    manifest.write_text('''<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="dev.coloros.panther.breeno.assets">
  <uses-sdk android:minSdkVersion="37" android:targetSdkVersion="37" />
  <application android:hasCode="false" android:label="Breeno English assets" />
</manifest>
''')
    compiled = args.output / 'compiled.zip'
    run(args.tools / 'aapt2', 'compile', '--dir', assembly / 'res', '-o', compiled)
    unsigned, aligned = args.output / 'unsigned.apk', args.output / 'aligned.apk'
    run(args.tools / 'aapt2', 'link', '--package-id', '0x7e', '--allow-reserved-package-id',
        '-I', args.framework, '--manifest', manifest, '-A', assembly / 'assets', '-o', unsigned, compiled)
    run(args.tools / 'zipalign', '-f', '4', unsigned, aligned)
    apk = args.output / 'BreenoEnglishAssets.apk'
    run(args.tools / 'apksigner', 'sign', '--ks', args.keystore, '--ks-key-alias', 'pixel-overlay',
        '--ks-pass', 'pass:android', '--key-pass', 'pass:android', '--out', apk, aligned)
    (args.output / 'signature.txt').write_text(run(args.tools / 'apksigner', 'verify', '--print-certs', apk))
    with zipfile.ZipFile(apk) as built:
        if any(n.endswith('.dex') or n.startswith(('lib/', 'assets/dict/', 'assets/ner/')) for n in built.namelist()):
            raise ValueError('Executable code or command dictionaries in English asset pack')
    output = {'apk': str(apk), 'sha256': digest(apk), 'source_apk_sha256': report['source_apk_sha256'],
              'translated_files': len(report['files']), 'visible_text_nodes': report['visible_text_nodes'],
              'original_chinese_pages_available': True, 'original_app_resigned': False,
              'command_dictionaries_modified': False, 'runtime_verified': False}
    (args.output / 'report.json').write_text(json.dumps(output, indent=2) + '\n')
    print(json.dumps(output, indent=2))


if __name__ == '__main__':
    main()
