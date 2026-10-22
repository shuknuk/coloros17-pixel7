#!/usr/bin/env python3
"""Inventory port inputs and partition space without modifying the phone."""
import argparse
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path


def manifests(root):
    records = []
    for path in sorted(root.rglob('*.xml')):
        if 'vintf' not in path.parts:
            continue
        tree = ET.parse(path).getroot()
        for hal in tree.findall('hal'):
            records.append({
                'file': str(path.relative_to(root)),
                'kind': tree.tag,
                'name': hal.findtext('name'),
                'format': hal.get('format'),
                'optional': hal.get('optional'),
                'versions': [e.text for e in hal.findall('version')],
                'fqnames': [e.text for e in hal.findall('fqname')],
                'instances': [e.text for e in hal.findall('.//instance')],
            })
    return records


def audit(args):
    payload = json.loads(args.payload.read_text())['manifest']
    partitions = {
        p['partition_name']: int(p['new_partition_info']['size'])
        for p in payload['partitions']
    }
    retained_names = ['vendor_a', 'vendor_dlkm_a', 'system_dlkm_a']
    sizes = {}
    current = None
    for line in args.pixel_layout.read_text().splitlines():
        if match := re.fullmatch(r'  Name: (\S+)', line):
            current = match[1]
            sizes.setdefault(current, 0)
        elif match := re.match(r'    \d+ \.\. \d+ linear \S+ (\d+)', line):
            # Extents are printed as logical first/last sectors; the physical
            # sector at the end of the line is not a size.
            extent = re.match(r'    (\d+) \.\. (\d+) linear ', line)
            if current and extent:
                sizes[current] += (int(extent[2]) - int(extent[1]) + 1) * 512
    missing = [name for name in retained_names if sizes.get(name, 0) <= 0]
    if missing:
        raise ValueError(f'Could not read Pixel extent sizes: {missing}')
    group = re.search(
        r'Name: google_dynamic_partitions_a\s+Maximum size: (\d+) bytes',
        args.pixel_layout.read_text(),
    )
    if not group:
        raise ValueError('Pixel dynamic partition group is missing')
    limit = int(group[1])
    retained = {name: sizes[name] for name in retained_names}
    userspace = {name: size for name, size in partitions.items()
                 if name in {'system', 'system_ext', 'product'} or name.startswith('my_')}
    donor_hals = manifests(args.donor_metadata)
    pixel_hals = manifests(args.pixel_metadata)
    pixel_names = {p['name'] for p in pixel_hals if p['kind'] == 'manifest'}
    dependencies = []
    for path in sorted(args.donor_metadata.rglob('*.rc')):
        for number, line in enumerate(path.read_text(errors='replace').splitlines(), 1):
            if line.lstrip().startswith('#'):
                continue
            if re.search(r'/(?:my_[a-z_]+|vendor|odm)/|\b(?:qti|qcom|oplus)\b', line):
                dependencies.append({'file': str(path.relative_to(args.donor_metadata)),
                                     'line': number, 'text': line.strip()})
    return {
        'device_modified': False,
        'pixel_group_limit': limit,
        'pixel_retained_partitions': retained,
        'userspace_budget_before_avb_reserve': limit - sum(retained.values()),
        'donor_userspace_partition_bytes': userspace,
        'donor_userspace_total': sum(userspace.values()),
        'donor_framework_hal_declarations': donor_hals,
        'donor_matrix_names_absent_from_pixel_manifest': sorted({
            h['name'] for h in donor_hals
            if h['kind'] == 'compatibility-matrix' and h['name'] not in pixel_names
        }),
        'init_hardware_and_mount_references': dependencies,
        'limits': [
            'HAL names alone do not establish VINTF compatibility.',
            'Missing matrix names may be optional or served by framework processes.',
            'This inventory does not validate ELF, SELinux or Java runtime compatibility.',
        ],
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--payload', type=Path, required=True)
    parser.add_argument('--pixel-layout', type=Path, required=True)
    parser.add_argument('--donor-metadata', type=Path, required=True)
    parser.add_argument('--pixel-metadata', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = audit(args)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print(args.output)
