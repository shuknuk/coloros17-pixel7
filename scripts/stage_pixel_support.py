#!/usr/bin/env python3
"""Stage audited Pixel radio packages, libraries and scoped policy mappings."""
import argparse
import copy
import hashlib
import json
import re
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stage(args):
    if args.output.exists():
        raise FileExistsError('Use a fresh staging directory')
    audit = json.loads(args.audit.read_text())
    if not audit['stock_apks_signature_verified']:
        raise ValueError('Verified stock package audit required')
    # Camera Services is not part of this initial radio support stage.
    packages = {p['package']: p for p in audit['packages']
                if p['package'] != 'com.google.pixel.camera.services'}
    if len(packages) != 11:
        raise ValueError('Expected eleven radio/eSIM support packages')
    for package in packages.values():
        if sha(Path(package['apk'])) != package['sha256']:
            raise ValueError('Audited APK changed: ' + package['package'])
    shutil.copytree(args.policy, args.output)
    payloads = []

    def put(source, relative):
        relative = Path(relative)
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError('Invalid destination')
        destination = args.output / relative
        if destination.exists():
            raise ValueError('Staging collision: ' + str(relative))
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
        payloads.append({'source': str(source), 'destination': str(relative),
                         'sha256': sha(destination)})

    for package in packages.values():
        put(Path(package['apk']), Path(package['destination']) / Path(package['apk']).name)
    for feature in ('android.hardware.telephony.euicc', 'android.hardware.telephony.euicc.mep'):
        relative = Path('product/etc/permissions') / (feature + '.xml')
        source = args.stock / relative
        nodes = list(ET.parse(source).getroot())
        expected = (['android.hardware.telephony.euicc', feature] if feature.endswith('.mep')
                    else [feature])
        if ([node.get('name') for node in nodes] != expected
                or any(node.tag != 'feature' for node in nodes)):
            raise ValueError('Unexpected stock hardware declaration: ' + feature)
        put(source, relative)
    system_ext = args.stock / 'system_ext'
    for name in ['google-ril', 'oemrilhook']:
        definition = system_ext / 'etc/permissions' / (name + '.xml')
        library = ET.parse(definition).getroot().find('library')
        absolute = Path(library.attrib['file'])
        if absolute.parts[:3] != ('/', 'system_ext', 'framework') or '..' in absolute.parts:
            raise ValueError('Unexpected radio framework library path')
        put(system_ext / absolute.relative_to('/system_ext'), absolute.relative_to('/'))
        put(definition, Path('system_ext/etc/permissions') / definition.name)
    for name in ['vendor.samsung_slsi.telephony.hardware.radioExternal@1.0.so',
                 'vendor.samsung_slsi.telephony.hardware.oemservice@1.0.so']:
        put(system_ext / 'lib64' / name, Path('system_ext/lib64') / name)
    for partition in ['system_ext', 'product']:
        for folder in ['permissions', 'sysconfig', 'default-permissions']:
            root = ET.Element({'permissions': 'permissions', 'sysconfig': 'config',
                               'default-permissions': 'exceptions'}[folder])
            for source in sorted((args.stock / partition / 'etc' / folder).glob('*.xml')):
                for node in ET.parse(source).getroot():
                    if node.get('package') in packages or (node.tag == 'permission' and
                            node.get('name') == 'com.google.euiccpixel.permission.SECURE_ELEMENT'):
                        root.append(copy.deepcopy(node))
            if len(root):
                destination = args.output / partition / 'etc' / folder / 'pixel-radio-support.xml'
                destination.parent.mkdir(parents=True, exist_ok=True)
                ET.indent(root)
                ET.ElementTree(root).write(destination, encoding='utf-8', xml_declaration=True)
    imported = json.loads((args.policy / 'radio-policy-import.json').read_text())
    domains = set(imported['subjects'])
    types = set(imported['new_types']) | domains
    contexts = []
    for partition in ['system_ext', 'product']:
        for suffix in ['seapp_contexts', 'service_contexts', 'file_contexts']:
            name = f'{partition}_{suffix}'
            source = args.stock / partition / 'etc/selinux' / name
            selected = []
            for line in source.read_text().splitlines():
                match = re.search(r'(?:^|\s)domain=(\S+)', line) if suffix == 'seapp_contexts' else re.search(r'u:object_r:([^:]+):', line)
                if match and match[1] in (domains if suffix == 'seapp_contexts' else types):
                    selected.append(line)
            destination = args.output / partition / 'etc/selinux' / name
            existing = destination.read_text()
            additions = [line for line in selected if line not in existing.splitlines()]
            if suffix != 'seapp_contexts':
                keys = {line.split()[0] for line in existing.splitlines()
                        if line.strip() and not line.startswith('#')}
                if any(line.split()[0] in keys for line in additions):
                    raise ValueError('Context mapping conflict: ' + name)
            if additions:
                destination.write_text(existing.rstrip() + '\n' + '\n'.join(additions) + '\n')
                contexts.append({'file': str(destination.relative_to(args.output)), 'rules': additions})
    source = args.stock / 'product/etc/selinux/product_service_contexts'
    radio = [line for line in source.read_text().splitlines()
             if line.split()[:1] == ['telephony.oem.oemrilhook']]
    if len(radio) != 1 or radio[0].split()[1] != 'u:object_r:radio_service:s0':
        raise ValueError('Unexpected OEM radio binder mapping')
    destination = args.output / 'system_ext/etc/selinux/system_ext_service_contexts'
    destination.write_text(destination.read_text().rstrip() + '\n' + radio[0] + '\n')

    report = {'packages': sorted(packages), 'payloads': payloads, 'contexts': contexts,
              'stock_vendor_mac_permissions_retained': True,
              'platform_apks_resigned': False, 'device_modified': False,
              'runtime_verified': False}
    (args.output / 'pixel-support-stage.json').write_text(json.dumps(report, indent=2) + '\n')
    print(f'Staged {len(packages)} packages and {len(payloads)} payloads')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ['audit', 'stock', 'policy', 'output']:
        parser.add_argument('--' + option, type=Path, required=True)
    stage(parser.parse_args())
