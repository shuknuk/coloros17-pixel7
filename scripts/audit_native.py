#!/usr/bin/env python3
"""Conservative offline ELF dependency/symbol inventory for ROM bring-up.

Checks strong undefined names against each root's transitive DT_NEEDED closure.
The flattened search is broader than Android linker namespaces: a pass is not a
runtime/namespace or symbol-version verdict. Missing symbols remain actionable.
"""
import argparse
from collections import defaultdict, deque
import hashlib
import gzip
import json
from pathlib import Path
from elftools.elf.elffile import ELFFile


def read_elf(path, label, group):
    if path.is_symlink() or not path.is_file():
        return None
    with path.open('rb') as file:
        if file.read(4) != b'\x7fELF':
            return None
        file.seek(0)
        elf = ELFFile(file)
        if elf.elfclass != 64 or elf['e_machine'] != 'EM_AARCH64':
            return None
        needed, soname, exports, required = [], path.name, set(), set()
        exported_versions, required_versions, need_versions, defined_versions = set(), set(), {}, {}
        global_version_exports = set()
        dynamic = elf.get_section_by_name('.dynamic')
        if dynamic:
            for tag in dynamic.iter_tags():
                if tag.entry.d_tag == 'DT_NEEDED': needed.append(tag.needed)
                if tag.entry.d_tag == 'DT_SONAME': soname = tag.soname
        version_needed = elf.get_section_by_name('.gnu.version_r')
        if version_needed:
            for parent, auxiliaries in version_needed.iter_versions():
                for auxiliary in auxiliaries:
                    need_versions[auxiliary['vna_other'] & 0x7fff] = (parent.name, auxiliary.name)
        version_defined = elf.get_section_by_name('.gnu.version_d')
        if version_defined:
            for parent, auxiliaries in version_defined.iter_versions():
                names = list(auxiliaries)
                if names: defined_versions[parent['vd_ndx'] & 0x7fff] = names[0].name
        versions = elf.get_section_by_name('.gnu.version')
        symbols = elf.get_section_by_name('.dynsym')
        if symbols:
            for index, symbol in enumerate(symbols.iter_symbols()):
                if not symbol.name:
                    continue
                version = versions.get_symbol(index)['ndx'] if versions else None
                number = version & 0x7fff if isinstance(version, int) else 1 if version == 'VER_NDX_GLOBAL' else 0
                hidden = bool(version & 0x8000) if isinstance(version, int) else False
                if symbol['st_shndx'] == 'SHN_UNDEF':
                    if symbol['st_info']['bind'] == 'STB_GLOBAL':
                        if number in need_versions:
                            library, name = need_versions[number]
                            required_versions.add((library, symbol.name, name))
                        else: required.add(symbol.name)
                elif (symbol['st_info']['bind'] in ('STB_GLOBAL', 'STB_WEAK', 'STB_GNU_UNIQUE')
                      and symbol['st_other']['visibility'] in ('STV_DEFAULT', 'STV_PROTECTED')):
                    if not hidden: exports.add(symbol.name)
                    if number == 1: global_version_exports.add(symbol.name)
                    if number in defined_versions:
                        exported_versions.add((soname, symbol.name, defined_versions[number]))
    return {'path': path, 'label': label, 'group': group, 'needed': needed,
            'soname': soname, 'exports': exports, 'required': required,
            'exported_versions': exported_versions, 'required_versions': required_versions,
            'has_version_table': versions is not None, 'global_version_exports': global_version_exports,
            'version_definitions': set(defined_versions.values())}


def version_satisfied(request, objects):
    _, symbol, version = request
    for item in objects:
        if any(name == symbol and name_version == version for _, name, name_version in item['exported_versions']):
            return True
        # Bionic check_symbol_version accepts unversioned libraries. If a
        # version table exists but the requested version is absent, its global
        # (index 1) symbols remain eligible. Do not accept another named version.
        if not item['has_version_table'] and symbol in item['exports']:
            return True
        if version not in item['version_definitions'] and symbol in item['global_version_exports']:
            return True
    return False


