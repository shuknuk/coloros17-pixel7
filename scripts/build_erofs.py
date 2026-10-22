#!/usr/bin/env python3
"""Build and validate an EROFS image from an extracted tree and its metadata.

Streams numeric owners, modes, SELinux labels and capabilities through a PAX tar
so the build needs no root privileges. Does not add AVB or operate on a phone.
"""
import argparse
import base64
import hashlib
import json
import os
import re
import resource
import signal
import struct
import subprocess
import tarfile
from pathlib import Path


def key(path, partition):
    path = path.strip('/')
    if path == partition:
        return ''
    return path.removeprefix(partition + '/')


def build(args):
    if args.output.exists():
        raise FileExistsError(args.output)
    owners, labels = {}, {}
    for line in args.fs_config.read_text().splitlines():
        path, uid, gid, mode, *extra = line.split()
        caps = 0
        for field in extra:
            if not field.startswith('capabilities='):
                raise ValueError('Unknown fs_config field: ' + field)
            caps = int(field.split('=', 1)[1], 0)
        if not 0 <= caps < 2**64:
            raise ValueError('Invalid capability mask')
        owners[key(path, args.partition)] = (int(uid), int(gid), int(mode, 8), caps)
    for line in args.file_contexts.read_text().splitlines():
        path, context = line.rsplit(None, 1)
        labels[key(re.sub(r'\\(.)', r'\1', path), args.partition)] = context
    excludes = []
    if args.exclude_file:
        excludes = json.loads(args.exclude_file.read_text())
        for name in excludes:
            if not name or Path(name).is_absolute() or '..' in Path(name).parts:
                raise ValueError('Invalid excluded path')
            if not (args.tree / name).exists():
                raise ValueError('Excluded path does not exist: ' + name)
    files = [args.tree, *sorted(args.tree.rglob('*'))]
    files = [path for path in files if not any(
        path.relative_to(args.tree).as_posix() == prefix or
        path.relative_to(args.tree).as_posix().startswith(prefix + '/') for prefix in excludes)]
    # Validate all entries before starting a potentially lengthy build.
    for path in files:
        relative = path.relative_to(args.tree).as_posix()
        relative = '' if relative == '.' else relative
        if relative not in owners or relative not in labels:
            raise ValueError('Missing metadata for: ' + relative)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    partial = args.output.with_suffix(args.output.suffix + '.partial')
    if partial.exists():
        raise FileExistsError(partial)
    command = [str(args.mkfs.resolve()), '--tar=f', '-b4096', '-C4096',
               '-zlz4hc,level=9', '-T', str(args.timestamp), '--all-time',
               '-U', 'clear', str(partial)]
    log_path = args.output.with_suffix('.build.log')
    environment = os.environ.copy()
    setup_child = None
    if args.tmpdir:
        # erofs-utils 1.9 prefers staging tar data at a 1 TiB offset in the
        # output file. A finite file limit makes it use its TMPDIR fallback.
        # Keep that uncompressed scratch in RAM when disk space is limited.
        raw_bytes = sum(p.stat().st_size for p in files if p.is_file() and not p.is_symlink())
        available = os.statvfs(args.tmpdir)
        if available.f_bavail * available.f_frsize < raw_bytes + 64 * 1024**2:
            raise ValueError('Insufficient space in scratch directory')
        environment['TMPDIR'] = str(args.tmpdir.resolve())
        limit = max(args.max_bytes or 0, raw_bytes + 512 * 1024**2)
        def setup_child():
            signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
            resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))
    try:
        with log_path.open('w') as log:
            process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=log, stderr=log,
                                       env=environment, preexec_fn=setup_child)
            try:
                with tarfile.open(fileobj=process.stdin, mode='w|', format=tarfile.PAX_FORMAT) as archive:
                    for path in files:
                        relative = path.relative_to(args.tree).as_posix()
                        name = '' if relative == '.' else relative
                        entry = archive.gettarinfo(str(path), arcname=relative)
                        uid, gid, mode, caps = owners[name]
                        entry.uid, entry.gid, entry.mode = uid, gid, mode
                        entry.uname = entry.gname = ''
                        entry.mtime = args.timestamp
                        attrs = {'security.selinux': (labels[name] + '\0').encode()}
                        if caps:
                            attrs['security.capability'] = struct.pack(
                                '<IIIII', 0x02000001, caps & 0xffffffff, 0, caps >> 32, 0)
                        entry.pax_headers = {
                            'LIBARCHIVE.xattr.' + k: base64.b64encode(v).decode()
                            for k, v in attrs.items()
                        }
                        if entry.isfile():
                            with path.open('rb') as source:
                                archive.addfile(entry, source)
                        else:
                            archive.addfile(entry)
                process.stdin.close()
                if process.wait() != 0:
                    raise RuntimeError('mkfs.erofs failed; see ' + str(log_path))
            except BaseException:
                process.stdin.close()
                if process.poll() is None:
                    process.terminate()
                process.wait()
                raise
            if args.max_bytes and partial.stat().st_size > args.max_bytes:
                raise ValueError('Image exceeds the requested partition budget')
            subprocess.run([str(args.fsck.resolve()), '--extract', str(partial)],
                           stdout=log, stderr=log, check=True)
        with partial.open('rb') as image:
            digest = hashlib.file_digest(image, 'sha256').hexdigest()
        partial.replace(args.output)
        report = {'image': str(args.output), 'bytes': args.output.stat().st_size,
                  'sha256': digest, 'files': len(files), 'fsck_full_decode_passed': True,
                  'metadata_source': {'fs_config': str(args.fs_config),
                                      'file_contexts': str(args.file_contexts)},
                  'avb_footer_added': False, 'device_modified': False,
                  'excluded_paths': excludes,
                  'scratch_directory': str(args.tmpdir) if args.tmpdir else None,
                  'flash_ready': False, 'command': command}
        args.output.with_suffix('.json').write_text(json.dumps(report, indent=2) + '\n')
        print(json.dumps(report, indent=2))
    except BaseException:
        partial.unlink(missing_ok=True)
        raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ['tree', 'fs-config', 'file-contexts', 'mkfs', 'fsck', 'output']:
        parser.add_argument('--' + option, type=Path, required=True)
    parser.add_argument('--partition', required=True)
    parser.add_argument('--timestamp', type=int, default=1791417600)
    parser.add_argument('--max-bytes', type=int)
    parser.add_argument('--exclude-file', type=Path,
                        help='JSON list of exact source-relative directories to omit')
    parser.add_argument('--tmpdir', type=Path, help='Use this directory for uncompressed tar scratch')
    build(parser.parse_args())
