#!/usr/bin/env python3
"""Stage verified resource-only localization APKs and their filesystem labels."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import zipfile


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('tree', 'built', 'output'):
        p.add_argument('--' + name, type=Path, required=True)
    args = p.parse_args()
    records = json.loads((args.built / 'report.json').read_text())
    if any(r['status'] == 'failed' for r in records):
        raise ValueError('Unresolved overlay build failures')
    args.output.mkdir(parents=True, exist_ok=False)
    files, owners, contexts = [], [], []
    config = args.tree / 'config/system_ext_fs_config'
    labels = args.tree / 'config/system_ext_file_contexts'
    before_config, before_labels = config.read_text(), labels.read_text()
    for record in records:
        if record['status'] != 'built':
            continue
        source = Path(record['apk'])
        if not re.fullmatch(r'[A-Za-z0-9_]+\.apk', record['apk_name']):
            raise ValueError('Invalid overlay APK name')
        if hashlib.sha256(source.read_bytes()).hexdigest() != record['sha256']:
            raise ValueError('Overlay checksum mismatch: ' + record['package'])
        with zipfile.ZipFile(source) as apk:
            if any(name.endswith('.dex') or name.startswith('lib/') for name in apk.namelist()):
                raise ValueError('Executable content in resource overlay')
        relative = 'system_ext/overlay/' + record['apk_name']
        destination = args.tree / relative
        if destination.exists() or any(line.split()[0] == relative for line in before_config.splitlines()):
            raise ValueError('Overlay already staged: ' + relative)
        files.append((source, destination, record))
        owners.append(relative + ' 0 0 0644')
        contexts.append('/' + re.escape(relative).replace(r'\/', '/') + ' u:object_r:system_file:s0')
    (args.output / 'before-fs-config').write_text(before_config)
    (args.output / 'before-file-contexts').write_text(before_labels)
    for source, destination, _ in files:
        shutil.copyfile(source, destination)
    config.write_text(before_config.rstrip() + '\n' + '\n'.join(owners) + '\n')
    labels.write_text(before_labels.rstrip() + '\n' + '\n'.join(contexts) + '\n')
    report = {'resource_overlays': len(files), 'target_apks_modified': False,
              'runtime_translation_service': False, 'vendor_modified': False,
              'apks': [record for _, _, record in files],
              'blocked': [r for r in records if r['status'] == 'blocked']}
    (args.output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print('Staged', len(files), 'resource-only English overlays')


if __name__ == '__main__':
    main()
