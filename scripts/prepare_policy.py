#!/usr/bin/env python3
"""Copy donor policy and retain Pixel vendor labels at conflicting genfs paths."""
import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path


def genfs(line):
    match = re.fullmatch(r'\(genfscon (\S+) ("[^"]*"|\S+) (.*)', line)
    return (match[1], match[2], match[3]) if match else None


def prepare(args):
    if args.output.exists():
        raise FileExistsError('Use a fresh policy output directory')
    vendor_labels = {}
    for line in (args.vendor / 'vendor_sepolicy.cil').read_text().splitlines():
        if entry := genfs(line):
            vendor_labels[entry[:2]] = entry[2]
    report = {'device_modified': False, 'vendor_modified': False,
              'neverallow_checks_disabled': False, 'compiler_check_required': True,
              'changes': [], 'inputs': []}
    for partition, relative in [('system', 'system/system/etc/selinux'),
                                ('system_ext', 'system_ext/etc/selinux'),
                                ('product', 'product/etc/selinux')]:
        source = args.donor / relative
        destination = args.output / partition
        shutil.copytree(source, destination)
        for path in sorted(destination.rglob('*.cil')):
            original = path.read_bytes()
            report['inputs'].append({'file': str(path.relative_to(args.output)),
                                     'sha256': hashlib.sha256(original).hexdigest()})
            lines = []
            for number, line in enumerate(original.decode().splitlines(), 1):
                entry = genfs(line)
                if entry and entry[:2] in vendor_labels and entry[2] != vendor_labels[entry[:2]]:
                    report['changes'].append({
                        'file': str(path.relative_to(args.output)), 'line': number,
                        'removed': line,
                        'retained_vendor_context': vendor_labels[entry[:2]],
                    })
                    continue
                lines.append(line)
            path.write_text('\n'.join(lines) + '\n')
    (args.output / 'policy-patch.json').write_text(json.dumps(report, indent=2) + '\n')
    print(f'Resolved {len(report["changes"])} genfs label conflicts; compiler check still required')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--donor', type=Path, required=True)
    parser.add_argument('--vendor', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    prepare(parser.parse_args())
