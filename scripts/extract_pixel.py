#!/usr/bin/env python3
"""Extract pinned stock Pixel inputs offline; never executes firmware scripts."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

EXPECTED_SHA = 'a2f235d773da922fe5f8ee6dea1fbea7f5fb9badc5b3856aa5ca5f20ed7fa278'
INNER = 'panther_beta-dp11.260918.006/image-panther_beta-dp11.260918.006.zip'
ALLOWED = {'system.img', 'system_ext.img', 'product.img', 'vendor.img',
           'vendor_dlkm.img', 'system_dlkm.img', 'boot.img', 'init_boot.img',
           'vendor_boot.img', 'vendor_kernel_boot.img', 'dtbo.img',
           'vbmeta.img', 'vbmeta_system.img', 'vbmeta_vendor.img', 'super_empty.img'}


def main(args):
    if not set(args.images) <= ALLOWED:
        raise ValueError('Unexpected requested Pixel image')
    digest = hashlib.sha256()
    with args.factory.open('rb') as source:
        for chunk in iter(lambda: source.read(8 * 1024 * 1024), b''):
            digest.update(chunk)
    if digest.hexdigest() != EXPECTED_SHA:
        raise ValueError('Pixel factory ZIP SHA-256 mismatch')
    args.output.mkdir(parents=True, exist_ok=True)
    images = []
    with zipfile.ZipFile(args.factory) as outer:
        info = outer.getinfo(INNER)
        if info.compress_type != zipfile.ZIP_STORED:
            raise ValueError('Unexpected nested ZIP storage layout')
        with outer.open(info) as stream, zipfile.ZipFile(stream) as archive:
            metadata = archive.read('android-info.txt').decode()
            if 'panther' not in metadata or 'cloudripper-17.0-16334835' not in metadata:
                raise ValueError('Unexpected Pixel hardware identity')
            (args.output / 'android-info.txt').write_text(metadata)
            for name in args.images:
                item = archive.getinfo(name)
                print(f'Extracting {name}: {item.file_size} bytes', flush=True)
                with archive.open(item) as source, (args.output / name).open('wb') as dest:
                    shutil.copyfileobj(source, dest, 8 * 1024 * 1024)
                images.append({'name': name, 'size': item.file_size, 'zip_crc32': f'{item.CRC:08x}'})
    report = {'factory_sha256': EXPECTED_SHA, 'images': images, 'zip_crc_verified': True,
              'device_modified': False, 'stock_inputs_only': True}
    (args.output / 'extraction.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('factory', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--images', nargs='+', default=['system.img', 'system_ext.img'])
    main(parser.parse_args())
