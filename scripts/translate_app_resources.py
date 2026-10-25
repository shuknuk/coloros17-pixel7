#!/usr/bin/env python3
"""Build English RRO sources from decoded resources using a local Argos model.

Only APK resources are input. No account data or network translation is used.
The generated text needs editorial review; formatting tokens are preserved.
"""
import argparse
from collections import Counter
import copy
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

CJK = re.compile(r'[\u3400-\u9fff]')
TOKENS = re.compile(r'%(?:\d+\$)?[-#+0,(<]*\d*(?:\.\d+)?(?:[tT][a-zA-Z]|[a-zA-Z%])|https?://[A-Za-z0-9._~:/?#\[\]@!$&\x27()*+,;=%-]+|</?(?:b|i|u|font|a|br|span|strong|em|div|p|h[1-6]|li|ul|ol|sup|sub|small|big|tt)(?:\s[^>]*)?/?>|\{\d+\}|%')
BRANDS = {'小布助手': 'Breeno', '小布': 'Breeno', '支付宝': 'Alipay', '微信': 'WeChat',
          '微博': 'Weibo', '小红书': 'RedNote', '抖音': 'Douyin', '淘宝': 'Taobao',
          '京东': 'JD.com', '百度': 'Baidu', '高德地图': 'Amap', '哔哩哔哩': 'Bilibili'}


def format_tokens(value):
    # Sentence punctuation following a plain-text link is not part of its URL.
    return [token.rstrip('.,);') if token.startswith(('https://', 'http://')) else token
            for token in TOKENS.findall(value)]


COMMON = {'确定': 'OK', '取消': 'Cancel', '下一步': 'Next', '上一步': 'Back', '完成': 'Done',
          '跳过': 'Skip', '返回': 'Back', '退出': 'Exit', '保存': 'Save', '删除': 'Delete',
          '重试': 'Retry', '关闭': 'Close', '开启': 'Enable', '打开': 'Open', '设置': 'Settings',
          '默认': 'Default', '暂无': 'None', '搜索': 'Search', '帮助': 'Help', '更多': 'More',
          '你好，很高兴认识你': 'Hi, nice to meet you', '希望小布怎么称呼你？': 'What should Breeno call you?',
          '你可以定义我的说话风格': 'Choose how I speak', '让我们认识一下': "Let's get to know each other",
          '我是全新小布': 'Meet the new Breeno', '更懂你的 AI 伙伴！': 'Your AI companion',
          '情绪倾向': 'Tone', '表达风格': 'Style', '回复长度': 'Reply length', 'Emoji 含量': 'Emoji use',
          '平和': 'Calm', '自然': 'Natural', '适中': 'Moderate', '我将用这样的风格对话：': 'Here is how I will respond:',
          '可以前往侧边栏顶部的“小布与我”再次修改': 'You can change this later in Breeno & Me at the top of the sidebar.',
          '我是小布，聊天、分析、想办法，都可以交给我💡。': "I'm Breeno. I can chat, analyse and help you find ideas 💡.",
          'yyyy年MM月dd日': 'yyyy-MM-dd', 'yyyy年M月d日': 'yyyy-MM-dd', 'MM月dd日': 'MMM d',
          'M月d日': 'MMM d', 'HH时mm分': 'HH:mm', 'HH点mm分': 'HH:mm'}


