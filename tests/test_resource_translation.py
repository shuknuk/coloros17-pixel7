import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/translate_app_resources.py'
spec = importlib.util.spec_from_file_location('resource_translation', SCRIPT)
translation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(translation)


class ResourceTranslationTest(unittest.TestCase):
    def run_translation(self, root, entries, corrections, locales=None):
        values = root / 'input/res/values'
        values.mkdir(parents=True)
        resources = ET.Element('resources')
        for name, text in entries.items():
            ET.SubElement(resources, 'string', name=name).text = text
        ET.ElementTree(resources).write(values / 'strings.xml', encoding='utf-8')
        if locales:
            folder = root / 'input/res/values-zh-rCN'
            folder.mkdir()
            extra = ET.Element('resources')
            for name, text in locales.items():
                ET.SubElement(extra, 'string', name=name).text = text
            ET.ElementTree(extra).write(folder / 'strings.xml', encoding='utf-8')
        override = root / 'corrections.json'
        override.write_text(json.dumps(corrections, ensure_ascii=False))
        argv = ['translate_app_resources', '--decoded', str(root / 'input'),
                '--model', str(root / 'unused-model'), '--cache', str(root / 'cache.json'),
                '--output', str(root / 'output'), '--package', 'example.app',
                '--overlay-package', 'example.english', '--corrections', str(override)]
        old = sys.argv
        try:
            sys.argv = argv
            with contextlib.redirect_stdout(io.StringIO()):
                translation.main()
        finally:
            sys.argv = old
        return ET.parse(root / 'output/res/values/strings.xml').getroot()

    def test_placeholders_unicode_and_literal_angle_brackets(self):
        with tempfile.TemporaryDirectory() as folder:
            out = self.run_translation(Path(folder),
                {'message': '中文 %1$s %2$d', 'unnamed': '<未命名>', 'error': '保存失败'},
                {'中文 %1$s %2$d': 'English %1$s %2$d', '<未命名>': '<Unnamed>',
                 '保存失败': "Can't save…"})
            actual = {node.get('name'): json.loads(node.text) for node in out}
            self.assertEqual(actual['message'], 'English %1$s %2$d')
            self.assertEqual(actual['unnamed'], '<Unnamed>')
            self.assertEqual(actual['error'], "Can't save…")

    def test_format_changes_are_rejected_before_overlay_is_written(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with self.assertRaisesRegex(ValueError, 'formatting mismatches'):
                self.run_translation(root, {'message': '中文 %s'}, {'中文 %s': 'English %d'})
            self.assertFalse((root / 'output').exists())
            self.assertTrue((root / 'example.app-rejected.json').exists())

    def test_existing_english_alias_stays_a_resource_reference(self):
        with tempfile.TemporaryDirectory() as folder:
            out = self.run_translation(Path(folder), {'alias': '@string/english'}, {},
                                       {'alias': '中文'})
            self.assertEqual(out.find('string').text, '@string/english')

    def test_custom_donor_placeholder_is_retained(self):
        with tempfile.TemporaryDirectory() as folder:
            out = self.run_translation(Path(folder), {'alarm': '中文 %1$s%2$'},
                                       {'中文 %1$s%2$': 'Alarm in %1$s%2$'})
            self.assertEqual(json.loads(out.find('string').text), 'Alarm in %1$s%2$')
            self.assertEqual(out.find('string').get('formatted'), 'false')

    def test_link_followed_by_chinese_is_not_swallowed_as_url_data(self):
        with tempfile.TemporaryDirectory() as folder:
            out = self.run_translation(Path(folder),
                {'privacy': '说明：https://example.org/policy，中文内容'},
                {'说明：https://example.org/policy，中文内容': 'Read https://example.org/policy, for details.'})
            self.assertEqual(json.loads(out.find('string').text),
                             'Read https://example.org/policy, for details.')

    def test_sql_search_patterns_are_not_translated(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            out = self.run_translation(root, {'bus_filter': '%公交%', 'title': '设置'}, {})
            self.assertEqual([node.get('name') for node in out], ['title'])
            report = json.loads((root / 'output/translation-report.json').read_text())
            self.assertIn('bus_filter', report['excluded_technical_resources'])


if __name__ == '__main__':
    unittest.main()
