#!/usr/bin/env python3
"""Build an exact-match glossary for Breeno's named UI captions only."""
import argparse
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from translate_app_resources import unescape, format_tokens


def build(original, translated):
    english = {node.get('name'): json.loads(node.text) for node in ET.parse(translated).getroot()
               if node.tag == 'string' and node.text}
    candidates = {}
    for node in ET.parse(original).getroot():
        if node.tag != 'string' or node.get('name') not in english:
            continue
        source = unescape(''.join(node.itertext()))
        target = english[node.get('name')]
        if (not re.search('[\u3400-\u9fff]', source) or len(source) > 2048
                or format_tokens(source) or '<' in source or 'http' in source
                or re.search('[\u3400-\u9fff]', target) or target.startswith('@')):
            continue
        candidates.setdefault(source, set()).add(target)
    result = {source: next(iter(values)) for source, values in candidates.items() if len(values) == 1}
    # Canned home-screen greetings from the donor service; no personal names/history.
    result.update({'你好呀，': 'Hello,', '周末深夜，随便聊聊💬': "Up late this weekend? Let's chat 💬"})
    return dict(sorted(result.items()))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('original', 'translated', 'output'):
        p.add_argument('--' + name, type=Path, required=True)
    args = p.parse_args()
    result = build(args.original, args.translated)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print('Caption entries:', len(result))


if __name__ == '__main__':
    main()
