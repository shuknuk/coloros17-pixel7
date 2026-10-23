#!/usr/bin/env python3
"""Derive a private candidate with verified rebuilt userspace images; never flashes.

Unchanged images are hard-linked and must remain immutable. Requires the same
filesystem for base and output packages.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


def digest(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def prepare(args):
    if args.output.exists():
        raise FileExistsError(args.output)
    if not re.fullmatch(r'[a-zA-Z0-9._-]+', args.version):
        raise ValueError('Invalid candidate version')
    manifest = json.loads((args.base / 'manifest.json').read_text())
    if (manifest['device'] != 'panther' or manifest['pixel_base'] != 'DP11.260918.006'
            or not manifest['private_development_image'] or manifest['public_distribution_allowed']):
        raise ValueError('Expected private Pixel 7 development package')
    replacements = {name: getattr(args, name) for name in ('system', 'system_ext', 'product')
                    if getattr(args, name) is not None}
    if not replacements:
        raise ValueError('At least one replacement filesystem is required')
    for name, record in manifest['images'].items():
        if name in replacements:
            continue
        relative = Path(record['file'])
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError('Invalid base image path')
        path = args.base / relative
        if path.stat().st_size != record['bytes'] or digest(path) != record['sha256']:
            raise ValueError('Base checksum mismatch: ' + name)
    builds = {}
    for name, path in replacements.items():
        build = json.loads(path.with_suffix('.json').read_text())
        if (not build['fsck_full_decode_passed'] or path.stat().st_size != build['bytes']
                or digest(path) != build['sha256']):
            raise ValueError(name + ' differs from full-decode verification report')
        builds[name] = build
    report = json.loads(args.diagnostics.read_text())
    if report['recovery_adbd_used']:
        if not args.allow_recovery_adb:
            raise ValueError('Recovery ADB requires explicit --allow-recovery-adb for a private test')
    elif not report['adb_authentication_required']:
        raise ValueError('Normal ADB must retain authentication')
    if (not report['elf_changes'].get('embedded_runpaths')
            or report['elf_changes'].get('environment_library_path_required', True)):
        raise ValueError('Embedded library paths required')
    info = subprocess.check_output([sys.executable, str(args.avbtool), 'info_image', '--image',
                                    str(args.base / manifest['images']['vbmeta']['file'])], text=True)
    if not re.search(r'(?m)^Flags:\s+3\s*$', info):
        raise ValueError('Expected unlocked development vbmeta flags 3')
    args.output.mkdir(parents=True)
    images, validation = args.output / 'images', args.output / 'validation'
    images.mkdir()
    shutil.copytree(args.base / 'validation', validation)
    for name, record in manifest['images'].items():
        if name not in replacements:
            os.link(args.base / record['file'], args.output / record['file'])
    for name, path in replacements.items():
        build = builds[name]
        destination = images / (name + '.img')
        path.rename(destination)
        subprocess.run([sys.executable, str(args.avbtool), 'add_hash_footer', '--image', str(destination),
                        '--dynamic_partition_size', '--partition_name', name,
                        '--salt', build['sha256'], '--algorithm', 'NONE'], check=True)
        with (validation / (name + '-avb.log')).open('w') as log:
            subprocess.run([sys.executable, str(args.avbtool), 'verify_image', '--image', str(destination)],
                           stdout=log, stderr=subprocess.STDOUT, check=True)
        with destination.open('rb') as source:
            remaining, raw_hash = build['bytes'], hashlib.sha256()
            while remaining:
                block = source.read(min(remaining, 8 * 1024**2))
                if not block:
                    raise ValueError('Truncated filesystem prefix')
                raw_hash.update(block)
                remaining -= len(block)
        if raw_hash.hexdigest() != build['sha256']:
            raise ValueError('AVB finalization modified filesystem content')
        manifest['images'][name] = {'file': 'images/' + name + '.img', 'raw_bytes': build['bytes'],
            'raw_sha256': build['sha256'], 'bytes': destination.stat().st_size, 'sha256': digest(destination)}
        (validation / (name + '-build.json')).write_text(json.dumps(build, indent=2) + '\n')
    manifest['derived_from'] = manifest['version']
    manifest['version'] = args.version
    manifest['userspace_bytes'] = sum(manifest['images'][n]['bytes'] for n in ['system', 'system_ext', 'product'])
    manifest['remaining_bytes'] = manifest['userspace_budget'] - manifest['userspace_bytes']
    if manifest['remaining_bytes'] < args.minimum_free_mib * 1024**2:
        raise ValueError('Insufficient logical partition headroom')
    manifest['minimum_free_mib'] = args.minimum_free_mib
    manifest['early_adb'] = report
    manifest['authenticated_adb']['adb_authentication_required'] = report['adb_authentication_required']
    manifest['authenticated_adb']['normal_adb_authentication_after_boot'] = True
    manifest['first_boot_tested'] = False
    manifest['device_modified'] = False
    shutil.copyfile(args.diagnostics, validation / 'early-adb.json')
    (args.output / 'SHA256SUMS').write_text(''.join(
        r['sha256'] + '  ' + r['file'] + '\n' for r in manifest['images'].values()))
    (args.output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print('Prepared', args.version, '; remaining bytes:', manifest['remaining_bytes'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['base', 'diagnostics', 'avbtool', 'output']:
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--version', required=True)
    parser.add_argument('--system', type=Path, help='Replace a verified system filesystem')
    parser.add_argument('--system-ext', type=Path, help='Also replace a verified system_ext filesystem')
    parser.add_argument('--product', type=Path, help='Replace a verified product filesystem')
    parser.add_argument('--minimum-free-mib', type=int, choices=(64, 128), default=128,
                        help='Private-test partition reserve; normally 128 MiB')
    parser.add_argument('--allow-recovery-adb', action='store_true',
                        help='Explicitly allow unauthenticated recovery ADB in a private test image')
    prepare(parser.parse_args())
