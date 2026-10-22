#!/usr/bin/env python3
"""Use the existing unavailable-service fallback for Pixel performance feedback."""
import argparse
import hashlib
import json
from pathlib import Path


def patch(root):
    matches = list(root.glob('smali*/com/qualcomm/qti/Performance.smali'))
    if len(matches) != 1:
        raise ValueError('Expected one Qualcomm Performance class')
    path = matches[0]
    original = path.read_bytes()
    text = original.decode()
    begin = text.index('.method public varargs blacklist perfGetFeedbackExtn(')
    end = text.index('.end method', begin)
    method = text[begin:end]
    anchor = '''    move-result v2

    .line 374
'''
    addition = '''    if-nez v2, :pixel_feedback_fallback

    const-string v0, "ro.product.vendor.device"

    invoke-static {v0}, Landroid/os/SystemProperties;->get(Ljava/lang/String;)Ljava/lang/String;

    move-result-object v0

    const-string v2, "panther"

    invoke-virtual {v0, v2}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z

    move-result v2

    :pixel_feedback_fallback
'''
    if (method.count(anchor) != 1 or method.count('if-nez v2, :cond_0') != 1
            or method.count('->native_perf_get_feedback_extn(') != 1
            or 'sget-object v0, Lcom/qualcomm/qti/Performance;->sPerfService:' not in method):
        raise ValueError('Unrecognized native-feedback guard or missing binder fallback')
    changed = method.replace(anchor, '    move-result v2\n\n' + addition + '\n    .line 374\n')
    path.write_text(text[:begin] + changed + text[end:])
    report = {'class': str(path.relative_to(root)),
              'original_sha256': hashlib.sha256(original).hexdigest(),
              'patched_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
              'scope': 'perfGetFeedbackExtn on Pixel 7; existing virtual-device fallback retained',
              'native_method_modified': False, 'rebuild_and_roundtrip_required': True,
              'runtime_verified': False}
    (root / 'pixel-performance-patch.json').write_text(json.dumps(report, indent=2) + '\n')
    print('Pixel performance feedback now uses the existing service fallback.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('decoded_jar', type=Path)
    patch(parser.parse_args().decoded_jar)
