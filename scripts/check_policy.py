#!/usr/bin/env python3
"""Offline SELinux link check against a captured Pixel vendor policy interface.

This does not load policy on a device or establish complete ROM compatibility.
Use a compiler matching the Android release, and first check an intact stock base.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess


def policy_inputs(system, system_ext, product, vendor):
    version = (vendor / 'plat_sepolicy_vers.txt').read_text().strip()
    if not version or any(c not in '0123456789.' for c in version):
        raise ValueError('Unexpected vendor policy interface version')
    paths = [system / 'plat_sepolicy.cil',
             vendor / 'plat_pub_versioned.cil', vendor / 'vendor_sepolicy.cil']
    for root, name in ((system_ext, 'system_ext'), (product, 'product')):
        policy = root / f'{name}_sepolicy.cil'
        if policy.exists():
            paths.append(policy)
    for root in (system, system_ext, product):
        mapping = root / 'mapping' / f'{version}.cil'
        if root == system and not mapping.is_file():
            raise FileNotFoundError(f'Missing required platform mapping: {mapping}')
        if mapping.is_file():
            paths.append(mapping)
    genfs_version = vendor / 'genfs_labels_version.txt'
    if genfs_version.exists():
        genfs = genfs_version.read_text().strip()
        if not genfs.isdigit():
            raise ValueError('Unexpected genfs interface version')
        path = system / f'plat_sepolicy_genfs_{genfs}.cil'
        if not path.is_file():
            raise FileNotFoundError(f'Missing genfs policy: {path}')
        paths.append(path)
    for path in paths:
        if not path.is_file():
            raise FileNotFoundError(path)
    return version, paths


def main(args):
    args.output.mkdir(parents=True, exist_ok=True)
    version, paths = policy_inputs(args.system, args.system_ext, args.product, args.vendor)
    # Preserve the version of the known stock precompiled policy, rather than
    # assuming the host compiler's default is accepted by this Pixel kernel.
    header = (args.vendor / 'precompiled_sepolicy').read_bytes()[:64]
    magic, string_length = struct.unpack_from('<II', header)
    if magic != 0xf97cff8c or string_length > 32:
        raise ValueError('Unexpected stock binary SELinux policy header')
    policy_version = struct.unpack_from('<I', header, 8 + string_length)[0]
    command = [str(args.compiler.resolve()), '-m', '-M', 'true', '-G',
               '-c', str(policy_version), '-o', str(args.output / 'policy'),
               '-f', str(args.output / 'file_contexts'), *map(str, paths)]
    result = subprocess.run(command, capture_output=True, text=True)
    (args.output / 'compile.log').write_text(result.stdout + result.stderr)
    exceptions = []
    for parent in args.system.resolve().parents:
        manifest = parent / 'policy-patch.json'
        if manifest.is_file():
            exceptions = json.loads(manifest.read_text()).get('neverallow_compatibility_exceptions', [])
            break
    report = {'vendor_policy_interface': version, 'binary_policy_version': policy_version,
              'link_passed': result.returncode == 0, 'exit_code': result.returncode,
              'neverallow_checks_disabled': False, 'device_modified': False,
              'documented_neverallow_compatibility_exceptions': exceptions,
              'full_rom_compatibility_established': False,
              'compiler_sha256': hashlib.sha256(args.compiler.read_bytes()).hexdigest(),
              'inputs': [{'path': str(p), 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()} for p in paths]}
    (args.output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({k:v for k,v in report.items() if k != 'inputs'}, indent=2))
    print((result.stdout + result.stderr)[:4000])
    return result.returncode


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('system', 'system-ext', 'product', 'vendor', 'compiler', 'output'):
        p.add_argument('--' + name, type=Path, required=True)
    raise SystemExit(main(p.parse_args()))
