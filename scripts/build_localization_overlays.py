#!/usr/bin/env python3
"""Build the checked-in English resource overlays against matching APKs."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
from types import SimpleNamespace
from build_pixel_overlay import build


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('catalog', 'tree', 'framework', 'tools', 'keystore', 'output'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--targets-json', type=Path, help='Package to matching APK path overrides for updated apps')
    p.add_argument('--jobs', type=int, choices=(1, 2, 4), default=1)
    p.add_argument('--only-package', action='append', default=[])
    args = p.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    if args.jobs > 1 and not args.keystore.exists():
        raise ValueError('Use one job when creating a new signing keystore')
    catalog = json.loads(args.catalog.read_text())
    overrides = json.loads(args.targets_json.read_text()) if args.targets_json else {}
    args.output.mkdir(parents=True)

    def one(entry):
        package = entry['package']
        record = {'package': package, 'apk_name': entry['apk_name']}
        if entry.get('blocked_reason'):
            return record | {'status': 'blocked', 'reason': entry['blocked_reason']}
        try:
            relative = Path(entry['source'])
            if relative.is_absolute() or '..' in relative.parts:
                raise ValueError('Invalid catalog source path')
            source = args.catalog.parent / relative
            if sha(source / 'strings.xml') != entry['xml_sha256']:
                raise ValueError('Translation source checksum mismatch')
            target = Path(overrides.get(package, args.tree / entry['target_path']))
            if sha(target) != entry['target_sha256']:
                raise ValueError('Target version mismatch; provide the matching APK with --targets-json')
            assembly = args.output / 'sources' / package
            assembly.mkdir(parents=True)
            shutil.copyfile(source / 'AndroidManifest.xml', assembly / 'AndroidManifest.xml')
            for qualifier in catalog['qualifiers']:
                folder = assembly / 'res' / qualifier
                folder.mkdir(parents=True)
                shutil.copyfile(source / 'strings.xml', folder / 'strings.xml')
            destination = args.output / 'packages' / package
            build(SimpleNamespace(source=assembly, target=target, framework=args.framework,
                                  tools=args.tools, output=destination, keystore=args.keystore,
                                  apk_name=entry['apk_name']))
            report = json.loads((destination / 'report.json').read_text())
            return record | {'status': 'built', 'apk': str(destination / entry['apk_name']),
                             'sha256': report['sha256'], 'bindings': report['bindings']}
        except Exception as error:
            return record | {'status': 'failed', 'reason': str(error)}

    selected = [entry for entry in catalog['entries']
                if not args.only_package or entry['package'] in args.only_package]
    if args.only_package and set(args.only_package) != {entry['package'] for entry in selected}:
        raise ValueError('Requested package is absent from the catalog')
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        result = list(pool.map(one, selected))
    (args.output / 'report.json').write_text(json.dumps(result, indent=2) + '\n')
    counts = {state: sum(r['status'] == state for r in result) for state in ('built', 'blocked', 'failed')}
    print(json.dumps(counts))
    for record in result:
        if record['status'] == 'failed':
            print(record['package'], record['reason'])
    return int(counts['failed'] != 0)


if __name__ == '__main__':
    raise SystemExit(main())
