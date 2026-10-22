#!/usr/bin/env python3
"""Inventory stock Pixel support APKs using SDK tools, without installing them."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET
import zipfile


PACKAGES = {
    'system_ext/priv-app/ShannonIms': 'com.shannon.imsservice',
    'system_ext/priv-app/Iwlan': 'com.google.android.iwlan',
    'system_ext/priv-app/ShannonRcs': 'com.shannon.rcsservice',
    'system_ext/priv-app/OemRilService': 'com.samsung.slsi.telephony.oemril',
    'system_ext/app/OemRilHookService': 'com.samsung.slsi.telephony.oem.oemrilhookservice',
    'system_ext/priv-app/grilservice': 'com.google.android.grilservice',
    'system_ext/priv-app/PixelQualifiedNetworksService': 'com.android.qns',
    'system_ext/priv-app/EuiccSupportPixel': 'com.google.euiccpixel',
    'system_ext/priv-app/EuiccSupportPixelPermissions': 'com.google.euiccpixel.permissions',
    'system_ext/app/PersistentBackgroundCameraServices': 'com.google.pixel.camera.services',
    'product/EuiccGoogle': 'com.google.android.euicc',
    'product/ImsServiceEntitlement': 'com.android.imsserviceentitlement',
}


def xmltree(text):
    """Read the SDK's indented element tree; preserve values relevant to linking."""
    roots, stack = [], []
    for line in text.splitlines():
        stripped = line.lstrip()
        indent = len(line) - len(stripped)
        if stripped.startswith('E: '):
            tag = stripped[3:].split()[0]
            node = {'tag': tag, 'attrs': {}, 'children': []}
            while stack and stack[-1][0] >= indent:
                stack.pop()
            (stack[-1][1]['children'] if stack else roots).append(node)
            stack.append((indent, node))
        elif stripped.startswith('A: ') and stack:
            key, value = stripped[3:].split('=', 1)
            key = key.split('(')[0].rsplit(':', 1)[-1]
            quoted = re.match(r'"(?:\\.|[^"\\])*"', value)
            if quoted:
                value = json.loads(quoted.group())
            else:
                value = value.split()[0]
                if value in ('true', 'false'):
                    value = value == 'true'
                else:
                    try:
                        value = int(value, 0)
                    except ValueError:
                        pass
            stack[-1][1]['attrs'][key] = value
    if len(roots) != 1 or roots[0]['tag'] != 'manifest':
        raise ValueError('Expected one Android manifest tree')
    return roots[0]


def audit(args):
    args.output.mkdir(parents=True, exist_ok=True)
    trees = {'system_ext': args.system_ext, 'product': args.product}
    stock_xml = []
    for tree in trees.values():
        for folder in ('etc/permissions', 'permissions'):
            for path in (tree / folder).glob('*.xml'):
                stock_xml.append((path, ET.parse(path).getroot()))
    libraries = {}
    for path, root in stock_xml:
        for node in root.findall('library'):
            libraries[node.attrib['name']] = {'file': node.get('file'), 'definition': str(path)}
    records = []
    for relative, expected_package in PACKAGES.items():
        partition, subpath = relative.split('/', 1)
        directory = trees[partition] / subpath
        apks = list(directory.glob('*.apk'))
        if len(apks) != 1:
            raise ValueError(f'Expected one base APK at {directory}, got {len(apks)}')
        apk = apks[0]
        text = subprocess.check_output([str(args.tools / 'aapt2'), 'dump', 'xmltree',
                                        '--file', 'AndroidManifest.xml', str(apk)], text=True)
        root = xmltree(text)
        package = root['attrs'].get('package')
        if package != expected_package:
            raise ValueError(f'Unexpected package at {relative}: {package}')
        (args.output / f'{package}-manifest.txt').write_text(text)
        cert = subprocess.run([str(args.tools / 'apksigner'), 'verify', '--print-certs', str(apk)],
                              text=True, capture_output=True, check=True).stdout
        certificate = re.search(r'^Signer #1 certificate SHA-256 digest: ([0-9a-f]{64})$', cert, re.M)
        if not certificate:
            raise ValueError(f'Missing verified certificate: {package}')
        application = next(n for n in root['children'] if n['tag'] == 'application')
        uses = [dict(n['attrs']) for n in application['children'] if n['tag'] == 'uses-library']
        grants = []
        for path, xml in stock_xml:
            for entry in xml.findall('privapp-permissions'):
                if entry.get('package') == package:
                    grants.append({'source': str(path), 'permissions': [n.get('name') for n in entry.findall('permission')]})
        with zipfile.ZipFile(apk) as archive:
            native = [n for n in archive.namelist() if n.startswith('lib/') and n.endswith('.so')]
        record = {'package': package, 'apk': str(apk), 'destination': relative if partition != 'product' else 'product/priv-app/' + subpath,
                  'sha256': hashlib.sha256(apk.read_bytes()).hexdigest(),
                  'certificate_sha256': certificate.group(1),
                  'shared_user_id': root['attrs'].get('sharedUserId'),
                  'uses_libraries': uses,
                  'stock_library_definitions': {n['name']: libraries.get(n['name']) for n in uses},
                  'requested_permissions': [n['attrs'].get('name') for n in root['children'] if n['tag'] == 'uses-permission'],
                  'stock_privileged_grants': grants, 'embedded_native_libraries': native}
        records.append(record)
        print(package, 'shared UID:', record['shared_user_id'], 'libraries:', [n['name'] for n in uses], flush=True)
    report = {'stock_apks_signature_verified': True, 'packages': records,
              'device_modified': False, 'permission_compatibility_verified': False,
              'runtime_hardware_verified': False, 'flashable_on_pixel': False}
    (args.output / 'packages.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--system-ext', type=Path, required=True)
    p.add_argument('--product', type=Path, required=True)
    p.add_argument('--tools', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    audit(p.parse_args())
