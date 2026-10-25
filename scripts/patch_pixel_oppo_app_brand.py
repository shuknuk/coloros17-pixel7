#!/usr/bin/env python3
"""Retain the donor brand inside three preloaded Oppo app processes on Pixel."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import zipfile
from patch_pixel_haptic_feedback import sha, normalized, APKTOOL_SHA
from dex_hiddenapi import hiddenapi_flags, restore_hiddenapi_flags

JAR_SHA = 'd6da8dd5cb56b780a98e1ab26c7284a974295eee0b8ad0107765c4949a62a36f'
CLASS_SHA = '8bc4c6fedcbc6728430c8644b6422577f93d2b8af7bf9b8970d499502bc63fa5'
CLASS = Path('android/app/OplusActivityThreadExtImpl.smali')
PACKAGES = ('com.oplus.account', 'com.heytap.browser', 'com.heytap.speechassist')


def class_hashes(root):
    def canonical(text):
        def method(match):
            body = match[0]
            aliases = {}
            # Baksmali gives a shared destination separate goto/if labels.
            # Collapse labels at exactly the same instruction address only.
            for group in re.finditer(r'(?m)(?:^[ \t]*:[\w$]+\n){2,}', body):
                labels = re.findall(r':[\w$]+', group[0])
                aliases.update({name: labels[0] for name in labels[1:]})
            seen, lines = set(), []
            for line in body.splitlines():
                pieces = re.split(r'("(?:\\.|[^"\\])*")', line)
                line = ''.join(re.sub(r':[\w$]+', lambda m: aliases.get(m[0], m[0]), part)
                               if i % 2 == 0 else part for i, part in enumerate(pieces))
                if line.strip().startswith(':'):
                    if line.strip() in seen:
                        continue
                    seen.add(line.strip())
                lines.append(line)
            return '\n'.join(lines)
        text = normalized(text)
        text = re.sub(r'(?ms)^\.method[^\n]*\n.*?^\.end method', method, text)
        return normalized(text)
    return {str(p.relative_to(root)): hashlib.sha256(canonical(p.read_text()).encode()).hexdigest()
            for p in root.rglob('*.smali')}

# Runs after zygote fork, before application initialization. The system app flag
# also admits a signed data update of a preload. No global properties change.
INJECTION = '''
    if-eqz p1, :pixel_brand_done
    const-string v0, "panther"
    sget-object v1, Landroid/os/Build;->HARDWARE:Ljava/lang/String;
    invoke-virtual {v0, v1}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v0
    if-eqz v0, :pixel_brand_done
    iget v0, p1, Landroid/content/pm/ApplicationInfo;->flags:I
    and-int/lit16 v0, v0, 0x81
    if-eqz v0, :pixel_brand_done
    iget-object v0, p1, Landroid/content/pm/ApplicationInfo;->packageName:Ljava/lang/String;
    const-string v1, "com.oplus.account"
    invoke-virtual {v1, v0}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v1
    if-nez v1, :pixel_brand_apply
    const-string v1, "com.heytap.browser"
    invoke-virtual {v1, v0}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v1
    if-nez v1, :pixel_brand_apply
    const-string v1, "com.heytap.speechassist"
    invoke-virtual {v1, v0}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v1
    if-eqz v1, :pixel_brand_done
    :pixel_brand_apply
    :pixel_brand_try_start
    const-class v0, Landroid/os/Build;
    const-string v1, "BRAND"
    invoke-virtual {v0, v1}, Ljava/lang/Class;->getDeclaredField(Ljava/lang/String;)Ljava/lang/reflect/Field;
    move-result-object v4
    const-class v0, Ljdk/internal/misc/Unsafe;
    const-string v1, "THE_ONE"
    invoke-virtual {v0, v1}, Ljava/lang/Class;->getDeclaredField(Ljava/lang/String;)Ljava/lang/reflect/Field;
    move-result-object v0
    const/4 v1, 0x1
    invoke-virtual {v0, v1}, Ljava/lang/reflect/Field;->setAccessible(Z)V
    const/4 v1, 0x0
    invoke-virtual {v0, v1}, Ljava/lang/reflect/Field;->get(Ljava/lang/Object;)Ljava/lang/Object;
    move-result-object v0
    check-cast v0, Ljdk/internal/misc/Unsafe;
    invoke-virtual {v0, v4}, Ljdk/internal/misc/Unsafe;->staticFieldOffset(Ljava/lang/reflect/Field;)J
    move-result-wide v2
    invoke-virtual {v0, v4}, Ljdk/internal/misc/Unsafe;->staticFieldBase(Ljava/lang/reflect/Field;)Ljava/lang/Object;
    move-result-object v1
    const-string v4, "OnePlus"
    invoke-virtual/range {v0 .. v4}, Ljdk/internal/misc/Unsafe;->putReferenceVolatile(Ljava/lang/Object;JLjava/lang/Object;)V
    :pixel_brand_try_end
    .catch Ljava/lang/Exception; {:pixel_brand_try_start .. :pixel_brand_try_end} :pixel_brand_failed
    goto :pixel_brand_done
    :pixel_brand_failed
    move-exception v0
    const-string v1, "PixelOppoAppCompat"
    const-string v2, "Unable to retain donor app brand"
    invoke-static {v1, v2, v0}, Landroid/util/Log;->w(Ljava/lang/String;Ljava/lang/String;Ljava/lang/Throwable;)I
    :pixel_brand_done
'''


def main(*, jar_sha=JAR_SHA, class_sha=CLASS_SHA, hook='hookBindApplication',
         parameter='Landroid/content/pm/ApplicationInfo;', parameter_name='ai',
         locals_before=3, locals_after=5, injection=INJECTION, packages=PACKAGES,
         scope=None, description=None, injection_anchor=None):
    parser = argparse.ArgumentParser(description=description or __doc__)
    for name in ('input', 'decoded', 'work', 'apktool', 'dexdump'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    source = args.decoded / 'smali'
    if sha(args.apktool) != APKTOOL_SHA or sha(args.input) != jar_sha or sha(source / CLASS) != class_sha:
        raise ValueError('Unexpected tool, framework JAR, or application hook')
    args.work.mkdir(parents=True, exist_ok=False)
    before = class_hashes(source)
    assembly = args.work / 'assemble'
    shutil.copytree(source, assembly / 'smali')
    shutil.copyfile(args.decoded / 'apktool.yml', assembly / 'apktool.yml')
    target = assembly / 'smali' / CLASS
    original = target.read_text()
    anchor = (f'.method public blacklist {hook}({parameter})V\n    .locals {locals_before}\n'
              f'    .param p1, "{parameter_name}"    # {parameter}\n')
    if original.count(anchor) != 1:
        raise ValueError('Unexpected process initialization hook')
    changed = original.replace(anchor, anchor.replace(f'.locals {locals_before}', f'.locals {locals_after}')
                               + (injection if injection_anchor is None else ''), 1)
    if injection_anchor is not None:
        if changed.count(injection_anchor) != 1:
            raise ValueError('Unexpected custom initialization anchor')
        changed = changed.replace(injection_anchor, injection + injection_anchor, 1)
    target.write_text(changed)
    expected = class_hashes(assembly / 'smali')

    def run(command, name):
        with (args.work / name).open('w') as log:
            subprocess.run([str(a) for a in command], stdout=log, stderr=subprocess.STDOUT, check=True)

    built = args.work / 'brand-dex.jar'
    run(['java', '-Xmx2g', '-jar', args.apktool, 'b', assembly, '-o', built], 'build.log')
    output = args.work / 'oplus-framework.jar'
    with zipfile.ZipFile(args.input) as old, zipfile.ZipFile(built) as new_dex, zipfile.ZipFile(output, 'w') as new:
        flags = hiddenapi_flags(old.read('classes.dex'))
        dex = restore_hiddenapi_flags(new_dex.read('classes.dex'), flags)
        if hiddenapi_flags(dex) != flags:
            raise ValueError('Changed hidden-API restrictions')
        for info in old.infolist():
            data = old.read(info.filename)
            if re.match(r'META-INF/.*\.(SF|RSA|DSA|EC)$', info.filename, re.I) or b'-Digest:' in data:
                raise ValueError('Unexpected signed framework JAR')
            new.writestr(info, dex if info.filename == 'classes.dex' else data)
    with zipfile.ZipFile(built, 'w') as restored:
        restored.writestr('classes.dex', dex)
    verified = args.work / 'verified.dex'
    verified.write_bytes(dex)
    run([args.dexdump, '-c', verified], 'dexdump.log')
    roundtrip = args.work / 'roundtrip'
    run(['java', '-Xmx2g', '-jar', args.apktool, 'd', '-r', '-o', roundtrip, built], 'roundtrip.log')
    after = class_hashes(roundtrip / 'smali')
    if expected != after or [k for k in before if before[k] != after[k]] != [str(CLASS)]:
        raise ValueError('Unexpected rebuilt class changes')
    with zipfile.ZipFile(args.input) as old, zipfile.ZipFile(output) as new:
        if old.namelist() != new.namelist() or any(old.read(n) != new.read(n) for n in old.namelist() if n != 'classes.dex'):
            raise ValueError('Changed unrelated archive entries')
    report = {'input_sha256': jar_sha, 'output_sha256': sha(output), 'changed_class': str(CLASS),
              'unchanged_other_classes': len(before) - 1, 'hiddenapi_flags_preserved': len(flags),
              'packages': packages, 'system_or_updated_system_app_required': True,
              'hardware_guard': 'panther', 'global_properties_modified': False,
              'app_apks_modified': False, 'runtime_verified': False}
    report.update(scope or {'process_local_field': 'Build.BRAND', 'donor_brand': 'OnePlus'})
    (args.work / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
