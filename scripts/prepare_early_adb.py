#!/usr/bin/env python3
"""Install a private pre-data ADB service from pinned Pixel files.

Normal ADB is authenticated. --use-recovery-adbd is an explicit private diagnostic
mode without host authorization. Requires pyelftools and patchelf. Never flashes.
"""
import argparse
import hashlib
import io
import zipfile
import json
import re
import subprocess
import sys
from pathlib import Path
from elftools.elf.elffile import ELFFile
from assemble import metadata
from patch_vendor_boot import entries

ADB_CAPEX_SHA256 = '658951f9008302e279ae06b69f578d2f7d56c40973662c50af975d44a4b83996'
STOCK_SHA256 = 'a06f232c70289a8c33597198197d99b23b2983097decec1ef7665fa1f13e8663'

RC = '''# Private first-boot diagnostics; authentication depends on the selected binary.
service pixel_debug_adbd /system/bin/pixel_debug_adbd --device_banner=device
    class core
    disabled
    user root
    group root shell log
    seclabel u:r:adbd:s0
    socket adbd seqpacket 660 system system

on early-fs
    # Stock Pixel creates these in early-boot, after the data/APEX stages.
    mkdir /config/usb_gadget/g1
    mkdir /config/usb_gadget/g1/strings/0x409
    mkdir /config/usb_gadget/g1/configs/b.1
    mkdir /config/usb_gadget/g1/configs/b.1/strings/0x409
    write /config/usb_gadget/g1/idVendor 0x18d1
    write /config/usb_gadget/g1/idProduct 0x4ee7
    write /config/usb_gadget/g1/strings/0x409/serialnumber ${ro.serialno}
    write /config/usb_gadget/g1/strings/0x409/manufacturer Google
    write /config/usb_gadget/g1/strings/0x409/product Pixel7-ColorOS-Debug
    write /config/usb_gadget/g1/configs/b.1/MaxPower 0x384
    mkdir /config/usb_gadget/g1/functions/ffs.adb 0770 shell shell
    mkdir /dev/usb-ffs 0775 shell shell
    mkdir /dev/usb-ffs/adb 0770 shell shell
    mount functionfs adb /dev/usb-ffs/adb rmode=0770,fmode=0660,uid=2000,gid=2000,no_disconnect=1
    setprop sys.usb.controller 11210000.dwc3
    setprop service.adb.listen_addrs tcp:127.0.0.1:5555
    setprop sys.pixel.bootstrap_adb 1
    setprop sys.usb.configfs 1
    setprop sys.usb.config adb
    start pixel_debug_adbd

on property:ro.persistent_properties.ready=true
    setprop persist.sys.usb.config adb

# Keep the diagnostic transport until Android finishes starting.
on property:sys.usb.configfs=2 && property:sys.pixel.bootstrap_adb=1
    setprop sys.usb.configfs 1
    setprop sys.usb.config adb

on property:sys.usb.config=none && property:sys.pixel.bootstrap_adb=1
    setprop sys.usb.config adb

on property:init.svc.adbd=running && property:sys.pixel.bootstrap_adb=1
    stop adbd
    restart pixel_debug_adbd

# Return USB to the stock gadget HAL after a successful boot.
on property:sys.boot_completed=1 && property:sys.pixel.bootstrap_adb=1
    setprop sys.pixel.bootstrap_adb 0
    stop pixel_debug_adbd
    setprop sys.usb.ffs.ready 0
    setprop sys.usb.configfs 2
    setprop service.adb.listen_addrs ""
    start adbd
'''


def debug_usb_rc(keep_after_boot=False):
    if not keep_after_boot:
        return RC
    body = RC[:RC.index('# Return USB to the stock gadget HAL')]
    body += """# Keep the authenticated diagnostic transport available after startup.
on property:sys.boot_completed=1 && property:sys.pixel.bootstrap_adb=1
    setprop persist.sys.usb.config adb
    setprop sys.usb.configfs 1
    setprop sys.usb.config adb
"""
    for config in ['mtp', 'ptp', 'midi', 'rndis', 'ncm', 'accessory', 'charger',
                   'mtp,adb', 'ptp,adb', 'midi,adb', 'rndis,adb', 'ncm,adb', 'accessory,adb']:
        body += ('\non property:sys.usb.config=' + config +
                 ' && property:sys.pixel.bootstrap_adb=1\n    setprop sys.usb.config adb\n')
    return body


