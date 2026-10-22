#!/usr/bin/env python3
"""Use standard authenticated ADB installation with the replacement installer."""
import argparse
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

FEATURE = 'oplus.software.pms_adb_session_installer_intercept'


def patch(args):
    path = args.tree / 'product/my_region/etc/extension/com.oplus.oplus-feature.xml'
    before = path.read_bytes()
    needle = ('<oplus-feature name="' + FEATURE + '"/>').encode()
    if before.count(needle) != 1:
        raise ValueError('Expected exactly one OEM ADB-interception declaration')
    after = before.replace(needle, b'')
    ET.fromstring(after)
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / 'original.xml').write_bytes(before)
    path.write_bytes(after)
    (args.output / 'report.json').write_text(json.dumps({
        'feature_removed': FEATURE,
        'before_sha256': hashlib.sha256(before).hexdigest(),
        'after_sha256': hashlib.sha256(after).hexdigest(),
        'android_signature_checks_modified': False,
        'android_package_verification_modified': False,
        'adb_authentication_modified': False,
        'runtime_equivalent': 'cmd package set-oplusfeature ' + FEATURE + ' 0',
        'runtime_verified': False,
    }, indent=2) + '\n')
    print('Removed optional OEM ADB approval; standard Android install checks retained.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('tree', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    patch(parser.parse_args())
