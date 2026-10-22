#!/usr/bin/env python3
"""Model native dependency accessibility using a captured linker config.

This is a static model of observed namespaces, not candidate-generated linker
configuration or runtime execution. Symbol checks are a separate audit.
"""
import argparse
from collections import deque
import gzip
import hashlib
import json
from pathlib import Path
import posixpath
import re


def parse_config(text):
    sections, current = {}, None
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith('#'): continue
        if line.startswith('['):
            current = sections.setdefault(line.strip('[]'), {})
            continue
        if current is None: continue
        match = re.match(r'([^\s=]+)\s*(\+?=)\s*(.*)', line)
        if not match: continue
        name, operator, value = match.groups()
        separator = ',' if name.endswith('.links') else ':'
        current[name] = (current.get(name, '') + separator + value).strip(separator) if operator == '+=' else value
    return sections


def namespace_accessible(candidate, search, permitted, isolated=True):
    if not isolated:
        return True
    candidate = posixpath.normpath(candidate)
    return (any(posixpath.dirname(candidate) == posixpath.normpath(p) for p in search if p)
            or any(candidate.startswith(p.rstrip('/') + '/') for p in permitted if p))


def main(args):
    with gzip.open(args.inventory, 'rt') as stream:
        inventory = json.load(stream)
    objects = {'/' + item['label']: item for item in inventory}
    aliases = {}
    alias_trees = [(args.donor / 'system/system/lib64', '/system/lib64'),
                         (args.donor / 'system_ext/lib64', '/system_ext/lib64'),
                         (args.vendor / 'lib64', '/vendor/lib64')]
    alias_trees.extend((module / 'lib64', '/apex/' + module.name + '/lib64')
                       for module in args.apex.iterdir() if module.is_dir())
    for tree, prefix in alias_trees:
        for path in tree.rglob('*'):
            if path.is_symlink():
                key = prefix + '/' + str(path.relative_to(tree))
                target = path.readlink().as_posix()
                aliases[key] = posixpath.normpath(target if target.startswith('/') else posixpath.dirname(key) + '/' + target)

    def canonical(path):
        for _ in range(20):
            changed = False
            for prefix in sorted(aliases, key=len, reverse=True):
                if path == prefix or path.startswith(prefix + '/'):
                    path = aliases[prefix] + path[len(prefix):]
                    changed = True
                    break
            if not changed: return path
        raise ValueError('Firmware symlink loop: ' + path)

    sections = parse_config(args.config.read_text())

    def resolve(section, namespace, name, linked=True):
        config = sections[section]
        prefix = 'namespace.' + namespace + '.'
        search = config.get(prefix + 'search.paths', '').replace('${LIB}', 'lib64').split(':')
        permitted = config.get(prefix + 'permitted.paths', '').replace('${LIB}', 'lib64').split(':')
        isolated = config.get(prefix + 'isolated') == 'true'
        for directory in search:
            if not directory: continue
            candidate = canonical(directory.rstrip('/') + '/' + name)
            if candidate not in objects: continue
            accessible = namespace_accessible(candidate, search, permitted, isolated)
            if accessible: return objects[candidate], namespace
        if linked:
            for target in config.get(prefix + 'links', '').split(','):
                if not target: continue
                link = prefix + 'link.' + target + '.'
                allowed = config.get(link + 'shared_libs', '').split(':')
                if name in allowed or config.get(link + 'allow_all_shared_libs') == 'true':
                    found = resolve(section, target, name, linked=False)
                    if found: return found
        return None

    audit = json.loads(args.native_report.read_text())
    results = []
    for entry in audit['roots']:
        root = objects['/' + entry['root']]
        section = 'vendor' if root['label'].startswith('vendor/') else 'system'
        queue, loaded, missing = deque([(root, 'default')]), set(), []
        while queue:
            item, namespace = queue.popleft()
            key = (namespace, item['label'])
            if key in loaded: continue
            loaded.add(key)
            for needed in item['needed']:
                found = resolve(section, namespace, needed)
                if not found:
                    missing.append({'requester': item['label'], 'namespace': namespace, 'needed': needed})
                else: queue.append(found)
        results.append({'root': entry['root'], 'section': section, 'loaded_objects': len(loaded),
                        'inaccessible_dependencies': missing})
        print(entry['root'], 'inaccessible dependencies:', len(missing), flush=True)
    args.output.mkdir(parents=True, exist_ok=True)
    report = {'model': 'Captured namespace search paths and direct namespace links',
              'config_path': str(args.config),
              'config_sha256': hashlib.sha256(args.config.read_bytes()).hexdigest(),
              'candidate_generated_config_checked': False, 'runtime_checked': False,
              'runpath_and_dlopen_checked': False, 'device_modified': False,
              'roots': results, 'roots_without_model_errors': sum(not r['inaccessible_dependencies'] for r in results)}
    (args.output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('inventory', 'native-report', 'config', 'donor', 'vendor', 'apex', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    main(parser.parse_args())
