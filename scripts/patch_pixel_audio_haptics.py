#!/usr/bin/env python3
"""Drop donor audio routing and vibrator capabilities absent from Pixel hardware."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

FEATURES = {
    'oplus.software.vibrator_qcom_lmvibrator': 2,
    'oplus.software.vibrator_lmvibrator': 1,
    'oplus.software.vibrator_richctap': 1,
    'oplus.hardware.vibrator_oplus_v1': 1,
    'oplus.hardware.vibrator_xlinear_type': 1,
    'oplus.hardware.vibrator_style_switch': 1,
    'oplus.software.vibrator_luxunvibrator': 1,
}


def patch(args):
    policy = args.tree / 'product/my_product/etc/audio_policy_configuration.xml'
    if ET.parse(policy).find("./modules/module[@name='primary']") is not None:
        raise ValueError('Donor audio policy unexpectedly contains a primary module')
    stock = ET.parse(args.pixel_policy)
    primary = stock.find("./modules/module[@name='primary']")
    if primary is None or primary.findtext('defaultOutputDevice') != 'Speaker':
        raise ValueError('Expected retained Pixel speaker module')
    changes, counts = {}, dict.fromkeys(FEATURES, 0)
    for path in (args.tree / 'product/my_product/etc/permissions').glob('*.xml'):
        before = path.read_bytes()
        text = before.decode()
        for name in FEATURES:
            text, count = re.subn(r'<oplus-feature\s+name="' + re.escape(name) + r'"\s*/>', '', text)
            counts[name] += count
        if text.encode() != before:
            ET.fromstring(text)
            changes[path] = (before, text.encode())
    if counts != FEATURES:
        raise ValueError('Unexpected donor vibrator feature counts: ' + str(counts))
    args.output.mkdir(parents=True, exist_ok=False)
    records = []
    for path, (before, after) in changes.items():
        backup = args.output / path.relative_to(args.tree)
        backup.parent.mkdir(parents=True, exist_ok=True)
        backup.write_bytes(before)
        path.write_bytes(after)
        records.append({'path': str(path.relative_to(args.tree)),
                        'before_sha256': hashlib.sha256(before).hexdigest(),
                        'after_sha256': hashlib.sha256(after).hexdigest()})
    (args.output / 'donor-audio-policy.xml').write_bytes(policy.read_bytes())
    policy.unlink()
    sidecar = policy.with_name(policy.name + '.fsv_meta')
    if sidecar.exists():
        (args.output / sidecar.name).write_bytes(sidecar.read_bytes())
        sidecar.unlink()
    for kind in ('fs_config', 'file_contexts'):
        config = args.tree / ('config/product_' + kind)
        before = config.read_text()
        (args.output / config.name).write_text(before)
        removed = {'product/my_product/etc/audio_policy_configuration.xml',
                   'product/my_product/etc/audio_policy_configuration.xml.fsv_meta'}
        config.write_text(''.join(line for line in before.splitlines(keepends=True)
                                 if line.split()[0].lstrip('/').replace(r'\.', '.') not in removed))
    (args.output / 'report.json').write_text(json.dumps({
        'files': records, 'removed_features': counts,
        'removed_donor_policy': 'product/my_product/etc/audio_policy_configuration.xml',
        'pixel_policy_sha256': hashlib.sha256(args.pixel_policy.read_bytes()).hexdigest(),
        'vendor_modified': False, 'native_libraries_modified': False,
        'runtime_verified': False,
    }, indent=2) + '\n')
    print('Removed incompatible donor audio policy and OEM vibrator capability declarations.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('tree', 'pixel-policy', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    patch(parser.parse_args())
