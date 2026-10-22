#!/usr/bin/env python3
"""Check or flash a private Pixel 7 candidate. Defaults to validation only."""
import argparse
import hashlib
import json
import os
import re
import subprocess
import time
from pathlib import Path


def main(args):
    root = args.package.resolve()
    manifest = json.loads((root / 'manifest.json').read_text())
    if manifest['device'] != 'panther' or manifest['pixel_base'] != 'DP11.260918.006':
        raise ValueError('Unsupported candidate target')
    for name, image in manifest['images'].items():
        relative = Path(image['file'])
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError('Invalid image path')
        path = root / relative
        with path.open('rb') as source:
            digest = hashlib.file_digest(source, 'sha256').hexdigest()
        if path.stat().st_size != image['bytes'] or digest != image['sha256']:
            raise ValueError('Image checksum mismatch: ' + name)
    if args.restore_recovery_first and manifest['images']['vendor_boot']['sha256'] != (
            'a06f232c70289a8c33597198197d99b23b2983097decec1ef7665fa1f13e8663'):
        raise ValueError('Recovery-first restore requires the intact Pixel vendor boot image')
    print('All candidate image checksums match.', flush=True)
    if not args.execute:
        print('Validation only. No device command was run.')
        return
    if not args.wipe_data:
        raise ValueError('Clean installation requires explicit --wipe-data')
    log = args.log
    log.parent.mkdir(parents=True, exist_ok=True)
    environment = os.environ.copy()
    environment['PATH'] = str(args.fastboot.resolve().parent) + os.pathsep + environment.get('PATH', '')

    def run(tool, *command, timeout=120):
        invocation = [str(tool), '-s', args.serial, *command]
        with log.open('a+') as stream:
            stream.write(time.strftime('%Y-%m-%dT%H:%M:%S%z') + ' ' + ' '.join(invocation) + '\n')
            stream.flush()
            output_start = stream.tell()
            result = subprocess.run(invocation, stdout=stream, stderr=subprocess.STDOUT,
                                    timeout=timeout, env=environment)
            stream.seek(output_start)
            output = stream.read()
        if result.returncode:
            raise RuntimeError('Device command failed; see ' + str(log))
        return output

    def getvar(name):
        text = run(args.fastboot, 'getvar', name)
        match = re.search(r'(?m)^(?:\(bootloader\) )?' + re.escape(name) + r':\s*(\S+)', text)
        if not match:
            raise ValueError('Missing fastboot variable: ' + name)
        return match[1]

    def expect(name, value):
        if getvar(name) != value:
            raise ValueError('Unexpected fastboot ' + name)

    if args.start_mode == 'adb':
        device = run(args.adb, 'shell', 'getprop', 'ro.product.vendor.device').strip()
        if device != 'panther':
            raise ValueError('ADB device is not Pixel 7')
        run(args.adb, 'reboot', 'bootloader')
    expect('product', 'panther')
    expect('unlocked', 'yes')
    expect('current-slot', 'a')
    expect('version-bootloader', 'cloudripper-17.0-16334835')
    if args.restore_recovery_first:
        run(args.fastboot, 'flash', 'vendor_boot_a',
            str(root / manifest['images']['vendor_boot']['file']))
    run(args.fastboot, 'reboot', 'fastboot')
    expect('is-userspace', 'yes')
    expect('product', 'panther')
    shrink, grow = [], []
    for name in ['system', 'system_ext', 'product']:
        current = int(getvar('partition-size:' + name + '_a'), 16)
        desired = manifest['images'][name]['bytes']
        if current > desired:
            shrink.append((name, desired))
        elif current < desired:
            grow.append((name, desired))
    for name, size in shrink + grow:
        run(args.fastboot, 'resize-logical-partition', name + '_a', str(size))
    for name in ['system', 'system_ext', 'product']:
        print('Flashing ' + name, flush=True)
        run(args.fastboot, '-S', '16M', 'flash', name + '_a',
            str(root / manifest['images'][name]['file']), timeout=900)
    run(args.fastboot, 'reboot', 'bootloader')
    expect('product', 'panther')
    expect('unlocked', 'yes')
    run(args.fastboot, 'flash', 'vendor_boot_a', str(root / manifest['images']['vendor_boot']['file']))
    run(args.fastboot, '--disable-verity', '--disable-verification', 'flash', 'vbmeta_a',
        str(root / manifest['images']['vbmeta']['file']))
    print('Factory-resetting userdata for ' + manifest['version'] + '.', flush=True)
    run(args.fastboot, '-w', timeout=300)
    run(args.fastboot, 'set_active', 'a')
    run(args.fastboot, 'reboot')
    print('Flash finished. First boot still needs testing; keep the bootloader unlocked.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--package', type=Path, required=True)
    parser.add_argument('--serial', required=True)
    parser.add_argument('--adb', type=Path, required=True)
    parser.add_argument('--fastboot', type=Path, required=True)
    parser.add_argument('--log', type=Path, required=True)
    parser.add_argument('--start-mode', choices=['adb', 'bootloader'], default='adb',
                        help='Use bootloader to recover a phone without working Android ADB')
    parser.add_argument('--restore-recovery-first', action='store_true',
                        help='Restore intact Pixel recovery before fastbootd when rolling back')
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--wipe-data', action='store_true')
    main(parser.parse_args())
