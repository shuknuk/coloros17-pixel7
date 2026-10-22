#!/usr/bin/env python3
"""Stage stock Pixel native services with their original ext4 inode metadata."""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path


PAYLOADS = [
    'bin/wificond', 'bin/gs_watchdogd', 'bin/bluetooth_gci',
    'bin/hw/vendor.google.edgetpu_app_service@1.0-service',
    'lib64/com.google.edgetpu_app_service-V3-ndk.so',
    'lib64/com.google.edgetpu_vendor_service-V2-ndk.so',
    'etc/init/wificond.rc', 'etc/init/init.gs_watchdogd.rc',
    'etc/init/bluetooth_gci.rc', 'etc/init/vendor.google.edgetpu_app_service@1.0-service.rc',
]


def stage(args):
    if args.output.exists():
        raise FileExistsError('Use a fresh output directory')
    if not json.loads(args.policy_report.read_text())['link_passed']:
        raise ValueError('Compiled Pixel service policy required')
    records = []
    selected = [(args.image, '/' + name, 'system_ext/' + name) for name in PAYLOADS]
    selected.extend((args.system_image, '/system/lib64/' + name, 'system/system/lib64/' + name)
                    for name in ['android.system.keystore2-V7-ndk.so',
                                 'android.hardware.security.keymint-V6-ndk.so'])
    for image, path, relative in selected:
        def read(command):
            result = subprocess.run(['debugfs', '-R', command, str(image)],
                                    capture_output=True, check=True)
            return result.stdout
        content = read('cat "' + path + '"')
        stat = read('stat "' + path + '"').decode()
        attrs = read('ea_list "' + path + '"').decode()
        mode = re.search(r'Mode:\s+(0[0-7]+)', stat)
        owner = re.search(r'User:\s+(\d+)\s+Group:\s+(\d+)', stat)
        label = re.search(r'security.selinux \(\d+\) = "(u:[^"\\]+)', attrs)
        if not content or not mode or not owner or not label or 'security.capability' in attrs:
            raise ValueError('Unrecognized native file metadata: ' + relative)
        records.append({'destination': relative,
                        'sha256': hashlib.sha256(content).hexdigest(),
                        'fs_config': f'{owner[1]} {owner[2]} {mode[1]}',
                        'selinux': label[1], '_content': content})
    shutil.copytree(args.inputs, args.output)
    for record in records:
        destination = args.output / record['destination']
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(record.pop('_content'))
    name = 'vendor.google.edgetpu_app_service@1.0-service.xml'
    source = args.stock / 'system_ext/etc/vintf/manifest' / name
    destination = args.output / 'system_ext/etc/vintf/manifest' / name
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    source = args.stock / 'system_ext/etc/selinux/system_ext_service_contexts'
    lines = [line for line in source.read_text().splitlines()
             if line.startswith('com.google.edgetpu.IEdgeTpuAppService/default ')]
    if len(lines) != 1:
        raise ValueError('Expected one TPU service context')
    destination = args.output / 'system_ext/etc/selinux/system_ext_service_contexts'
    text = destination.read_text()
    if lines[0] not in text.splitlines():
        destination.write_text(text.rstrip() + '\n' + lines[0] + '\n')
    report = {'payloads': records, 'stock_image': str(args.image),
              'device_modified': False, 'runtime_verified': False}
    (args.output / 'pixel-native-support.json').write_text(json.dumps(report, indent=2) + '\n')
    print(f'Staged {len(records)} native/init payloads')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ['inputs', 'output', 'image', 'system-image', 'stock', 'policy-report']:
        parser.add_argument('--' + option, type=Path, required=True)
    stage(parser.parse_args())
