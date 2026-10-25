#!/usr/bin/env python3
"""Set the Pixel's fresh-install dual-SIM default; keep persisted user choices."""
import argparse
import hashlib
import json
from pathlib import Path

BUILD_PROP_SHA = '53641ca335d99c80b726d67a40bdd7fb0a843f45f93f68263f0294b7589f8aef'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tree', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    path = args.tree / 'system/system/build.prop'
    before = path.read_bytes()
    if hashlib.sha256(before).hexdigest() != BUILD_PROP_SHA:
        raise ValueError('Unexpected Pixel-port system properties')
    if 'persist.radio.multisim.config=' in before.decode():
        raise ValueError('An explicit modem-count default already exists')
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / 'before-build.prop').write_bytes(before)
    path.write_text(before.decode().rstrip() +
        '\n\n# Pixel 7 supports a physical SIM and eSIM concurrently.\n'
        'persist.radio.multisim.config=dsds\n')
    (args.output / 'report.json').write_text(json.dumps({
        'before_sha256': BUILD_PROP_SHA,
        'after_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
        'default': 'dsds', 'persisted_user_choices_preserved': True,
        'profiles_erased_or_downloaded': False,
        'radio_firmware_modified': False,
    }, indent=2) + '\n')
    print('Staged fresh-install dual-SIM default')


if __name__ == '__main__':
    main()
