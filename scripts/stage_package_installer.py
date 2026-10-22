#!/usr/bin/env python3
"""Replace the donor installer frontend with the verified working Android 17 APK."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import xml.etree.ElementTree as ET

APK_SHA = 'db89e2565bf278c594be161e73fd4b9dd98bae4402b24a1c4b39cc991c0642a6'
DONOR_SHA = 'aeb253b93289bc3d10c46747b31358e58ea2325feb8a2e6143545f5e3b62b068'


def stage(args):
    old = args.tree / 'system_ext/priv-app/OppoPackageInstaller'
    if hashlib.sha256(args.apk.read_bytes()).hexdigest() != APK_SHA:
        raise ValueError('Unexpected replacement installer')
    if hashlib.sha256((old / 'OppoPackageInstaller.apk').read_bytes()).hexdigest() != DONOR_SHA:
        raise ValueError('Unexpected donor installer')
    subprocess.run([str(args.tools / 'apksigner'), 'verify', str(args.apk)], check=True)
    manifest = subprocess.check_output([str(args.tools / 'aapt2'), 'dump', 'xmltree',
                                       str(args.apk), '--file', 'AndroidManifest.xml'], text=True)
    if ('package="com.google.android.packageinstaller"' not in manifest
            or 'sharedUserId' in manifest or 'E: uses-library' in manifest):
        raise ValueError('Unexpected installer identity or dependencies')
    permissions = ET.parse(args.permissions).getroot()
    matches = permissions.findall("privapp-permissions[@package='com.google.android.packageinstaller']")
    if len(matches) != 1:
        raise ValueError('Expected the working installer permission allowlist')
    args.output.mkdir(parents=True, exist_ok=False)
    shutil.copytree(old, args.output / 'donor-installer')
    dest = args.tree / 'system/system/priv-app/GooglePackageInstaller'
    dest.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(args.apk, dest / 'GooglePackageInstaller.apk')
    root = ET.Element('permissions')
    root.append(matches[0])
    xml = args.tree / 'system/system/etc/permissions/privapp-permissions-pixel-installer.xml'
    ET.indent(root)
    ET.ElementTree(root).write(xml, encoding='utf-8', xml_declaration=True)
    for partition in ('system', 'system_ext'):
        for kind in ('fs_config', 'file_contexts'):
            config = args.tree / ('config/' + partition + '_' + kind)
            text = config.read_text()
            (args.output / config.name).write_text(text)
            lines = [line for line in text.splitlines() if 'OppoPackageInstaller' not in line]
            if partition == 'system':
                entries = [('system/system/priv-app/GooglePackageInstaller', '0755'),
                           ('system/system/priv-app/GooglePackageInstaller/GooglePackageInstaller.apk', '0644'),
                           ('system/system/etc/permissions/privapp-permissions-pixel-installer.xml', '0644')]
                for path, mode in entries:
                    if kind == 'fs_config':
                        lines.append(path + ' 0 0 ' + mode)
                    else:
                        lines.append('/' + path.replace('.', r'\.') + ' u:object_r:system_file:s0')
            config.write_text('\n'.join(lines) + '\n')
    shutil.rmtree(old)
    (args.output / 'report.json').write_text(json.dumps({
        'replacement_sha256': APK_SHA, 'donor_sha256': DONOR_SHA,
        'replacement_package': 'com.google.android.packageinstaller',
        'permissions': [p.attrib['name'] for p in matches[0]],
        'apk_signature_verified': True, 'apk_resigned': False,
        'android_signature_checks_modified': False, 'runtime_verified': False,
    }, indent=2) + '\n')
    print('Staged standard installer and its working privilege allowlist; removed OEM frontend.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('tree', 'apk', 'permissions', 'tools', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    stage(parser.parse_args())
