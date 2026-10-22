#!/usr/bin/env python3
"""Run the Android 17 libvintf core adapter with explicit, hashed inputs.

This does not run full checkvintf or validate kernel/AVB/deprecation metadata.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET


def inputs(args):
    entries = [('--device-manifest', args.device_manifest)]
    entries.extend(('--device-matrix', path) for path in args.device_matrix)
    if args.effective_framework_manifest:
        entries.append(('--framework-manifest', args.effective_framework_manifest))
    else:
        for root in args.framework_root:
            manifest = root / 'manifest.xml'
            if manifest.exists(): entries.append(('--framework-manifest', manifest))
            entries.extend(('--framework-manifest', path) for path in sorted((root / 'manifest').glob('*.xml')))
        if args.apex:
            for path in sorted(args.apex.glob('*/etc/vintf/**/*.xml')):
                node = ET.parse(path).getroot()
                if node.tag != 'manifest' or node.get('type') != 'framework':
                    raise ValueError('Unexpected system APEX VINTF fragment: ' + str(path))
                entries.append(('--framework-manifest', path))
    if args.effective_framework_matrix:
        entries.append(('--framework-matrix', args.effective_framework_matrix))
    else:
        for root in args.framework_root:
            for path in sorted(root.iterdir()) if root.exists() else []:
                if not path.is_file(): continue
                try: node = ET.parse(path).getroot()
                except ET.ParseError: continue
                if node.tag == 'compatibility-matrix' and node.get('type') == 'framework':
                    entries.append(('--framework-matrix', path))
    return entries


def main(args):
    args.output.mkdir(parents=True, exist_ok=True)
    entries = inputs(args)
    command = [str(args.compiler)]
    for option, path in entries:
        command.extend((option, str(path)))
    command.extend(('--output', str(args.output)))
    result = subprocess.run(command, capture_output=True, text=True)
    (args.output / 'check.log').write_text(result.stdout + result.stderr)
    report = {'exit_code': result.returncode, 'core_bidirectional_compatibility_passed': result.returncode == 0,
              'full_checkvintf_passed': False, 'kernel_runtime_checked': False,
              'avb_checked': False, 'deprecation_and_definition_metadata_checked': False,
              'apex_fragments_included': bool(args.apex) or bool(args.effective_framework_manifest),
              'compiler_sha256': hashlib.sha256(args.compiler.read_bytes()).hexdigest(),
              'inputs': [{'kind': option, 'path': str(path),
                          'sha256': hashlib.sha256(path.read_bytes()).hexdigest()} for option, path in entries],
              'command': command, 'device_modified': False, 'flashable_on_pixel': False}
    if args.negative_control:
        if result.returncode:
            raise ValueError('Negative control needs a passing baseline')
        manifest = args.device_manifest
        node = ET.parse(manifest).getroot()
        ET.SubElement(ET.SubElement(node, 'hal', {'format': 'aidl'}), 'name').text = 'dev.nlport.must_not_exist'
        hal = node[-1]
        ET.SubElement(hal, 'version').text = '1'
        ET.SubElement(hal, 'fqname').text = 'IMissing/default'
        invalid = args.output / 'negative-undeclared-vendor-hal.xml'
        ET.ElementTree(node).write(invalid, encoding='unicode')
        negative = [str(invalid) if item == str(manifest) else item for item in command]
        test = subprocess.run(negative, capture_output=True, text=True)
        (args.output / 'negative-control.log').write_text(test.stdout + test.stderr)
        if test.returncode != 1 or 'dev.nlport.must_not_exist' not in test.stdout:
            raise ValueError('Vendor HAL outside the matrix was not rejected')
        report['undeclared_vendor_hal_negative_control_passed'] = True
        # Restore emitted baseline artifacts after the negative test's adapter output.
        subprocess.run(command, capture_output=True, check=True)
    (args.output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(result.stdout + result.stderr, end='')
    return result.returncode


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('compiler', 'device-manifest', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--device-matrix', type=Path, action='append', required=True)
    parser.add_argument('--framework-root', type=Path, action='append', default=[])
    parser.add_argument('--effective-framework-manifest', type=Path)
    parser.add_argument('--effective-framework-matrix', type=Path)
    parser.add_argument('--apex', type=Path)
    parser.add_argument('--negative-control', action='store_true')
    raise SystemExit(main(parser.parse_args()))
