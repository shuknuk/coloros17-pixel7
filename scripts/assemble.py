#!/usr/bin/env python3
"""Assemble a disposable donor tree for Pixel. Original partition images stay intact."""
import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path
from build_erofs import key


def metadata(tree, part):
    owners, labels = {}, {}
    for line in (tree / 'config' / (part + '_fs_config')).read_text().splitlines():
        name, rest = line.split(None, 1)
        owners[key(name, part)] = rest
    for line in (tree / 'config' / (part + '_file_contexts')).read_text().splitlines():
        name, label = line.rsplit(None, 1)
        labels[key(re.sub(r'\\(.)', r'\1', name), part)] = label
    return owners, labels


def assemble(args):
    report_path = args.tree / 'pixel-assembly.json'
    if report_path.exists():
        raise ValueError('Tree already assembled; re-extract the verified donor images to rebuild')
    parts = ['system', 'system_ext', 'product']
    custom = sorted(p.name for p in args.tree.glob('my_*') if p.is_dir())
    specs = {part: metadata(args.tree, part) for part in parts + custom}
    report = {'custom_paths': [], 'replaced_files': [], 'property_changes': [],
              'removed_artifacts': [], 'device_modified': False, 'runtime_verified': False}
    backup = args.tree / 'config-before-pixel'
    if backup.exists():
        raise FileExistsError(backup)
    shutil.copytree(args.tree / 'config', backup)
    for part in custom:
        destination = args.tree / 'product' / part
        if destination.exists():
            raise ValueError('Custom partition destination collision')
        (args.tree / part).rename(destination)
        for index in [0, 1]:
            for name, value in specs[part][index].items():
                specs['product'][index][part + ('/' + name if name else '')] = value
        link = args.tree / 'system' / part
        if link.is_dir() and not link.is_symlink():
            link.rmdir()  # Require an empty original mount point.
        elif link.exists() or link.is_symlink():
            raise ValueError('Unexpected root mount point')
        link.symlink_to('/product/' + part)
        specs['system'][0][part] = '0 0 0777'
        specs['system'][1][part] = 'u:object_r:system_file:s0'
        report['custom_paths'].append({'link': '/' + part, 'target': '/product/' + part})

    def overlay(source, relative):
        destination = args.tree / relative
        if destination.is_symlink():
            raise ValueError('Overlay target is a symlink: ' + str(relative))
        old = hashlib.sha256(destination.read_bytes()).hexdigest() if destination.is_file() else None
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
        report['replaced_files'].append({'destination': str(relative), 'original_sha256': old,
                                        'sha256': hashlib.sha256(destination.read_bytes()).hexdigest()})
    for part in parts:
        for source in sorted((args.support / part).rglob('*')):
            if source.is_file():
                overlay(source, source.relative_to(args.support))
    for source in sorted(args.matrices.glob('*/etc/vintf/*.xml')):
        overlay(source, source.relative_to(args.matrices))
    for source, name in [(args.services, 'services.jar'), (args.oplus_services, 'oplus-services.jar')]:
        relative = Path('system/system/framework') / name
        overlay(source, relative)
        for suffix in ['.fsv_meta', '.prof', '.prof.fsv_meta']:
            artifact = args.tree / (str(relative) + suffix)
            if artifact.exists():
                artifact.unlink()
                report['removed_artifacts'].append(str(artifact.relative_to(args.tree)))
        stem = Path(name).stem
        for folder in ['arm64', 'oat/arm64']:
            for artifact in (args.tree / 'system/system/framework' / folder).glob(stem + '.*'):
                artifact.unlink()
                report['removed_artifacts'].append(str(artifact.relative_to(args.tree)))
    stock = {}
    for line in args.pixel_properties.read_text().splitlines():
        if line and not line.startswith('#') and '=' in line:
            name, value = line.split('=', 1)
            stock[name] = value
    identity = {'brand': 'google', 'manufacturer': 'Google', 'model': 'Pixel 7',
                'device': 'panther', 'name': 'panther_beta'}
    for path in sorted(args.tree.rglob('*build.prop')):
        if not path.is_file() or path.is_symlink():
            continue
        lines = []
        for line in path.read_text(errors='strict').splitlines():
            if '=' not in line or line.lstrip().startswith('#'):
                lines.append(line)
                continue
            name, value = line.split('=', 1)
            name = name.strip()
            updated = value
            drop = False
            if name.startswith(('ro.vendor.', 'ro.product.vendor.', 'ro.hardware.', 'ro.board.')):
                drop = name not in stock
                updated = stock.get(name, '')
            elif name.startswith(('ro.bootimage.', 'ro.product.bootimage.', 'ro.odm.', 'ro.product.odm.')):
                drop = True
            elif name == 'ro.product.first_api_level':
                updated = stock[name]
            elif name == 'ro.product.oplus.wlan.ko':
                drop = True
            else:
                match = re.fullmatch(r'ro.product.(?:(?:system|system_ext|product)\.)?(brand|manufacturer|model|device|name)', name)
                if match:
                    updated = identity[match[1]]
                elif name == 'ro.build.product':
                    updated = 'panther'
                elif name == 'ro.product.locale':
                    updated = 'en-US'
            if drop or updated != value:
                report['property_changes'].append({'file': str(path.relative_to(args.tree)),
                                                   'name': name, 'old': value,
                                                   'new': None if drop else updated})
            if not drop:
                lines.append(name + '=' + updated)
        path.write_text('\n'.join(lines) + '\n')

    native = json.loads((args.support / 'pixel-native-support.json').read_text())
    for entry in native['payloads']:
        part, relative = entry['destination'].split('/', 1)
        specs[part][0][relative] = entry['fs_config']
        specs[part][1][relative] = entry['selinux']
    for part in parts:
        owners, labels = specs[part]
        for path in [args.tree / part, *sorted((args.tree / part).rglob('*'))]:
            relative = path.relative_to(args.tree / part).as_posix()
            relative = '' if relative == '.' else relative
            if relative not in owners:
                if path.is_dir() and not path.is_symlink():
                    owners[relative] = '0 0 0755'
                elif path.is_file() and not path.is_symlink() and relative.startswith(('etc/', 'app/', 'priv-app/', 'lib64/', 'framework/', 'system/etc/')):
                    owners[relative] = '0 0 0644'
                else:
                    raise ValueError('New file needs explicit metadata: ' + str(path))
            if relative not in labels:
                labels[relative] = ('u:object_r:system_lib_file:s0' if relative.startswith('lib64/')
                                    else 'u:object_r:system_file:s0')
        config = ['/' + ' ' + owners['']]
        contexts = ['/' + ' ' + labels['']]
        for name in sorted(owners):
            config.append(part + ('/' + name if name else '/') + ' ' + owners[name])
        for name in sorted(labels):
            contexts.append(re.escape('/' + part + ('/' + name if name else '')) + ' ' + labels[name])
        (args.tree / 'config' / (part + '_fs_config')).write_text('\n'.join(config) + '\n')
        (args.tree / 'config' / (part + '_file_contexts')).write_text('\n'.join(contexts) + '\n')
    report_path.write_text(json.dumps(report, indent=2) + '\n')
    print(report_path)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ['tree', 'support', 'matrices', 'services', 'oplus-services', 'pixel-properties']:
        parser.add_argument('--' + option, type=Path, required=True)
    assemble(parser.parse_args())