def unescape(value):
    if len(value) >= 2 and value[0] == value[-1] == '"':
        value = value[1:-1]
    value = re.sub(r'\\u([0-9a-fA-F]{4})', lambda m: chr(int(m[1], 16)), value)
    return re.sub(r'\\([ntr"\'\\@?#])', lambda m: {'n': '\n', 't': '\t', 'r': '\r'}.get(m[1], m[1]), value)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('decoded', 'model', 'cache', 'output'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--package', required=True)
    p.add_argument('--overlay-package', required=True)
    p.add_argument('--corrections', type=Path)
    args = p.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    corrections = dict(COMMON)
    if args.corrections:
        corrections.update(json.loads(args.corrections.read_text()))
    resources, english, excluded, chinese_keys = {}, {}, [], set()
    root = args.decoded / 'res'
    # Prefer default resources, but also collect Chinese-only locale additions.
    folders = [root / 'values', *sorted(d for d in root.glob('values*') if d.name != 'values')]
    for folder in folders:
        for path in folder.glob('*.xml'):
            for node in ET.parse(path).getroot():
                if node.tag not in ('string', 'plurals', 'string-array'):
                    continue
                key = (node.tag, node.get('name'))
                if not key[1] or node.get('translatable') == 'false':
                    continue
                if CJK.search(''.join(node.itertext())):
                    chinese_keys.add(key)
                if folder.name in ('values-en', 'values-en-rUS') and not CJK.search(''.join(node.itertext())):
                    english[key] = copy.deepcopy(node)
                if key not in resources or folder.name == 'values':
                    resources[key] = copy.deepcopy(node)
                elif CJK.search(''.join(node.itertext())) and not CJK.search(''.join(resources[key].itertext())):
                    # Keep an existing English default instead of translating
                    # its Chinese locale variant back to English.
                    english.setdefault(key, copy.deepcopy(resources[key]))
    selected = {}
    for key, node in resources.items():
        if key not in chinese_keys:
            continue
        raw = unescape(node.text or '') if node.tag == 'string' else ''
        if (re.search(r'(?:regex|regexp|(?:^|_)sql(?:_|$)|_where_clause$)', key[1], re.I)
                or re.fullmatch(r'%[^%]+%', raw)
                or raw.startswith(('https://', 'http://')) and not re.search(r'\s', raw)):
            excluded.append(key[1])
            continue
        selected[key] = english.get(key, node)
    cache = json.loads(args.cache.read_text()) if args.cache.exists() else {}
    segments = set()

    def parts(value):
        cursor = 0
        for m in TOKENS.finditer(value):
            yield value[cursor:m.start()], False
            yield m[0], True
            cursor = m.end()
        yield value[cursor:], False

    def split(value):
        # Bound model input without dropping long privacy/help paragraphs.
        return re.findall(r'[^。！？；\n]{1,140}[。！？；\n]?|[。！？；\n]', value)

    for node in selected.values():
        for leaf in node.iter():
            if leaf.tag in ('string', 'item') and leaf.text and CJK.search(leaf.text):
                value = unescape(leaf.text)
                if value in corrections:
                    continue
                for text, token in parts(value):
                    if not token:
                        segments.update(s for s in split(text) if CJK.search(s) and s not in cache and s not in corrections)
    if segments:
        import ctranslate2
        import sentencepiece
        sp = sentencepiece.SentencePieceProcessor(model_file=str(args.model / 'sentencepiece.model'))
        engine = ctranslate2.Translator(str(args.model / 'model'), device='cpu', compute_type='int8', intra_threads=4)
        ordered = sorted(segments)
        for offset in range(0, len(ordered), 64):
            batch = ordered[offset:offset + 64]
            normalized = []
            for text in batch:
                for before, after in BRANDS.items():
                    text = text.replace(before, after)
                normalized.append(text)
            results = engine.translate_batch([sp.encode(s, out_type=str) for s in normalized],
                beam_size=4, max_input_length=1024, max_decoding_length=1024)
            for source, result in zip(batch, results):
                translated = sp.decode(result.hypotheses[0]).replace('▁', ' ').strip()
                cache[source] = translated
            args.cache.parent.mkdir(parents=True, exist_ok=True)
            args.cache.write_text(json.dumps(cache, ensure_ascii=False, indent=2) + '\n')
            print(f'Translated {min(offset + 64, len(ordered))}/{len(ordered)} segments', flush=True)
    warnings, token_errors = [], []

    def translate(value, name, override=None):
        value = unescape(value)
        if override in corrections:
            result = corrections[override]
        elif value in corrections:
            result = corrections[value]
        else:
            def segment(s):
                result = corrections.get(s, cache.get(s, s))
                if CJK.search(s):
                    return re.match(r'^\s*', s)[0] + result.strip() + re.search(r'\s*$', s)[0]
                return result
            fragments = [(text if token else ''.join(segment(s) for s in split(text)), token)
                         for text, token in parts(value)]
            result, previous_url = '', False
            for fragment, token in fragments:
                is_url = token and fragment.startswith(('https://', 'http://'))
                if result and fragment and ((re.search(r'%[^%\s]*[a-zA-Z]$', result) and re.match(r'[A-Za-z]', fragment))
                        or (re.search(r'[A-Za-z]$', result) and re.match(r'%\d*\$?[a-zA-Z]', fragment))
                        or (is_url and not result[-1].isspace() and result[-1] not in '([<')
                        or (previous_url and fragment[0].isalnum())):
                    result += ' '
                result += fragment
                if fragment:
                    previous_url = is_url
        if Counter(format_tokens(value)) != Counter(format_tokens(result)):
            token_errors.append({'name': name, 'source': value, 'translation': result})
        if CJK.search(result):
            warnings.append({'name': name, 'text': result})
        return result

    out = ET.Element('resources')
    for (kind, name), original in sorted(selected.items()):
        node = copy.deepcopy(original)
        leaves = [leaf for leaf in node.iter() if leaf.tag in ('string', 'item')]
        for index, leaf in enumerate(leaves):
            if leaf.tag in ('string', 'item') and leaf.text:
                override = args.package + ':' + name
                if kind == 'string-array':
                    override += ':' + str(index)
                elif kind == 'plurals':
                    override += ':' + leaf.get('quantity', '')
                was_chinese = bool(CJK.search(leaf.text))
                value = translate(leaf.text, name, override) if was_chinese else unescape(leaf.text)
                if was_chinese and leaf.get('quantity') == 'one':
                    value = re.sub(r'\b(days|hours|minutes|seconds|weeks|months|years|items|times|messages|files|images|pages)\b', lambda m: m[0][:-1], value)
                leaf.text = value if re.fullmatch(r'@(?:[\w.]+:)?[\w]+/[\w.]+|@null|\?(?:[\w.]+:)?attr/[\w.]+', value) else json.dumps(value, ensure_ascii=False)
                formats = [t for t in TOKENS.findall(value) if t.startswith('%') and t != '%%']
                if leaf.tag == 'string' and ('%' in formats or (len(formats) > 1 and any('$' not in t for t in formats))):
                    # Some donor strings use custom placeholders such as %2$.
                    # formatted is a build-time flag; getString(id, args) keeps
                    # its normal runtime formatting. Tokens are checked above.
                    leaf.set('formatted', 'false')
        out.append(node)
    if token_errors:
        rejected = args.cache.with_name(args.package + '-rejected.json')
        rejected.write_text(json.dumps(token_errors, ensure_ascii=False, indent=2) + '\n')
        raise ValueError(f'{len(token_errors)} formatting mismatches; review {rejected}')
    args.output.mkdir(parents=True)
    # Include zh-CN for app screens which explicitly select Chinese resources.
    for qualifier in ('values', 'values-en', 'values-en-rUS', 'values-zh-rCN', 'values-zh-rTW'):
        folder = args.output / 'res' / qualifier
        folder.mkdir(parents=True)
        ET.indent(out)
        ET.ElementTree(out).write(folder / 'strings.xml', encoding='utf-8', xml_declaration=True)
    manifest = f'''<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="{args.overlay_package}">
    <uses-sdk android:minSdkVersion="37" android:targetSdkVersion="37" />
    <application android:hasCode="false" android:label="English app resources" />
    <overlay android:targetPackage="{args.package}" android:isStatic="true" android:priority="998" />
</manifest>
'''
    (args.output / 'AndroidManifest.xml').write_text(manifest)
    report = {'target_package': args.package, 'resource_bindings': len(selected),
              'local_model': 'Argos zh-en 1.9', 'reused_or_translated_locally': True,
              'format_tokens_preserved': True, 'residual_chinese': warnings,
              'excluded_technical_resources': excluded, 'editorial_review_complete': False,
              'runtime_verified': False}
    (args.output / 'translation-report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({k:v for k,v in report.items() if k != 'residual_chinese'}, indent=2))
    print('Residual Chinese strings:', len(warnings))


if __name__ == '__main__':
    main()
