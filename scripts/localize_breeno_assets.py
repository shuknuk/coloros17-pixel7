#!/usr/bin/env python3
"""Collect or render user-visible Breeno assets without changing command data."""
import argparse
import hashlib
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
import zipfile

CJK = re.compile('[\u3400-\u9fff]')
JSON_FILES = {
    'aichat_local_default_recommend.json', 'aichat_deep_exe_local_default_recommend.json',
    'aichat_seedling_card_default_config.json', 'new_recommend_local_default_recommend.json',
    'default_recommand_instructions.json', 'common_default_query.json', 'care_default_query.json',
    'mini_server_suggest_greet_card.json', 'large_server_suggest_greet_four2two_card.json',
    'information_table.json',
}
DISPLAY_KEYS = {'title', 'subTitle', 'labelText', 'guidText', 'welcomeText', 'query',
                'tips', 'scene_name', 'informationType', 'informationName',
                'informationCollectType', 'informationCollectPurpose', 'informationCollectScene'}


def key(text):
    return 'asset_' + hashlib.sha256(text.encode()).hexdigest()[:24]


def map_json(value, translate, display=False):
    if isinstance(value, dict):
        return {k: map_json(v, translate, k in DISPLAY_KEYS
                           or (k == 'text' and value.get('type') == 'text'))
                for k, v in value.items()}
    if isinstance(value, list):
        return [map_json(v, translate, display) for v in value]
    return translate(value) if display and isinstance(value, str) and CJK.search(value) else value


class VisibleHTML(HTMLParser):
    def __init__(self, translate):
        super().__init__(convert_charrefs=True)
        self.translate = translate
        self.output = []
        self.skip = []

    def tag(self):
        raw = self.get_starttag_text()
        def attribute(match):
            value = html.unescape(match[3])
            if CJK.search(value):
                value = html.escape(self.translate(value), quote=True)
                return match[1] + '=' + match[2] + value + match[2]
            return match[0]
        return re.sub(r'\b(title|alt|aria-label|placeholder)\s*=\s*(["\'])(.*?)\2',
                      attribute, raw, flags=re.S)

    def handle_starttag(self, tag, attrs):
        self.output.append(self.tag())
        if tag in ('script', 'style'):
            self.skip.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.output.append(self.tag())

    def handle_endtag(self, tag):
        self.output.append('</' + tag + '>')
        if self.skip and self.skip[-1] == tag:
            self.skip.pop()

    def handle_data(self, data):
        if self.skip:
            self.output.append(data)
        else:
            value = self.translate(data) if CJK.search(data) else data
            self.output.append(html.escape(value, quote=False))

    def handle_comment(self, data):
        self.output.append('<!--' + data + '-->')

    def handle_decl(self, decl):
        self.output.append('<!' + decl + '>')

    def handle_pi(self, data):
        self.output.append('<?' + data + '>')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode', choices=('collect', 'render'))
    p.add_argument('--apk', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--translations', type=Path)
    args = p.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    texts, files = {}, []
    translations = {}
    if args.mode == 'render':
        if not args.translations:
            raise ValueError('Rendered assets require checked translations')
        for node in ET.parse(args.translations).getroot():
            translations[node.get('name')] = json.loads(node.text)

    def translate(text):
        texts[key(text)] = text
        if args.mode == 'collect':
            return text
        if key(text) not in translations:
            raise ValueError('Missing asset translation: ' + key(text))
        value = translations[key(text)]
        if CJK.search(value):
            raise ValueError('Untranslated visible asset text: ' + key(text))
        return value

    with zipfile.ZipFile(args.apk) as apk:
        for name in apk.namelist():
            if not name.startswith('assets/'):
                continue
            if Path(name).is_absolute() or '..' in Path(name).parts or '\\' in name:
                raise ValueError('Unsafe APK asset path')
            is_html = name.endswith('.html')
            is_json = name.removeprefix('assets/') in JSON_FILES
            if not (is_html or is_json):
                continue
            raw = apk.read(name)
            source = raw.decode('utf-8-sig')
            if not CJK.search(source):
                continue
            if is_html:
                parser = VisibleHTML(translate)
                parser.feed(source)
                parser.close()
                result = ''.join(parser.output)
            else:
                result = json.dumps(map_json(json.loads(source), translate), ensure_ascii=False, indent=2) + '\n'
            files.append({'path': name, 'source_sha256': hashlib.sha256(raw).hexdigest()})
            if args.mode == 'render':
                destination = args.output / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                if is_html:
                    original = args.output / 'assets/pixel_original' / name.removeprefix('assets/')
                    original.parent.mkdir(parents=True, exist_ok=True)
                    original.write_bytes(raw)
                    link = '<nav><a href="file:///android_asset/pixel_original/' + name.removeprefix('assets/') + '">Original Chinese</a></nav>'
                    result, count = re.subn(r'(<body\b[^>]*>)', lambda m: m[1] + link, result, count=1, flags=re.I)
                    if not count:
                        result = link + result
                destination.write_text(result, encoding='utf-8')
    args.output.mkdir(parents=True, exist_ok=True)
    if args.mode == 'collect':
        values = args.output / 'res/values'
        values.mkdir(parents=True)
        root = ET.Element('resources')
        for name, value in sorted(texts.items()):
            ET.SubElement(root, 'string', name=name).text = json.dumps(value, ensure_ascii=False)
        ET.indent(root)
        ET.ElementTree(root).write(values / 'strings.xml', encoding='utf-8', xml_declaration=True)
    report = {'source_apk_sha256': hashlib.sha256(args.apk.read_bytes()).hexdigest(),
              'files': files, 'visible_text_nodes': len(texts), 'mode': args.mode,
              'command_dictionaries_modified': False, 'user_data_read': False,
              'scripts_and_styles_translated': False}
    (args.output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print('Collected' if args.mode == 'collect' else 'Rendered', len(files), 'files and', len(texts), 'visible text nodes')


if __name__ == '__main__':
    main()
