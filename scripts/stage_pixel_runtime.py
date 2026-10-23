#!/usr/bin/env python3
"""Stage Pixel Bluetooth and display compatibility initialization."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil


def stage(args):
    names = {'bluetooth': 'pixel-bluetooth-audio.rc', 'display': 'pixel-display.rc'}
    selected = names if args.component == 'all' else {args.component: names[args.component]}
    files = [(Path(__file__).resolve().parents[1] / 'rom/init' / name,
              'system/system/etc/init/' + name) for name in selected.values()]
    init = args.tree / 'system/system/etc/init/hw/init.rc'
    if '    trigger load_persist_props_action\n' not in init.read_text():
        raise ValueError('Expected post-persistent-property init event')
    for source, relative in files:
        if not source.is_file():
            raise FileNotFoundError(source)
        if (args.tree / relative).exists():
            raise FileExistsError(relative)
    args.output.mkdir(parents=True, exist_ok=False)
    for kind in ('fs_config', 'file_contexts'):
        path = args.tree / ('config/system_' + kind)
        before = path.read_text()
        (args.output / path.name).write_text(before)
        lines = [relative + ' 0 0 0644' if kind == 'fs_config'
                 else '/' + relative.replace('.', r'\.') + ' u:object_r:system_file:s0'
                 for _, relative in files]
        path.write_text(before.rstrip() + '\n' + '\n'.join(lines) + '\n')
    records = []
    for source, relative in files:
        shutil.copyfile(source, args.tree / relative)
        records.append({'destination': relative,
                        'sha256': hashlib.sha256(source.read_bytes()).hexdigest()})
    (args.output / 'report.json').write_text(json.dumps({
        'files': records, 'components': list(selected),
        'trigger': 'load_persist_props_action on panther',
        'native_hal_or_firmware_modified': False,
        'bluetooth_firmware_modified': False, 'pairing_database_modified': False,
        'runtime_verified': False,
    }, indent=2) + '\n')
    print('Staged Pixel init components: ' + ', '.join(selected))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('tree', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--component', choices=('all', 'bluetooth', 'display'), default='all')
    stage(parser.parse_args())
