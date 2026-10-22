#!/usr/bin/env python3
"""Select the retained Pixel camera profiles instead of a missing donor XML."""
import argparse
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

OLD = 'media.settings.xml=/vendor/etc/media_profiles_vendor.xml'
NEW = 'media.settings.xml=/vendor/etc/media_profiles_V1_0.xml'


def patch(tree, vendor, output):
    profile = vendor / 'etc/media_profiles_V1_0.xml'
    xml = ET.fromstring(profile.read_bytes())
    if xml.tag != 'MediaSettings' or not xml.findall('./CamcorderProfiles/EncoderProfile'):
        raise ValueError('Pixel media profiles contain no camera encoding profiles')
    properties = tree / 'system/system/build.prop'
    before = properties.read_text()
    if before.splitlines().count(OLD) != 1 or NEW in before.splitlines():
        raise ValueError('Expected exactly one unmodified donor media profile override')
    if output.exists():
        raise FileExistsError(output)
    output.mkdir(parents=True)
    after = ''.join(NEW + '\n' if line == OLD + '\n' else line
                    for line in before.splitlines(keepends=True))
    if after == before:
        raise ValueError('Expected newline-terminated property')
    (output / 'previous-build.prop').write_text(before)
    properties.write_text(after)
    report = {'property': 'media.settings.xml', 'old': OLD.split('=', 1)[1],
              'new': NEW.split('=', 1)[1],
              'pixel_profile_sha256': hashlib.sha256(profile.read_bytes()).hexdigest(),
              'encoder_profiles': len(xml.findall('./CamcorderProfiles/EncoderProfile')),
              'build_prop_sha256': hashlib.sha256(after.encode()).hexdigest(),
              'vendor_modified': False, 'runtime_verified': False}
    (output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print('Selected Pixel media profiles; vendor image unchanged.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['tree', 'vendor', 'output']:
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    patch(args.tree, args.vendor, args.output)
