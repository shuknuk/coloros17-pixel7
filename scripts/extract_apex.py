#!/usr/bin/env python3
"""Extract native libraries from local APEX/CAPEX inputs for offline ELF checks.

Does not install or repackage APEXes. The originals remain unchanged.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import zipfile


def apex_name(data):
    # ApexManifest.name is protobuf field 1, length-delimited. Read it without
    # depending on generated platform protobuf bindings.
    def varint(position):
        value = 0
        for shift in range(0, 70, 7):
            byte = data[position]
            position += 1
            value |= (byte & 127) << shift
            if byte < 128:
                return value, position
        raise ValueError('Invalid protobuf varint')
    position = 0
    while position < len(data):
        tag, position = varint(position)
        field, wire = tag >> 3, tag & 7
        if wire == 2:
            size, position = varint(position)
            value = data[position:position + size]
            if len(value) != size:
                raise ValueError('Truncated APEX manifest')
            position += size
            if field == 1:
                name = value.decode('utf-8')
                if not re.fullmatch(r'[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)+', name):
                    raise ValueError('Unsafe APEX module name')
                return name
        elif wire == 0:
            _, position = varint(position)
        elif wire in (1, 5):
            position += 8 if wire == 1 else 4
        else:
            raise ValueError('Unsupported protobuf wire type')
    raise ValueError('APEX manifest has no module name')


def main(args):
    if args.output.exists():
        raise FileExistsError('Use a fresh extraction directory')
    args.output.mkdir(parents=True)
    records = []
    payload = args.output / '.payload.img'
    try:
        for source in sorted(args.input.iterdir()):
            if not source.is_file() or source.suffix not in ('.apex', '.capex'):
                continue
            with zipfile.ZipFile(source) as outer:
                memory = io.BytesIO(outer.read('original_apex')) if 'original_apex' in outer.namelist() else None
                archive = zipfile.ZipFile(memory) if memory else outer
                name = apex_name(archive.read('apex_manifest.pb'))
                destination = args.output / name
                if destination.exists():
                    raise ValueError('Duplicate APEX module: ' + name)
                destination.mkdir()
                erofs_work = args.output / '.erofs-work'
                erofs_work.mkdir(exist_ok=True)
                payload = args.output / (name + '.img')
                with archive.open('apex_payload.img') as image, payload.open('wb') as output:
                    shutil.copyfileobj(image, output, 8 * 1024 * 1024)
                if memory:
                    archive.close()
                with payload.open('rb') as image:
                    header = image.read(2048)
                    ext4 = header[1080:1082] == b'\x53\xef'
                    erofs = header[1024:1028] == b'\xe2\xe1\xf5\xe0'
                    if not ext4 and not erofs:
                        raise ValueError('Unknown APEX payload filesystem: ' + name)
                has_lib64 = has_vintf = True
                if erofs:
                    listing = subprocess.run([str(args.erofs), '-i', str(payload), '-p'],
                                             text=True, capture_output=True, check=True)
                    (destination / 'filesystem-list.txt').write_text(listing.stdout)
                    has_lib64 = 'fsConfig=[/lib64 ' in listing.stdout
                    has_vintf = 'fsConfig=[/etc/vintf ' in listing.stdout
                with (destination / 'extract.log').open('w') as log:
                    command = (['debugfs', '-R', 'rdump /lib64 ' + str(destination), str(payload)]
                               if ext4 else [str(args.erofs), '-s', '-i', str(payload),
                                             '-X', '/lib64', '-o', str(erofs_work)])
                    result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT) if has_lib64 else None
                if result is not None and result.returncode:
                    raise RuntimeError('APEX debugfs extraction failed: ' + name)
                (destination / 'etc').mkdir(exist_ok=True)
                with (destination / 'vintf-extract.log').open('w') as log:
                    command = (['debugfs', '-R', 'rdump /etc/vintf ' + str(destination / 'etc'), str(payload)]
                               if ext4 else [str(args.erofs), '-s', '-i', str(payload),
                                             '-X', '/etc/vintf', '-o', str(erofs_work)])
                    vintf_result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT) if has_vintf else None
                if erofs and (has_lib64 or has_vintf):
                    # The extractor truncates image basenames at the first dot.
                    # Isolate its output, then restore the protobuf module name.
                    extracted = erofs_work / name.split('.')[0]
                    if not extracted.is_dir():
                        raise ValueError('EROFS module output missing: ' + name)
                    shutil.copytree(extracted, destination, dirs_exist_ok=True, symlinks=True)
                shutil.rmtree(erofs_work)
                libraries = list((destination / 'lib64').rglob('*.so'))
                for library in libraries:
                    if library.is_file():
                        with library.open('rb') as stream:
                            if stream.read(4) != b'\x7fELF':
                                raise ValueError('Invalid extracted native library: ' + str(library))
                records.append({'module': name, 'container': str(source),
                                'container_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
                                'libraries': len(libraries),
                                'vintf_extract_exit_code': vintf_result.returncode if vintf_result else None,
                                'vintf_fragments': [str(p.relative_to(destination)) for p in
                                                    (destination / 'etc/vintf').rglob('*') if p.is_file()]})
                print(name, len(libraries), flush=True)
                payload.unlink()
    finally:
        payload.unlink(missing_ok=True)
    (args.output / 'extraction.json').write_text(json.dumps({
        'modules': records, 'device_modified': False,
        'apex_signature_verification_performed': False,
        'source_requirement': 'Use only previously hash-verified firmware input trees.'}, indent=2) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--erofs', type=Path, required=True)
    main(parser.parse_args())