def with_runpath(body, runpath, args, filename):
    path = args.output / ('runpath-' + filename)
    before = ELFFile(io.BytesIO(body))
    before_code = {s.name: (s['sh_addr'], s.data()) for s in before.iter_sections() if s['sh_flags'] & 4}
    dynamic = before.get_section_by_name('.dynamic')
    before_needed = [t.needed for t in dynamic.iter_tags() if t.entry.d_tag == 'DT_NEEDED']
    path.write_bytes(body)
    subprocess.run([str(args.patchelf), '--set-rpath', runpath, str(path)], check=True)
    result = path.read_bytes()
    after = ELFFile(io.BytesIO(result))
    after_code = {s.name: (s['sh_addr'], s.data()) for s in after.iter_sections() if s['sh_flags'] & 4}
    after_dynamic = after.get_section_by_name('.dynamic')
    after_needed = [t.needed for t in after_dynamic.iter_tags() if t.entry.d_tag == 'DT_NEEDED']
    runpaths = [tag.runpath for tag in after_dynamic.iter_tags() if tag.entry.d_tag == 'DT_RUNPATH']
    if runpaths != [runpath]:
        raise ValueError('Missing embedded RUNPATH: ' + filename)
    before_interp = [seg.get_interp_name() for seg in before.iter_segments() if seg['p_type'] == 'PT_INTERP']
    after_interp = [seg.get_interp_name() for seg in after.iter_segments() if seg['p_type'] == 'PT_INTERP']
    if before_interp != after_interp:
        raise ValueError('RUNPATH patch changed ELF interpreter: ' + filename)
    if before_code != after_code or before_needed != after_needed:
        raise ValueError('RUNPATH patch changed code or dependencies: ' + filename)
    return result


