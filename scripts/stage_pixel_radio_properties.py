#!/usr/bin/env python3
"""Restore stock Pixel radio property labels using already imported types."""
import argparse
import hashlib
import json
from pathlib import Path
import re

SOURCE_SHA = '20e0a942bd39613a51635fd7ca8edda3fd7747f103a202002a1858fc77e17d9c'
TARGET_SHA = '72a4d3ed8b7f6a2d6fb9d6b941ff32640c841400910aa2fff0723a69f8ddb868'
LABELS = {
    'telephony.ril.silent_reset': ('telephony_ril_prop', 'bool'),
    'telephony.TnNtn.image_switch': ('telephony_modem_prop', 'enum ntn tn'),
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('tree', 'stock', 'vendor', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    relative = Path('system_ext/etc/selinux/system_ext_property_contexts')
    source, target = args.stock / relative, args.tree / relative
    before = target.read_bytes()
    if digest(source.read_bytes()) != SOURCE_SHA or digest(before) != TARGET_SHA:
        raise ValueError('Unexpected stock or port property contexts')
    vendor_policy = (args.vendor / 'plat_pub_versioned.cil').read_text()
    rules = []
    existing = {line.split()[0] for line in before.decode().splitlines()
                if line.strip() and not line.lstrip().startswith('#')}
    for key, (kind, value_type) in LABELS.items():
        expected = f'{key} u:object_r:{kind}:s0 exact {value_type}'.split()
        matches = [line for line in source.read_text().splitlines()
                   if line.split()[:1] == [key]]
        if len(matches) != 1 or matches[0].split() != expected or key in existing:
            raise ValueError('Unexpected property mapping: ' + key)
        if not re.search(r'^\(type ' + re.escape(kind) + r'\)$', vendor_policy, re.M):
            raise ValueError('Stock vendor interface does not supply type: ' + kind)
        rules.append(matches[0])
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / 'before-property-contexts').write_bytes(before)
    after = before.decode().rstrip() + '\n\n# Retained Pixel radio service properties.\n' + '\n'.join(rules) + '\n'
    target.write_text(after)
    report = {'before_sha256': TARGET_SHA, 'after_sha256': digest(after.encode()),
              'stock_sha256': SOURCE_SHA, 'restored_exact_labels': rules,
              'policy_rules_modified': False, 'vendor_modified': False,
              'runtime_verified': False}
    (args.output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print('Restored two exact Pixel radio property labels; access rules unchanged.')


if __name__ == '__main__':
    main()
