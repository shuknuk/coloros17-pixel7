#!/usr/bin/env python3
"""Match Oplus status-bar camera coordinates to the Pixel framework cutout."""
import argparse
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET


def patch(args):
    values = ET.parse(args.pixel_overlay).getroot()
    cutout = values.find("string[@name='config_mainBuiltInDisplayCutout']")
    expected = 'M 506,68 a 34,34 0 1 0 68,0 34,34 0 1 0 -68,0 Z @left'
    if cutout is None or cutout.text != expected:
        raise ValueError('Unexpected Pixel camera geometry')
    path = args.tree / 'product/my_product/build.prop'
    before = path.read_text()
    old = 'ro.oplus.display.screenhole.positon=679,39:761,121'
    new = 'ro.oplus.display.screenhole.positon=506,34:574,102'
    if before.splitlines().count(old) != 2 or new in before.splitlines():
        raise ValueError('Expected both donor camera-position overrides')
    after = ''.join(new + '\n' if line == old + '\n' else line
                    for line in before.splitlines(keepends=True))
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / 'previous-build.prop').write_text(before)
    path.write_text(after)
    (args.output / 'report.json').write_text(json.dumps({
        'old': old, 'new': new, 'replacements': 2,
        'pixel_camera_center': [540, 68], 'pixel_camera_radius': 34,
        'pixel_cutout': expected,
        'before_sha256': hashlib.sha256(before.encode()).hexdigest(),
        'after_sha256': hashlib.sha256(after.encode()).hexdigest(),
        'runtime_verified': False,
    }, indent=2) + '\n')
    print('Matched Oplus camera bounds to the Pixel cutout; product rebuild required.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('tree', 'pixel-overlay', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    patch(parser.parse_args())
