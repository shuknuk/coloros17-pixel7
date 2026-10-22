#!/usr/bin/env python3
"""Avoid waiting indefinitely for the absent OPlus NFC extension HAL on Pixel."""
import argparse
import hashlib
import json
from pathlib import Path


def patch(root):
    matches = list(root.glob('smali*/com/android/server/oplus/NfcExtnsService.smali'))
    if len(matches) != 1:
        raise ValueError('Expected one decoded OPlus NFC extension class')
    path = matches[0]
    original = path.read_bytes()
    text = original.decode()
    begin = text.index('.method public getNfcExtnsService()')
    end = text.index('.end method', begin)
    method = text[begin:end]
    old = 'Landroid/os/ServiceManager;->waitForService(Ljava/lang/String;)Landroid/os/IBinder;'
    new = 'Landroid/os/ServiceManager;->checkService(Ljava/lang/String;)Landroid/os/IBinder;'
    if method.count(old) != 1 or 'if-nez v3, :cond_0' not in method:
        raise ValueError('Unrecognized method or missing existing null-service fallback')
    updated = text[:begin] + method.replace(old, new) + text[end:]
    path.write_text(updated)
    report = {
        'file': str(path.relative_to(root)),
        'original_sha256': hashlib.sha256(original).hexdigest(),
        'patched_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
        'replacements': 1,
        'scope': 'OPlus NFC extension lookup only; existing null fallback retained',
        'normal_android_nfc_modified': False,
        'device_modified': False,
        'rebuild_and_roundtrip_required': True,
    }
    (root / 'pixel-nfc-patch.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('decoded_jar', type=Path)
    patch(parser.parse_args().decoded_jar)
