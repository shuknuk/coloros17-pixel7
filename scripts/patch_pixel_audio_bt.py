#!/usr/bin/env python3
"""Align audio effects and Bluetooth A2DP properties with Pixel 7 hardware."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import xml.etree.ElementTree as ET

DROP_PROPS = {
    'ro.oplus.audio.effect.type',
    'ro.audio.spatializer_type',
    'ro.audio.spatializer_headtracking_support_hogp',
    'ro.oplus.audio.hdr_switch',
    'persist.vendor.bluetooth.3rd.lhdcv5.support',
    'persist.bluetooth.a2dp_aac_abr.enable',
    'persist.bluetooth.spatial_audio_support',
    'persist.oplus.a2dp_small_volume',
}

REMOVE_AUDIO_FEATURES = (
    'oplus.software.audio.audioeffect_support',
    'oplus.software.audio.audiox_support',
    'oplus.software.audio.route_strategy',
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def patch(args):
    args.output.mkdir(parents=True, exist_ok=False)
    records = []

    # 1. Replace donor system/system/etc/audio_effects.xml with Pixel's vendor audio_effects.xml
    target_effects = args.tree / 'system/system/etc/audio_effects.xml'
    if not target_effects.is_file():
        raise FileNotFoundError(target_effects)
    ET.parse(args.pixel_effects)
    (args.output / 'before-audio_effects.xml').write_bytes(target_effects.read_bytes())
    before_effects_sha = sha(target_effects)
    shutil.copyfile(args.pixel_effects, target_effects)
    records.append({
        'path': 'system/system/etc/audio_effects.xml',
        'before_sha256': before_effects_sha,
        'after_sha256': sha(target_effects),
    })

    # 2. Strip incompatible Oplus AudioX / route_strategy feature declarations
    removed_features = {}
    perm_dir = args.tree / 'product/my_product/etc/permissions'
    for xml_path in sorted(perm_dir.glob('*.xml')):
        before = xml_path.read_bytes()
        text = before.decode()
        changed = False
        for feat in REMOVE_AUDIO_FEATURES:
            text, count = re.subn(
                r'<oplus-feature\s+name="' + re.escape(feat) + r'"\s*/>\s*',
                '',
                text,
            )
            if count:
                removed_features[feat] = removed_features.get(feat, 0) + count
                changed = True
        if changed:
            ET.fromstring(text)
            backup = args.output / xml_path.relative_to(args.tree)
            backup.parent.mkdir(parents=True, exist_ok=True)
            backup.write_bytes(before)
            xml_path.write_bytes(text.encode())
            records.append({
                'path': str(xml_path.relative_to(args.tree)),
                'before_sha256': hashlib.sha256(before).hexdigest(),
                'after_sha256': sha(xml_path),
            })

    # 3. Drop incompatible donor audio/BT offload properties and enforce software A2DP
    build_prop = args.tree / 'product/my_product/build.prop'
    before_prop = build_prop.read_text()
    (args.output / 'before-my_product-build.prop').write_text(before_prop)
    out_lines = []
    dropped = []
    saw_a2dp_disable = False
    for line in before_prop.splitlines():
        if '=' in line and not line.lstrip().startswith('#'):
            key = line.split('=', 1)[0].strip()
            if key in DROP_PROPS:
                dropped.append(line)
                continue
            if key == 'persist.bluetooth.a2dp_offload.disabled':
                out_lines.append('persist.bluetooth.a2dp_offload.disabled=true')
                saw_a2dp_disable = True
                continue
        out_lines.append(line)
    if not saw_a2dp_disable:
        out_lines.append('persist.bluetooth.a2dp_offload.disabled=true')
    after_prop = '\n'.join(out_lines) + '\n'
    build_prop.write_text(after_prop)
    records.append({
        'path': 'product/my_product/build.prop',
        'before_sha256': hashlib.sha256(before_prop.encode()).hexdigest(),
        'after_sha256': sha(build_prop),
    })

    (args.output / 'report.json').write_text(json.dumps({
        'files': records,
        'removed_audio_features': removed_features,
        'dropped_properties': dropped,
        'a2dp_offload_disabled': True,
        'runtime_verified': False,
    }, indent=2) + '\n')
    print(f'Patched audio effects, removed {sum(removed_features.values())} audio features, '
          f'and dropped {len(dropped)} incompatible audio/BT properties.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('tree', 'pixel-effects', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    patch(parser.parse_args())
