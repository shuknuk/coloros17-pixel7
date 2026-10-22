#!/usr/bin/env python3
"""Capture read-only ADB boot logs across USB disconnects and restarts."""
import argparse
import datetime
import json
import subprocess
import time
from pathlib import Path


def capture(args):
    if args.output.exists():
        raise FileExistsError(args.output)
    if args.seconds < 1 or args.max_mib < 1:
        raise ValueError('Positive duration and size limit required')
    args.output.mkdir(parents=True)
    command = [str(args.adb), '-s', args.serial]
    deadline = time.monotonic() + args.seconds
    limit = args.max_mib * 1024**2
    events = args.output / 'events.jsonl'
    samples = args.output / 'state.txt'
    log = args.output / 'logcat.txt'
    process = None

    def event(kind, **values):
        with events.open('a') as out:
            out.write(json.dumps({'time': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                                  'event': kind, **values}) + '\n')

    event('start', serial=args.serial, read_only=True)
    try:
        with log.open('ab') as stream:
            next_sample = 0
            while time.monotonic() < deadline:
                if stream.tell() >= limit:
                    event('size_limit')
                    break
                if process is None:
                    try:
                        state = subprocess.run([*command, 'get-state'], capture_output=True,
                                               text=True, timeout=3)
                    except subprocess.TimeoutExpired:
                        time.sleep(1)
                        continue
                    if state.returncode or state.stdout.strip() != 'device':
                        time.sleep(1)
                        continue
                    event('connected')
                    process = subprocess.Popen([*command, 'logcat', '-b', 'all', '-v', 'threadtime',
                                                *(args.filter or [])],
                                               stdout=stream, stderr=subprocess.STDOUT)
                    next_sample = 0
                if time.monotonic() >= next_sample:
                    query = ('cat /proc/sys/kernel/random/boot_id; uptime; '
                             'getprop sys.boot_completed; getprop init.svc.apexd; '
                             'getprop apexd.status; getprop init.svc.vold; '
                             'getprop init.svc.zygote; getprop init.svc.pixel_debug_adbd; '
                             'getprop sys.usb.config; getprop sys.usb.configfs; getenforce; '
                             'pidof system_server; pidof com.android.phone')
                    try:
                        result = subprocess.run([*command, 'shell', query], capture_output=True,
                                                text=True, timeout=5)
                        with samples.open('a') as out:
                            out.write(datetime.datetime.now(datetime.timezone.utc).isoformat() + '\n')
                            out.write(result.stdout + result.stderr + '\n')
                    except subprocess.TimeoutExpired:
                        event('state_timeout')
                    next_sample = time.monotonic() + 15
                try:
                    process.wait(timeout=min(2, max(0.01, deadline - time.monotonic())))
                    event('logcat_exited', returncode=process.returncode)
                    process = None
                    # A reachable daemon may reject every shell command. Avoid
                    # flooding it with subprocesses while the transport stays up.
                    time.sleep(min(1, max(0, deadline - time.monotonic())))
                except subprocess.TimeoutExpired:
                    pass
    finally:
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        event('finished', log_bytes=log.stat().st_size if log.exists() else 0)
    print('Boot capture saved to', args.output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--adb', type=Path, required=True)
    parser.add_argument('--serial', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--seconds', type=int, default=600)
    parser.add_argument('--max-mib', type=int, default=256)
    parser.add_argument('--filter', action='append', help='Repeatable logcat filter specification')
    capture(parser.parse_args())
