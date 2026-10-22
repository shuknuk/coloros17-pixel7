#!/usr/bin/env python3
"""Preserve physical SIM-slot capacity when only one modem is active."""
import argparse
import hashlib
import json
from pathlib import Path


def patch(root):
    matches = list(root.glob('smali*/com/android/internal/telephony/uicc/UiccController.smali'))
    if len(matches) != 1:
        raise ValueError('Expected exactly one UiccController class')
    path = matches[0]
    original = path.read_bytes()
    text = original.decode()
    begin = text.index('.method private constructor blacklist <init>(')
    end = text.index('.end method', begin)
    method = text[begin:end]
    old = '''    .line 313
    :cond_0
    iget-object p2, p0, Lcom/android/internal/telephony/uicc/UiccController;->mCis:[Lcom/android/internal/telephony/CommandsInterface;

    array-length p2, p2

'''
    if (method.count(old) != 1 or method.count('new-array p2, p2, [Lcom/android/internal/telephony/uicc/UiccSlot;') != 1
            or 'Landroid/internal/telephony/sysprop/TelephonyProperties;->sim_slots_count()' not in method):
        raise ValueError('Unrecognized physical-slot sizing logic')
    updated = method.replace(old, '    .line 313\n    :cond_0\n')
    path.write_text(text[:begin] + updated + text[end:])
    report = {'class': str(path.relative_to(root)),
              'original_sha256': hashlib.sha256(original).hexdigest(),
              'patched_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
              'removed_instructions': 2,
              'change': 'Retain computed physical-slot count for mUiccSlots allocation',
              'logical_modem_arrays_modified': False,
              'rebuild_and_roundtrip_required': True, 'runtime_verified': False}
    (root / 'pixel-slots-patch.json').write_text(json.dumps(report, indent=2) + '\n')
    print('Removed physical-slot count overwrite; logical modem arrays unchanged.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('decoded_jar', type=Path)
    patch(parser.parse_args().decoded_jar)
