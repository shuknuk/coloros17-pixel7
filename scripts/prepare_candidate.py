#!/usr/bin/env python3
"""Finalize a private first-boot package after offline checks. Never flashes."""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path


def digest(path, length=None):
    value = hashlib.sha256()
    with path.open('rb') as source:
        while length is None or length:
            chunk = source.read(8 * 1024**2 if length is None else min(length, 8 * 1024**2))
            if not chunk:
                if length:
                    raise ValueError('Truncated image')
                break
            value.update(chunk)
            if length is not None:
                length -= len(chunk)
    return value.hexdigest()


def prepare(args):
    if args.output.exists():
        raise FileExistsError('Use a fresh package directory')
    research = args.research
    native = json.loads((research / 'native-v2/report.json').read_text())
    if native['roots_without_coarse_errors'] != len(native['roots']):
        raise ValueError('Native dependency audit has failures')
    if not json.loads((research / 'policy-pixel-domains/report.json').read_text())['link_passed']:
        raise ValueError('Pixel policy failed to compile')
    vintf = json.loads((research / 'vintf-v1/report.json').read_text())
    if not vintf['core_bidirectional_compatibility_passed'] or not vintf['undeclared_vendor_hal_negative_control_passed']:
        raise ValueError('VINTF checks failed')
    sources = {'system': args.system, 'system_ext': args.system_ext, 'product': args.product}
    builds = {name: json.loads(path.with_suffix('.json').read_text()) for name, path in sources.items()}
    if any(not r['fsck_full_decode_passed'] for r in builds.values()):
        raise ValueError('Full image decoding checks required')
    debug = json.loads(args.debug_report.read_text())
    if not debug['private_development_image'] or not debug['adb_authentication_required']:
        raise ValueError('Expected private authenticated ADB configuration')
    layout = json.loads((research / 'layout-audit.json').read_text())
    budget = layout['userspace_budget_before_avb_reserve']
    if sum(r['bytes'] for r in builds.values()) + 128 * 1024**2 > budget:
        raise ValueError('Insufficient space for the image set and reserve')
    images = args.output / 'images'
    validation = args.output / 'validation'
    images.mkdir(parents=True)
    validation.mkdir()
    records = {}
    for name, source in sources.items():
        record = builds[name]
        if source.stat().st_size != record['bytes'] or digest(source) != record['sha256']:
            raise ValueError('Built image differs from its verification report: ' + name)
        destination = images / (name + '.img')
        source.rename(destination)
        records[name] = {'file': 'images/' + name + '.img',
                         'raw_bytes': record['bytes'], 'raw_sha256': record['sha256']}
        (validation / (name + '-build.json')).write_text(json.dumps(record, indent=2) + '\n')
        print('Adding AVB footer:', name, flush=True)
        subprocess.run([sys.executable, str(args.avbtool), 'add_hash_footer', '--image', str(destination),
                        '--dynamic_partition_size', '--partition_name', name,
                        '--salt', record['sha256'], '--algorithm', 'NONE'], check=True)
        if digest(destination, record['bytes']) != record['sha256']:
            raise ValueError('Filesystem content changed during AVB finalization')
    destination = images / 'vendor_boot.img'
    shutil.copyfile(args.vendor_boot, destination)
    subprocess.run([sys.executable, str(args.avbtool), 'add_hash_footer', '--image', str(destination),
                    '--partition_size', '67108864', '--partition_name', 'vendor_boot',
                    '--salt', digest(args.vendor_boot), '--algorithm', 'NONE'], check=True)
    records['vendor_boot'] = {'file': 'images/vendor_boot.img'}
    subprocess.run([sys.executable, str(args.avbtool), 'make_vbmeta_image',
                    '--output', str(images / 'vbmeta.img'), '--flags', '3', '--algorithm', 'NONE',
                    '--rollback_index', '1788566400', '--padding_size', '4096',
                    '--include_descriptors_from_image', str(args.stock_vbmeta)], check=True)
    records['vbmeta'] = {'file': 'images/vbmeta.img'}
    for name, record in records.items():
        path = args.output / record['file']
        if name != 'vbmeta':
            result = subprocess.run([sys.executable, str(args.avbtool), 'verify_image', '--image', str(path)],
                                    text=True, capture_output=True)
            (validation / (name + '-avb.log')).write_text(result.stdout + result.stderr)
            if result.returncode:
                raise ValueError('AVB image check failed: ' + name)
        else:
            # This development root retains stock chain descriptors and disables
            # verification. Those unchanged stock targets are not in the package.
            (validation / 'vbmeta-avb.log').write_text(
                'Root vbmeta structure checked with info_image. Stock chain verification '
                'is disabled for this unlocked development build.\n')
        info = subprocess.check_output([sys.executable, str(args.avbtool), 'info_image', '--image', str(path)], text=True)
        (validation / (name + '-avb-info.txt')).write_text(info)
        if name == 'vbmeta' and 'Flags:                    3' not in info:
            raise ValueError('Expected development vbmeta flags')
        record.update({'bytes': path.stat().st_size, 'sha256': digest(path)})
    total = sum(records[name]['bytes'] for name in sources)
    if total + 128 * 1024**2 > budget:
        raise ValueError('Final images exceed partition budget')
    manifest = {'version': 'coloros17-panther-dev1', 'device': 'panther',
                'pixel_base': 'DP11.260918.006', 'donor': 'PJZ110_17.0.0.103(CN01)',
                'images': records, 'userspace_bytes': total, 'userspace_budget': budget,
                'remaining_bytes': budget - total, 'first_boot_tested': False,
                'private_development_image': True, 'public_distribution_allowed': False,
                'authenticated_adb': debug, 'first_install_requires_data_wipe': True,
                'bootloader_must_remain_unlocked': True, 'device_modified': False}
    (args.output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    (args.output / 'SHA256SUMS').write_text(''.join(f'{r["sha256"]}  {r["file"]}\n' for r in records.values()))
    print(args.output / 'manifest.json')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ['system', 'system-ext', 'product', 'vendor-boot', 'stock-vbmeta',
                   'debug-report', 'avbtool', 'research', 'output']:
        parser.add_argument('--' + option, type=Path, required=True)
    prepare(parser.parse_args())
