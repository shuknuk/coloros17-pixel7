#!/usr/bin/env python3
"""Resume an OEM OTA over HTTP ranges; verify catalog MD5 and record SHA-256."""
import argparse
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_EXCEPTION
import hashlib
import json
import os
from pathlib import Path
import threading
import time
import subprocess
import sys
import urllib.error
import urllib.request


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--metadata', type=Path, required=True)
    parser.add_argument('--resolved', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--resolver-script', type=Path,
                        help='Refresh an expired signed URL using this local Python script')
    parser.add_argument('--connections', type=int, default=8)
    args = parser.parse_args()
    if not 1 <= args.connections <= 16:
        raise ValueError('Connections must be between 1 and 16')
    metadata = json.loads(args.metadata.read_text())
    size, expected = int(metadata['size']), metadata['md5']
    if len(expected) != 32 or any(c not in '0123456789abcdef' for c in expected):
        raise ValueError('Invalid catalog MD5')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    partial = args.output.with_suffix(args.output.suffix + '.partial')
    checkpoint = args.output.with_suffix('.ranges.json')
    if args.output.exists():
        raise ValueError('Completed output already exists; inspect its checksum report')
    if checkpoint.exists():
        state = json.loads(checkpoint.read_text())
        if state['size'] != size or state['md5'] != expected or not partial.exists():
            raise ValueError('Checkpoint does not match the requested OTA')
    else:
        prefix = partial.stat().st_size if partial.exists() else 0
        if prefix > size:
            raise ValueError('Partial file exceeds expected size')
        width = (size - prefix + args.connections - 1) // args.connections
        ranges = []
        if width:
            for start in range(prefix, size, width):
                ranges.append({'start': start, 'end': min(start + width, size), 'next': start})
        state = {'size': size, 'md5': expected, 'prefix': prefix, 'ranges': ranges}
    # Rebalance unfinished ranges on resume without discarding downloaded spans.
    remaining = sum(r['end'] - r['next'] for r in state['ranges'])
    width = max(1, (remaining + args.connections - 1) // args.connections)
    ranges = []
    for part in state['ranges']:
        if part['next'] > part['start']:
            ranges.append({'start': part['start'], 'end': part['next'], 'next': part['next']})
        for start in range(part['next'], part['end'], width):
            ranges.append({'start': start, 'end': min(start + width, part['end']), 'next': start})
    state['ranges'] = ranges
    lock = threading.Lock()
    resolver_lock = threading.Lock()
    stop = threading.Event()
    fd = os.open(partial, os.O_RDWR | os.O_CREAT, 0o600)
    os.ftruncate(fd, size)

    def save():
        with lock:
            os.fsync(fd)
            temporary = checkpoint.with_suffix('.json.tmp')
            temporary.write_text(json.dumps(state, indent=2) + '\n')
            temporary.replace(checkpoint)
            done = state['prefix'] + sum(r['next'] - r['start'] for r in state['ranges'])
        print(f'{done:,} / {size:,} bytes ({done/size:.1%})', flush=True)

    def transfer(part):
        failures = 0
        while failures < 3:
            if stop.is_set() or part['next'] == part['end']:
                return
            start, end = part['next'], part['end']
            url = json.loads(args.resolved.read_text())['url']
            request = urllib.request.Request(url, headers={
                'User-Agent': 'ColorOS-Pixel-Port/1', 'Range': f'bytes={start}-{end-1}'})
            try:
                with urllib.request.urlopen(request, timeout=90) as response:
                    wanted = f'bytes {start}-{end-1}/{size}'
                    if response.status != 206 or response.headers.get('Content-Range') != wanted:
                        raise ValueError('Server did not honor the exact requested range')
                    while not stop.is_set():
                        chunk = response.read(min(4 * 1024**2, end - part['next']))
                        if not chunk:
                            break
                        cursor, remaining = part['next'], memoryview(chunk)
                        while remaining:
                            n = os.pwrite(fd, remaining, cursor)
                            if n <= 0:
                                raise OSError('Short output write')
                            cursor += n
                            remaining = remaining[n:]
                        with lock:
                            part['next'] = cursor
                    if part['next'] != end and not stop.is_set():
                        raise OSError('Incomplete HTTP range')
                return
            except Exception as error:
                if (isinstance(error, urllib.error.HTTPError) and error.code == 403
                        and args.resolver_script is not None):
                    with resolver_lock:
                        # Another transfer may already have refreshed the URL.
                        if json.loads(args.resolved.read_text())['url'] == url:
                            subprocess.run([sys.executable, str(args.resolver_script)],
                                           check=True, stdout=subprocess.DEVNULL)
                failures = 0 if part['next'] > start else failures + 1
                if failures >= 3:
                    raise
                time.sleep(2)

    try:
        save()
        with ThreadPoolExecutor(max_workers=args.connections) as pool:
            futures = {pool.submit(transfer, r) for r in state['ranges'] if r['next'] < r['end']}
            try:
                while futures:
                    finished, futures = wait(futures, timeout=20, return_when=FIRST_EXCEPTION)
                    for future in finished:
                        future.result()
                    save()
            except BaseException:
                stop.set()
                for future in futures:
                    future.cancel()
                raise
    finally:
        save()
        os.close(fd)
    if any(r['next'] != r['end'] for r in state['ranges']):
        raise ValueError('Download is incomplete')
    print('Verifying complete OTA MD5 and SHA-256...', flush=True)
    md5, sha = hashlib.md5(), hashlib.sha256()
    with partial.open('rb') as source:
        while chunk := source.read(8 * 1024**2):
            md5.update(chunk)
            sha.update(chunk)
    if md5.hexdigest() != expected:
        raise ValueError('OTA MD5 differs from catalog')
    partial.replace(args.output)
    report = {'device': metadata['device'], 'version': metadata['version'],
              'path': str(args.output), 'size': size, 'md5': md5.hexdigest(),
              'sha256': sha.hexdigest(), 'catalog_md5_verified': True, 'device_modified': False}
    args.output.with_suffix('.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2), flush=True)


if __name__ == '__main__':
    main()
