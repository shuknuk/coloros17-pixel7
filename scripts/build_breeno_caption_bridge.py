#!/usr/bin/env python3
"""Compile the small, app-local Breeno caption adapter; does not stage or flash."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('source', 'framework', 'tools', 'output'):
        p.add_argument('--' + name, type=Path, required=True)
    args = p.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    classes, dex = args.output / 'classes', args.output / 'dex'
    classes.mkdir(); dex.mkdir()
    subprocess.run(['javac', '-source', '8', '-target', '8', '-Xlint:-options', '-bootclasspath',
                    str(args.framework), '-d', str(classes), str(args.source)], check=True)
    compiled = args.output / 'classes.jar'
    with zipfile.ZipFile(compiled, 'w') as archive:
        for file in sorted(classes.rglob('*.class')):
            archive.write(file, str(file.relative_to(classes)))
    subprocess.run([str(args.tools / 'd8'), '--min-api', '29', '--lib', str(args.framework),
                    '--output', str(dex), str(compiled)], check=True)
    if [file.name for file in dex.iterdir()] != ['classes.dex']:
        raise ValueError('Expected one adapter DEX')
    output = args.output / 'pixel-breeno-captions.jar'
    with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        info = zipfile.ZipInfo('classes.dex', date_time=(2026, 10, 8, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        archive.writestr(info, (dex / 'classes.dex').read_bytes())
    report = {'jar': str(output), 'sha256': hashlib.sha256(output.read_bytes()).hexdigest(),
              'source_sha256': hashlib.sha256(args.source.read_bytes()).hexdigest(),
              'background_service': False, 'network_access': False, 'editable_text_modified': False}
    (args.output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
