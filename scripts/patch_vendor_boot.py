#!/usr/bin/env python3
"""Add EROFS alternatives to stock Pixel first-stage fstabs, preserving ext4."""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path


def entries(data):
    position = 0
    result = []
    while position + 110 <= len(data):
        header = data[position:position + 110]
        if header[:6] not in [b'070701', b'070702']:
            raise ValueError('Unsupported CPIO header')
        fields = [int(header[6 + i * 8:14 + i * 8], 16) for i in range(13)]
        start = position + 110
        name = data[start:start + fields[11]]
        body = (start + fields[11] + 3) & ~3
        end = body + fields[6]
        if not name.endswith(b'\0') or end > len(data):
            raise ValueError('Truncated CPIO entry')
        result.append((header[:6], fields, name, data[body:end]))
        position = (end + 3) & ~3
        if name == b'TRAILER!!!\0':
            if any(data[position:]):
                raise ValueError('Unexpected trailing CPIO content')
            return result
    raise ValueError('CPIO trailer missing')


def serialize(items):
    result = bytearray()
    for magic, original_fields, name, body in items:
        fields = original_fields.copy()
        fields[6] = len(body)
        if magic == b'070702':
            fields[12] = sum(body) & 0xffffffff
        result += magic + ''.join(f'{n:08x}' for n in fields).encode() + name
        result += b'\0' * (-len(result) % 4)
        result += body
        result += b'\0' * (-len(result) % 4)
    result += b'\0' * (-len(result) % 512)
    return bytes(result)


def patch(args):
    if args.work.exists() or args.output.exists():
        raise FileExistsError('Use fresh work and output paths')
    args.work.mkdir(parents=True)
    unpack = args.tools / 'unpack_bootimg.py'
    mkboot = args.tools / 'mkbootimg.py'
    command = [sys.executable, str(unpack), '--boot_img', str(args.input),
               '--out', str(args.work / 'stock'), '--format', 'mkbootimg', '-0']
    flags = subprocess.check_output(command).decode().rstrip('\0').split('\0')
    fragments = [flags[i + 1] for i, value in enumerate(flags) if value == '--vendor_ramdisk_fragment']
    if len(fragments) != 1:
        raise ValueError('Expected one stock Pixel vendor ramdisk fragment')
    original = subprocess.check_output([str(args.lz4), '-d', '-c', fragments[0]])
    before = entries(original)
    changed = []
    records = []
    for magic, fields, name, body in before:
        path = name.rstrip(b'\0').decode()
        if path in ['first_stage_ramdisk/system/etc/fstab.gs201',
                    'first_stage_ramdisk/system/etc/fstab.gs201-fips']:
            lines = []
            count = 0
            for line in body.decode().splitlines():
                columns = line.split()
                if len(columns) == 5 and columns[0] in ['system', 'system_ext', 'product']:
                    if columns[2] != 'ext4':
                        raise ValueError('Unexpected original filesystem type')
                    alternative = columns.copy()
                    alternative[2] = 'erofs'
                    lines.append('\t'.join(alternative))
                    count += 1
                lines.append(line)
            if count != 3:
                raise ValueError('Expected three ext4 system partition entries')
            replacement = ('\n'.join(lines) + '\n').encode()
            records.append({'file': path, 'alternatives_added': count,
                            'original_sha256': hashlib.sha256(body).hexdigest(),
                            'patched_sha256': hashlib.sha256(replacement).hexdigest()})
            body = replacement
        changed.append((magic, fields, name, body))
    if len(records) != 2:
        raise ValueError('Expected both Pixel first-stage fstabs')
    cpio = args.work / 'patched.cpio'
    cpio.write_bytes(serialize(changed))
    after = entries(cpio.read_bytes())
    for left, right in zip(changed, after, strict=True):
        assert left[0] == right[0] and left[2:] == right[2:]
        assert all(left[1][i] == right[1][i] for i in range(13) if i not in [6, 12])
    fragment = args.work / 'vendor_ramdisk.lz4'
    with fragment.open('wb') as stream:
        subprocess.run([str(args.lz4), '-l', '-9', '-c', str(cpio)], stdout=stream, check=True)
    flags = [str(fragment) if value == fragments[0] else value for value in flags]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, str(mkboot), *flags, '--vendor_boot', str(args.output)], check=True)
    check_flags = subprocess.check_output([sys.executable, str(unpack), '--boot_img', str(args.output),
                                          '--out', str(args.work / 'roundtrip'), '--format', 'mkbootimg', '-0'])
    new_flags = check_flags.decode().rstrip('\0').split('\0')
    # Header values are identical; only the paths used for extracted files differ.
    file_options = {'--vendor_bootconfig', '--vendor_ramdisk_fragment', '--dtb'}
    for i, (old, new) in enumerate(zip(flags, new_flags, strict=True)):
        if i and flags[i - 1] in file_options:
            assert Path(old).read_bytes() == Path(new).read_bytes()
        else:
            assert old == new, (old, new)
    report = {'fstab_changes': records, 'entries_preserved': len(before),
              'kernel_modified': False, 'dtb_modified': False, 'boot_parameters_modified': False,
              'original_ext4_entries_retained': True, 'avb_footer_added': False,
              'device_modified': False, 'flash_ready': False,
              'input_sha256': hashlib.sha256(args.input.read_bytes()).hexdigest(),
              'output_sha256': hashlib.sha256(args.output.read_bytes()).hexdigest()}
    args.output.with_suffix('.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ['input', 'output', 'work', 'tools', 'lz4']:
        parser.add_argument('--' + option, type=Path, required=True)
    patch(parser.parse_args())
