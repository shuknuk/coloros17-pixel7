#!/usr/bin/env python3
"""Compare extracted partition images with OTA manifest sizes and SHA-256 hashes."""
import argparse
import base64
import hashlib
import json
from pathlib import Path


def verify(args):
    manifest = json.loads(args.manifest.read_text())['manifest']
    entries = {p['partition_name']: p['new_partition_info'] for p in manifest['partitions']}
    records = []
    for name in args.partitions:
        if name not in entries or '/' in name or name in {'.', '..'}:
            raise ValueError('Unknown partition: ' + name)
        image = args.images / (name + '.img')
        with image.open('rb') as source:
            digest = hashlib.file_digest(source, 'sha256').digest()
        info = entries[name]
        if image.stat().st_size != int(info['size']) or digest != base64.b64decode(info['hash']):
            raise ValueError('Partition image does not match payload manifest: ' + name)
        records.append({'partition': name, 'bytes': image.stat().st_size,
                        'sha256': digest.hex()})
    args.output.write_text(json.dumps({'all_images_verified': True, 'images': records}, indent=2) + '\n')
    print(f'Verified {len(records)} partition images')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--images', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('partitions', nargs='+')
    verify(parser.parse_args())
