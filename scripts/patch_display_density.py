#!/usr/bin/env python3
"""Replace donor panel density defaults with the retained Pixel vendor density."""
import argparse
import hashlib
import json
from pathlib import Path


def patch(tree: Path, vendor_properties: Path, output: Path):
    stock = [line.split('=', 1)[1] for line in vendor_properties.read_text().splitlines()
             if line.startswith('ro.sf.lcd_density=')]
    if stock != ['420']:
        raise ValueError('Expected the Pixel 7 stock density of 420')
    target = tree / 'product/my_product/build.prop'
    before = target.read_text()
    changes = {
        'ro.sf.lcd_density': ('640', '420'),
        'ro.oplus.density.fhd_default': ('480', '420'),
        'ro.oplus.density.qhd_default': ('640', '420'),
        'ro.density.screenzoom.qdh': ('500,560,640,680,720', '380,420,480,510,540'),
    }
    lines = before.splitlines(keepends=True)
    counts = {}
    for key, (old, new) in changes.items():
        matches = [line.rstrip('\n') for line in lines if line.startswith(key + '=')]
        if matches != [key + '=' + old] * 2:
            raise ValueError('Unexpected donor property: ' + key)
        counts[key] = len(matches)
        lines = [key + '=' + new + '\n' if line.rstrip('\n') == key + '=' + old
                 else line for line in lines]
    output.mkdir(parents=True, exist_ok=False)
    (output / 'previous-build.prop').write_text(before)
    after = ''.join(lines)
    target.write_text(after)
    report = {
        'source': str(vendor_properties), 'stock_density': 420,
        'replacements': {key: {'old': old, 'new': new, 'count': counts[key]}
                         for key, (old, new) in changes.items()},
        'before_sha256': hashlib.sha256(before.encode()).hexdigest(),
        'after_sha256': hashlib.sha256(after.encode()).hexdigest(),
        'runtime_verified': False,
    }
    (output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print('Patched product density defaults to 420; image rebuild required.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('tree', 'vendor-properties', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    patch(args.tree, args.vendor_properties, args.output)
