#!/usr/bin/env python3
"""Skip the absent Oppo project-HAL telemetry in the Pixel input-reader path."""
import argparse
import hashlib
import json
from pathlib import Path

INIT_SHA = '0c06fedbf52e1a98ef2ca168010a90d0a238747d475a5db88ed90d74c2ab9d73'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tree', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    path = args.tree / 'system/system/etc/init/hw/init.rc'
    before = path.read_bytes()
    if hashlib.sha256(before).hexdigest() != INIT_SHA:
        raise ValueError('Expected init with early Pixel software-A2DP selection')
    anchor = '    setprop persist.bluetooth.a2dp_offload.disabled true\n'
    if before.decode().count(anchor) != 1:
        raise ValueError('Expected one early initialization anchor')
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / 'before-init.rc').write_bytes(before)
    # lib_inputflingerEx checks this on every key event before looking up the
    # unavailable IOplusProject HAL. It skips diagnostics, not key processing.
    after = before.decode().replace(anchor, anchor +
        '    # No Oppo project HAL exists on Pixel; skip its blocking key telemetry.\n'
        '    setprop persist.sys.saupwk_test true\n', 1)
    path.write_text(after)
    report = {'init_before_sha256': INIT_SHA,
              'init_after_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
              'property': 'persist.sys.saupwk_test=true',
              'native_input_library_modified': False,
              'key_dispatch_and_emergency_shortcuts_modified': False,
              'runtime_verified': False}
    (args.output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print('Staged nonblocking Pixel power-key telemetry configuration')


if __name__ == '__main__':
    main()
