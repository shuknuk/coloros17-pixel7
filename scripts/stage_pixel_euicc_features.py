#!/usr/bin/env python3
"""Import the retained Pixel's eUICC hardware declarations alongside its LPA apps."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import xml.etree.ElementTree as ET


def stage(args):
    records = []
    for feature in ('android.hardware.telephony.euicc', 'android.hardware.telephony.euicc.mep'):
        relative = 'product/etc/permissions/' + feature + '.xml'
        source, target = args.stock / relative, args.tree / relative
        nodes = list(ET.parse(source).getroot())
        expected = (['android.hardware.telephony.euicc', feature] if feature.endswith('.mep')
                    else [feature])
        if ([node.get('name') for node in nodes] != expected
                or any(node.tag != 'feature' for node in nodes)):
            raise ValueError('Unexpected stock hardware declaration: ' + feature)
        if target.exists():
            raise FileExistsError(target)
        records.append({'feature': feature, 'source': str(source), 'destination': relative,
                        'sha256': hashlib.sha256(source.read_bytes()).hexdigest()})
    args.output.mkdir(parents=True, exist_ok=False)
    for kind in ('fs_config', 'file_contexts'):
        path = args.tree / ('config/product_' + kind)
        before = path.read_text()
        (args.output / path.name).write_text(before)
        extra = []
        for record in records:
            name = record['destination']
            extra.append(name + ' 0 0 0644' if kind == 'fs_config'
                         else '/' + name.replace('.', r'\.') + ' u:object_r:system_file:s0')
        path.write_text(before.rstrip() + '\n' + '\n'.join(extra) + '\n')
    for record in records:
        shutil.copyfile(record['source'], args.tree / record['destination'])
    (args.output / 'report.json').write_text(json.dumps({
        'declarations': records, 'stock_files_copied_exactly': True,
        'profiles_or_carrier_settings_modified': False, 'runtime_verified': False,
    }, indent=2) + '\n')
    print('Staged the two stock Pixel eUICC feature declarations.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('tree', 'stock', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    stage(parser.parse_args())
