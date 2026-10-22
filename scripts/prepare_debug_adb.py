#!/usr/bin/env python3
"""Enable authenticated ADB in a private development tree using one public key.

Never reads a private key. The resulting image is device-specific and must not
be distributed as a public release.
"""
import argparse
import base64
import hashlib
import json
from pathlib import Path


def prepare(args):
    data = args.public_key.read_text().strip()
    if '\n' in data or len(base64.b64decode(data.split()[0], validate=True)) != 524:
        raise ValueError('Expected one Android RSA ADB public key')
    properties = args.tree / 'system/system/build.prop'
    original = properties.read_text()
    if ((original.count('ro.debuggable=0\n') + original.count('ro.debuggable=1\n')) != 1
            or 'ro.adb.secure=1\n' not in original):
        raise ValueError('Expected unmodified user-build ADB defaults')
    properties.write_text(original.replace('ro.debuggable=0\n', 'ro.debuggable=1\n'))
    keys = args.tree / 'system/adb_keys'
    if keys.is_symlink():
        keys.unlink()
    keys.write_text(data + '\n')
    relative = 'system/system/etc/init/pixel-debug-usb.rc'
    rc = args.tree / relative
    if rc.exists():
        raise FileExistsError(rc)
    rc.write_text('on post-fs-data\n'
                  '    setprop persist.sys.usb.config adb\n'
                  '    setprop sys.usb.config adb\n'
                  '    start adbd\n')
    with (args.tree / 'config/system_fs_config').open('a') as out:
        out.write('system/adb_keys 0 0 0644\n')
        out.write(relative + ' 0 0 0644\n')
    with (args.tree / 'config/system_file_contexts').open('a') as out:
        out.write('/' + relative.replace('.', '\\.') + ' u:object_r:system_file:s0\n')
    report = {'private_development_image': True, 'public_distribution_allowed': False,
              'adb_authentication_required': True, 'private_key_read': False,
              'adb_public_key_sha256': hashlib.sha256(data.split()[0].encode()).hexdigest(),
              'device_modified': False}
    (args.tree / 'debug-adb.json').write_text(json.dumps(report, indent=2) + '\n')
    print('Prepared private development ADB configuration; authentication retained')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tree', type=Path, required=True)
    parser.add_argument('--public-key', type=Path, required=True)
    prepare(parser.parse_args())