def prepare(args):
    rc_body = debug_usb_rc(args.keep_debug_usb)
    if args.output.exists():
        raise FileExistsError(args.output)
    if hashlib.sha256(args.vendor_boot.read_bytes()).hexdigest() != STOCK_SHA256:
        raise ValueError('Expected intact DP11.260918.006 Pixel vendor_boot')
    if hashlib.sha256(args.adbd_apex.read_bytes()).hexdigest() != ADB_CAPEX_SHA256:
        raise ValueError('Expected intact DP11 Pixel normal ADB CAPEX')
    marker = json.loads((args.tree / 'debug-adb.json').read_text())
    if not marker['private_development_image'] or not marker['adb_authentication_required']:
        raise ValueError('Authenticated private tree required')
    props = (args.tree / 'system/system/build.prop').read_text()
    if 'ro.adb.secure=1\n' not in props or 'ro.debuggable=1\n' not in props:
        raise ValueError('Unexpected ADB development properties')
    properties = args.tree / 'system/system/etc/selinux/plat_property_contexts'
    if any(line.split() and line.split()[0] == 'sys.pixel.bootstrap_adb' for line in properties.read_text().splitlines()):
        raise ValueError('Diagnostic property context already exists')
    if (args.tree / 'early-adb.json').exists():
        raise ValueError('Early ADB already installed')
    args.output.mkdir(parents=True)
    flags = subprocess.check_output([sys.executable, str(args.unpack), '--boot_img',
                                    str(args.vendor_boot), '--out', str(args.output / 'unpacked'),
                                    '--format', 'mkbootimg', '-0']).decode().rstrip('\0').split('\0')
    fragments = [flags[i + 1] for i, value in enumerate(flags) if value == '--vendor_ramdisk_fragment']
    if len(fragments) != 1:
        raise ValueError('Expected one Pixel ramdisk fragment')
    contents = subprocess.check_output([str(args.lz4), '-d', '-c', fragments[0]])
    source = {name.rstrip(b'\0').decode(): body for _, _, name, body in entries(contents)}
    # Recovery adbd deliberately bypasses authentication on unlocked devices.
    # Use the normal, signed stock ADB module binary instead.
    with zipfile.ZipFile(args.adbd_apex) as outer:
        with zipfile.ZipFile(io.BytesIO(outer.read('original_apex'))) as inner:
            payload = args.output / 'adb-payload.img'
            payload.write_bytes(inner.read('apex_payload.img'))
    extracted = args.output / 'normal-adb'
    extracted.mkdir()
    for directory in ['bin', 'lib64']:
        subprocess.run(['debugfs', '-R', f'rdump /{directory} {extracted}', str(payload)],
                       check=True, capture_output=True)
    if not args.use_recovery_adbd:
        source['system/bin/adbd'] = (extracted / 'bin/adbd').read_bytes()
        for path in (extracted / 'lib64').iterdir():
            if path.is_file() and not path.is_symlink():
                source['system/lib64/' + path.name] = path.read_bytes()
    pending, selected = ['system/bin/adbd'], {}
    while pending:
        name = pending.pop()
        if name in selected:
            continue
        body = source[name]
        elf = ELFFile(io.BytesIO(body))
        dynamic = elf.get_section_by_name('.dynamic')
        needed = [tag.needed for tag in dynamic.iter_tags() if tag.entry.d_tag == 'DT_NEEDED'] if dynamic else []
        selected[name] = body
        pending.extend('system/lib64/' + name for name in needed)
    adbd = selected.pop('system/bin/adbd')
    elf = ELFFile(io.BytesIO(adbd))
    segments = [s for s in elf.iter_segments() if s['p_type'] == 'PT_INTERP']
    if len(segments) != 1 or segments[0].get_interp_name() != '/system/bin/linker64':
        raise ValueError('Unexpected normal adbd interpreter')
    segment = segments[0]
    start, length = segment['p_offset'], segment['p_filesz']
    interpreter = b'/system/bin/pdadbld\0'
    if len(interpreter) > length:
        raise ValueError('Interpreter does not fit existing ELF segment')
    patched = adbd[:start] + interpreter.ljust(length, b'\0') + adbd[start + length:]
    assert patched[:start] == adbd[:start] and patched[start + length:] == adbd[start + length:]
    assert ELFFile(io.BytesIO(patched)).get_section_by_name('.dynamic').data() == elf.get_section_by_name('.dynamic').data()
    patched = with_runpath(patched, '$ORIGIN/../lib64/hw/pixel_debug_adb', args, 'adbd')
    selected = {name: with_runpath(body, '$ORIGIN', args, Path(name).name)
                for name, body in selected.items()}
    records = []
    owners, labels = metadata(args.tree, 'system')
    label_rules = []

    def install(relative, body, mode, label):
        path = args.tree / 'system' / relative
        if path.exists() or path.is_symlink():
            raise FileExistsError(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        path.chmod(mode)
        owners[relative] = f'0 0 {mode:04o}'
        labels[relative] = 'u:object_r:' + label + ':s0'
        label_rules.append('/' + re.escape(relative) + ' ' + labels[relative])
        records.append({'path': 'system/' + relative, 'bytes': len(body),
                        'sha256': hashlib.sha256(body).hexdigest(), 'selinux': labels[relative]})

    # Preflight all destinations before modifying the tree.
    targets = ['system/bin/pixel_debug_adbd', 'system/bin/pdadbld',
               *['system/lib64/hw/pixel_debug_adb/' + Path(n).name for n in selected]]
    for name in targets:
        p = args.tree / 'system' / name
        if p.exists() or p.is_symlink():
            raise FileExistsError(p)
    install('system/bin/pixel_debug_adbd', patched, 0o755, 'adbd_exec')
    install('system/bin/pdadbld', source['system/bin/linker64'], 0o755, 'system_linker_exec')
    for name, body in sorted(selected.items()):
        install('system/lib64/hw/pixel_debug_adb/' + Path(name).name, body, 0o644, 'system_file')
    owners.setdefault('system/lib64/hw', '0 0 0755')
    labels.setdefault('system/lib64/hw', 'u:object_r:system_file:s0')
    directory = 'system/lib64/hw/pixel_debug_adb'
    owners[directory] = '0 0 0755'
    labels[directory] = 'u:object_r:system_file:s0'
    rc = args.tree / 'system/system/etc/init/pixel-debug-usb.rc'
    (args.output / 'previous-pixel-debug-usb.rc').write_bytes(rc.read_bytes())
    old_relative = 'system/etc/init/pixel-debug-usb.rc'
    new_relative = 'system/etc/init/pixel-debug-usb.inc'
    rc.rename(rc.with_suffix('.inc'))
    rc = rc.with_suffix('.inc')
    rc.write_text(rc_body)
    owners[new_relative] = owners.pop(old_relative)
    labels[new_relative] = labels.pop(old_relative)
    primary = args.tree / 'system/system/etc/init/hw/init.rc'
    (args.output / 'previous-init.rc').write_bytes(primary.read_bytes())
    primary.write_text('import /system/etc/init/pixel-debug-usb.inc\n' + primary.read_text())
    (args.tree / 'config/system_fs_config').write_text(''.join(
        'system' + ('/' + k if k else '') + ' ' + v + '\n' for k, v in sorted(owners.items())))
    (args.tree / 'config/system_file_contexts').write_text(''.join(
        '/system' + ('/' + re.escape(k) if k else '') + ' ' + v + '\n' for k, v in sorted(labels.items())))
    contexts = args.tree / 'system/system/etc/selinux/plat_file_contexts'
    (args.output / 'previous-plat_file_contexts').write_bytes(contexts.read_bytes())
    contexts.write_text(contexts.read_text().rstrip() + '\n' + '\n'.join(label_rules) + '\n')
    property_rule = 'sys.pixel.bootstrap_adb u:object_r:usb_control_prop:s0 exact bool'
    (args.output / 'previous-plat_property_contexts').write_bytes(properties.read_bytes())
    properties.write_text(properties.read_text().rstrip() + '\n' + property_rule + '\n')
    report = {'stock_vendor_boot_sha256': STOCK_SHA256,
              'normal_adbd_capex_sha256': ADB_CAPEX_SHA256, 'recovery_adbd_used': args.use_recovery_adbd, 'files': records,
              'private_development_image': True, 'public_distribution_allowed': False,
              'adb_authentication_required': not args.use_recovery_adbd, 'selinux_allow_rules_modified': False, 'file_and_property_labels_added': True,
              'kernel_modified': False, 'device_modified': False, 'runtime_verified': False,
              'usb_setup_before_data_mount': True, 'explicit_init_import': True,
              'startup_trigger': 'early-fs', 'non_root': True,
              'usb_handoff_after_boot': not args.keep_debug_usb,
              'network_listen_address': '127.0.0.1:5555',
              'library_directory': '/system/lib64/hw/pixel_debug_adb',
              'init_rc_sha256': hashlib.sha256(rc_body.encode()).hexdigest(),
              'original_adbd_sha256': hashlib.sha256(adbd).hexdigest(),
              'elf_changes': {'segment': 'PT_INTERP', 'old': '/system/bin/linker64',
                              'new': '/system/bin/pdadbld', 'executable_sections_unchanged': True,
                              'needed_libraries_unchanged': True,
                              'embedded_runpaths': True, 'environment_library_path_required': False}}
    (args.output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    (args.tree / 'early-adb.json').write_text(json.dumps(report, indent=2) + '\n')
    print('Installed private pre-data ADB:', len(records), 'files; no device commands run.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['tree', 'vendor-boot', 'adbd-apex', 'patchelf', 'unpack', 'lz4', 'output']:
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--use-recovery-adbd', action='store_true',
                        help='Private diagnostics only: stock recovery ADB skips host authorization')
    parser.add_argument('--keep-debug-usb', action='store_true',
                        help='Private bring-up: retain diagnostic ADB after Android starts')
    prepare(parser.parse_args())
