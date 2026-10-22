#!/usr/bin/env python3
"""Register the donor camera SDK at reachable Android shared-library paths."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import xml.etree.ElementTree as ET
import zipfile

HASHES = {
    'com.oplus.camera.unit.sdk.jar': '3873cc99d2bd8af0f14d8e1c4d5c5fcd750686ae39ef6df99e391baf2041933f',
    'com.oplus.camera.unit.sdk.adapter.jar': '5ddf19ea569cd414c762052a4919f4e0c20b62ab543258b2029fe5535879937d',
}


def stage(args):
    records = []
    for name, digest in HASHES.items():
        source = args.tree / 'product/my_product/product_overlay/framework' / name
        if hashlib.sha256(source.read_bytes()).hexdigest() != digest:
            raise ValueError('Unexpected donor SDK: ' + name)
        with zipfile.ZipFile(source) as jar:
            dex = b''.join(jar.read(n) for n in jar.namelist() if n.endswith('.dex'))
        if not dex or (name == 'com.oplus.camera.unit.sdk.jar' and
                b'Lcom/oplus/ocs/camera/appinterface/adapter/CameraAdapterUtils;' not in dex):
            raise ValueError('Missing expected camera SDK classes')
        relative = 'system/system/framework/' + name
        if (args.tree / relative).exists():
            raise FileExistsError(relative)
        records.append({'source': str(source), 'destination': relative, 'sha256': digest})
    relative = 'system/system/etc/permissions/panther-camera-sdk.xml'
    if (args.tree / relative).exists():
        raise FileExistsError(relative)
    root = ET.Element('permissions')
    for name, jar in (
            ('com.oplus.camera.unit.sdk', 'com.oplus.camera.unit.sdk.jar'),
            ('com.oppo.camera.unit.sdk', 'com.oplus.camera.unit.sdk.jar'),
            ('com.oplus.camera.unit.sdk.adapter', 'com.oplus.camera.unit.sdk.adapter.jar')):
        ET.SubElement(root, 'library', name=name, file='/system/framework/' + jar)
    ET.indent(root)
    xml = ET.tostring(root, encoding='utf-8', xml_declaration=True) + b'\n'
    args.output.mkdir(parents=True, exist_ok=False)
    destinations = [r['destination'] for r in records] + [relative]
    for kind in ('fs_config', 'file_contexts'):
        path = args.tree / ('config/system_' + kind)
        before = path.read_text()
        (args.output / path.name).write_text(before)
        lines = [n + ' 0 0 0644' if kind == 'fs_config'
                 else '/' + n.replace('.', r'\.') + ' u:object_r:system_file:s0'
                 for n in destinations]
        path.write_text(before.rstrip() + '\n' + '\n'.join(lines) + '\n')
    for record in records:
        shutil.copyfile(record['source'], args.tree / record['destination'])
    (args.tree / relative).write_bytes(xml)
    (args.output / 'report.json').write_text(json.dumps({
        'libraries': records, 'declaration': relative,
        'jar_contents_modified': False, 'camera_apk_modified': False,
        'vendor_modified': False, 'runtime_verified': False,
    }, indent=2) + '\n')
    print('Staged two unchanged camera SDK JARs and three library declarations.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('tree', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    stage(parser.parse_args())
