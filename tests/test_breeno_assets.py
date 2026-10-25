import importlib.util
from pathlib import Path
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/localize_breeno_assets.py'
spec = importlib.util.spec_from_file_location('breeno_assets', SCRIPT)
assets = importlib.util.module_from_spec(spec)
spec.loader.exec_module(assets)


class BreenoAssetsTest(unittest.TestCase):
    def test_html_only_changes_visible_text_and_accessibility_labels(self):
        source = '<html><style>.中文{color:red}</style><body><a href="https://example.org/中文" title="中文">中文</a><script>run("中文")</script></body></html>'
        parser = assets.VisibleHTML(lambda text: text.replace('中文', 'English'))
        parser.feed(source)
        result = ''.join(parser.output)
        self.assertIn('<style>.中文{color:red}</style>', result)
        self.assertIn('<script>run("中文")</script>', result)
        self.assertIn('href="https://example.org/中文"', result)
        self.assertIn('title="English">English</a>', result)

    def test_json_keeps_routing_fields_and_identifiers(self):
        source = {'title': '中文', 'query': '中文', 'instruction': '中文', 'content': '中文',
                  'url': 'https://example.org/中文', 'scene_id': 42, 'tips': ['中文']}
        actual = assets.map_json(source, lambda text: 'English')
        self.assertEqual(actual['title'], 'English')
        self.assertEqual(actual['query'], 'English')
        self.assertEqual(actual['tips'], ['English'])
        for name in ('instruction', 'content', 'url', 'scene_id'):
            self.assertEqual(actual[name], source[name])

    def test_translated_html_text_cannot_introduce_tags(self):
        parser = assets.VisibleHTML(lambda text: '<script>bad()</script>')
        parser.feed('<p>中文</p>')
        self.assertEqual(''.join(parser.output), '<p>&lt;script&gt;bad()&lt;/script&gt;</p>')

    def test_card_labels_translate_without_changing_action_payloads(self):
        source = {'type': 'constraint', 'child': [
            {'type': 'text', 'text': '中文'},
            {'type': 'cp', 'text': '中文', 'params': {'text': '中文'}}]}
        result = assets.map_json(source, lambda text: 'English')
        self.assertEqual(result['child'][0]['text'], 'English')
        self.assertEqual(result['child'][1], source['child'][1])


if __name__ == '__main__':
    unittest.main()
