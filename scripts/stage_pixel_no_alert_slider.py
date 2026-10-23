#!/usr/bin/env python3
"""Remove donor alert-slider declarations from the Pixel product image."""
import argparse
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tree', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    replacements = {
        'product/my_product/etc/permissions/com.oplus.android-features.xml':
            ('<feature name="oplus.software.vibration_threestage_key"/>', '', 1),
        'product/my_product/etc/permissions/oplus.product.feature_multimedia_unique.xml':
            ('<oplus-feature name="oplus.software.audio.alert_slider" />', '', 1),
        'product/my_product/build.prop':
            ('persist.oplus.software.alertslider.location=1\n', '', 2),
    }
    changes = []
    for name, (old, new, count) in replacements.items():
        path = args.tree / name
        before = path.read_bytes()
        if before.decode().count(old) != count:
            raise ValueError('Unexpected slider declaration count in ' + name)
        after = before.decode().replace(old, new).encode()
        if name.endswith('.xml'):
            ET.fromstring(after)
        changes.append((name, path, before, after))
    args.output.mkdir(parents=True, exist_ok=False)
    report = []
    for name, path, before, after in changes:
        backup = args.output / name
        backup.parent.mkdir(parents=True, exist_ok=True)
        backup.write_bytes(before)
        path.write_bytes(after)
        report.append({'file': name, 'before_sha256': hashlib.sha256(before).hexdigest(),
                       'after_sha256': hashlib.sha256(after).hexdigest()})
    (args.output / 'report.json').write_text(json.dumps({'files': report,
        'normal_sound_controls_modified': False, 'runtime_verified': False}, indent=2) + '\n')
    print('Removed alert-slider presence and location declarations')


if __name__ == '__main__':
    main()
