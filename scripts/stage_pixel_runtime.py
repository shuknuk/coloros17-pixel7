#!/usr/bin/env python3
"""Select software A2DP before audio starts and remove ineffective display tuning."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

INIT_SHA = '42deb0786295e5dbc36ddf036a1898cf9ed3850ada318595bd2319e663b65331'
LEGACY_RC = '''# Select the software codec path before the Pixel Bluetooth stack starts.
on load_persist_props_action && property:ro.hardware=panther
    setprop persist.bluetooth.a2dp_offload.disabled true
'''


def stage(args):
    bluetooth = args.component in ('all', 'bluetooth')
    display = args.component in ('all', 'display')
    init = args.tree / 'system/system/etc/init/hw/init.rc'
    original = init.read_bytes()
    anchor = '    load_persist_props\n'
    if original.decode().count(anchor) != 1:
        raise ValueError('Expected one persistent-property loading command')
    if bluetooth and hashlib.sha256(original).hexdigest() != INIT_SHA:
        raise ValueError('Unexpected donor init script')
    display_relative = 'system/system/etc/init/pixel-display.rc'
    display_path = args.tree / display_relative
    if display:
        expected_display = ('# Use the conservative blank-before-doze transition with the retained Pixel HAL.\n'
                            'on load_persist_props_action && property:ro.hardware=panther\n'
                            '    setprop debug.force_blanking true\n')
        if display_path.exists() and display_path.read_text() != expected_display:
            raise ValueError('Unexpected display init file')
    legacy_relative = 'system/system/etc/init/pixel-bluetooth-audio.rc'
    legacy = args.tree / legacy_relative
    if bluetooth and legacy.exists() and legacy.read_text() != LEGACY_RC:
        raise ValueError('Unexpected legacy Bluetooth init file')
    args.output.mkdir(parents=True, exist_ok=False)
    if display and display_path.exists():
        shutil.copyfile(display_path, args.output / display_path.name)
        display_path.unlink()
    if bluetooth:
        (args.output / 'before-init.rc').write_bytes(original)
        updated = original.decode().replace(anchor, anchor +
            '    # Pixel software A2DP must be selected before AudioPolicy loads its XML.\n'
            '    setprop persist.bluetooth.a2dp_offload.disabled true\n', 1)
        init.write_text(updated)
        if legacy.exists():
            shutil.copyfile(legacy, args.output / legacy.name)
            legacy.unlink()
    for kind in ('fs_config', 'file_contexts'):
        path = args.tree / ('config/system_' + kind)
        before = path.read_text()
        (args.output / path.name).write_text(before)
        kept = [line for line in before.splitlines()
                if not ((bluetooth and line.split()[0].lstrip('/').replace(r'\.', '.') == legacy_relative)
                        or (display and line.split()[0].lstrip('/').replace(r'\.', '.') == display_relative))]
        path.write_text('\n'.join(kept) + '\n')
    (args.output / 'report.json').write_text(json.dumps({
        'bluetooth': bluetooth, 'removed_display_experiment': display,
        'init_before_sha256': hashlib.sha256(original).hexdigest(),
        'init_after_sha256': hashlib.sha256(init.read_bytes()).hexdigest(),
        'bluetooth_selection': 'inline immediately after load_persist_props' if bluetooth else None,
        'native_hal_or_firmware_modified': False, 'pairing_database_modified': False,
        'runtime_verified': False,
    }, indent=2) + '\n')
    print('Staged Pixel runtime component: ' + args.component)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('tree', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--component', choices=('all', 'bluetooth', 'display'), default='all')
    stage(parser.parse_args())
