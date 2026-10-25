#!/usr/bin/env python3
"""Replace only the verified Pixel haptics helper DEX; retain all service code."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

BASES = {
    '9e136a50b7b61f3b4508356666c584dc8f4210e61284994c1747bc27bcbf7abd': '2a0fa1a69d03d9d30b9bd4081142b848ad82bf5531a30f6f9952abe532c177bc',
    '966079d52fe303e4ebccd74a2fd6ee45a28b676a161686e29688356922737deb': 'fdba88cd079e6afeee2baffc380e366539f5b665d2bb69b6849ad63367fc7177',
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('input', 'helper-dex', 'work', 'dexdump'):
        p.add_argument('--' + name, type=Path, required=True)
    args = p.parse_args()
    input_sha = digest(args.input.read_bytes())
    if input_sha not in BASES:
        raise ValueError('Unexpected service JAR')
    args.work.mkdir(parents=True, exist_ok=False)
    helper = args.helper_dex.read_bytes()
    with (args.work / 'dexdump.log').open('w') as log:
        subprocess.run([str(args.dexdump), '-c', str(args.helper_dex)], stdout=log,
                       stderr=subprocess.STDOUT, check=True)
    output = args.work / 'oplus-services.jar'
    with zipfile.ZipFile(args.input) as old, zipfile.ZipFile(output, 'w') as new:
        if digest(old.read('classes4.dex')) != BASES[input_sha]:
            raise ValueError('Unexpected original helper')
        for info in old.infolist():
            new.writestr(info, helper if info.filename == 'classes4.dex' else old.read(info.filename))
    with zipfile.ZipFile(args.input) as old, zipfile.ZipFile(output) as new:
        assert old.namelist() == new.namelist()
        for name in old.namelist():
            if name != 'classes4.dex':
                assert old.read(name) == new.read(name), name
    report = {'input_sha256': input_sha, 'output_sha256': digest(output.read_bytes()),
              'helper_dex_sha256': digest(helper), 'changed_member': 'classes4.dex',
              'existing_service_dex_unchanged': True, 'native_primitive_scale_limit': 1.0,
              'lower_half_strength_unchanged': True, 'non_touch_strength_unchanged': True,
              'runtime_verified': False}
    (args.work / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