def audit(args):
    objects = {}
    providers = defaultdict(list)
    cached = {}
    if args.inventory_cache:
        with gzip.open(args.inventory_cache, 'rt') as stream:
            for item in json.load(stream): cached[(item['sha256'], Path(item['path']).name)] = item

    def read(path, label, group):
        if cached and not path.is_symlink() and path.is_file():
            with path.open('rb') as stream:
                if stream.read(4) != b'\x7fELF': return None
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            old = cached.get((digest, path.name))
            if old:
                item = dict(old, path=path, label=label, group=group)
                for key in ('exports', 'required', 'global_version_exports', 'version_definitions'):
                    item[key] = set(item[key])
                for key in ('exported_versions', 'required_versions'):
                    item[key] = {tuple(entry) for entry in item[key]}
                return item
        return read_elf(path, label, group)
    # Assembly overlays have precedence over unmodified donor files.
    trees = [(args.assembly / 'system/system/lib64', 'system/lib64', 'framework'),
             (args.assembly / 'system_ext/lib64', 'system_ext/lib64', 'framework'),
             (args.donor / 'system/system/lib64', 'system/lib64', 'framework'),
             (args.donor / 'system_ext/lib64', 'system_ext/lib64', 'framework'),
             (args.vendor / 'lib64', 'vendor/lib64', 'vendor')]
    for module in sorted(args.apex.iterdir()):
        if module.is_dir(): trees.append((module / 'lib64', 'apex/' + module.name + '/lib64', module.name))
    for tree, prefix, group in trees:
        for path in sorted(tree.rglob('*')):
            label = prefix + '/' + str(path.relative_to(tree))
            if label in objects:
                continue
            item = read(path, label, group)
            if item:
                objects[label] = item
                providers[item['soname']].append(item)
    roots = []
    for relative in args.extra_root:
        path = args.donor / relative
        if Path(relative).is_absolute() or '..' in Path(relative).parts:
            raise ValueError('Extra root must be relative to the donor tree')
        label = relative.removeprefix('system/') if relative.startswith('system/system/') else relative
        item = read(path, label, 'framework')
        if not item:
            raise ValueError('Extra root is not an arm64 ELF file: ' + str(path))
        objects[item['label']] = item
        roots.append(item)
    for name in ('surfaceflinger', 'app_process64', 'vold', 'servicemanager',
                 'hwservicemanager', 'audioserver', 'cameraserver', 'netd', 'installd', 'init', 'logd'):
        path = args.donor / 'system/system/bin' / name
        item = read(path, 'system/bin/' + name, 'framework')
        if item:
            objects[item['label']] = item
            roots.append(item)
    for path in sorted((args.vendor / 'bin/hw').glob('*')):
        item = read(path, 'vendor/bin/hw/' + path.name, 'vendor')
        if item:
            objects[item['label']] = item
            roots.append(item)
    roots.extend(item for item in objects.values() if item['label'].startswith('system_ext/lib64/vendor.samsung_slsi.telephony.'))
    for relative in ('bin/wificond', 'bin/gs_watchdogd', 'bin/bluetooth_gci',
                     'bin/hw/vendor.google.edgetpu_app_service@1.0-service'):
        path = args.assembly / 'system_ext' / relative
        item = read(path, 'system_ext/' + relative, 'framework')
        if item:
            objects[item['label']] = item
            roots.append(item)
    results = []
    for root in roots:
        queue, loaded, missing = deque([root]), {}, []
        while queue:
            item = queue.popleft()
            if item['label'] in loaded:
                continue
            loaded[item['label']] = item
            for name in item['needed']:
                candidates = providers.get(name, [])
                if not candidates:
                    missing.append({'requester': item['label'], 'needed': name})
                    continue
                # Resolve own-module private dependencies first. Vendor roots
                # prefer vendor variants. Otherwise prefer framework variants.
                def priority(candidate):
                    if candidate['group'] == item['group']: return 0
                    if root['group'] == 'vendor' and candidate['group'] == 'vendor': return 1
                    if candidate['group'] == 'framework': return 2
                    return 3
                queue.append(min(candidates, key=priority))
        available = set().union(*(item['exports'] for item in loaded.values()))
        available_versions = set().union(*(item['exported_versions'] for item in loaded.values()))
        unresolved = []
        for item in loaded.values():
            names = sorted(item['required'] - available)
            exact_missing = {request for request in item['required_versions']
                             if request not in available_versions}
            versioned = sorted(request for request in exact_missing
                               if not version_satisfied(request, loaded.values()))
            if names or versioned:
                unresolved.append({'object': item['label'], 'symbols': names,
                                   'versioned_symbols': versioned})
        results.append({'root': root['label'], 'closure_objects': len(loaded),
                        'missing_libraries': missing, 'unresolved_strong_symbols': unresolved,
                        'root_sha256': hashlib.sha256(root['path'].read_bytes()).hexdigest()})
        print(root['label'], 'missing libraries:', len(missing),
              'objects with unresolved symbols:', len(unresolved), flush=True)
    args.output.mkdir(parents=True, exist_ok=True)
    report = {'elf_objects': len(objects), 'roots': results,
              'trusted_local_inventory_cache': str(args.inventory_cache) if args.inventory_cache else None,
              'cached_payload_sha256_verified_before_reuse': bool(args.inventory_cache),
              'roots_without_coarse_errors': sum(not r['missing_libraries'] and not r['unresolved_strong_symbols'] for r in results),
              'namespace_validation_performed': False, 'symbol_versions_checked_in_flat_closure': True,
              'dlopen_paths_validated': False, 'runtime_compatibility_established': False,
              'device_modified': False, 'flashable_on_pixel': False,
              'duplicate_sonames': {name: [p['label'] for p in items] for name, items in providers.items() if len(items) > 1}}
    (args.output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    # Retain parsed evidence for namespace checks without reparsing every
    # dynamic symbol table. Payloads themselves remain in verified local trees.
    inventory = []
    for item in objects.values():
        record = {key: sorted(value) if isinstance(value, set) else str(value) if isinstance(value, Path) else value
                  for key, value in item.items()}
        record['sha256'] = hashlib.sha256(item['path'].read_bytes()).hexdigest()
        inventory.append(record)
    with gzip.open(args.output / 'elf-inventory.json.gz', 'wt') as output:
        json.dump(inventory, output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('donor', 'vendor', 'apex', 'assembly', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--inventory-cache', type=Path)
    parser.add_argument('--extra-root', action='append', default=[],
                        help='Additional donor-relative native library or executable to audit')
    audit(parser.parse_args())
