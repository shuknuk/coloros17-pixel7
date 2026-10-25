import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('caption_map', Path(__file__).resolve().parents[1] / 'scripts/build_breeno_caption_map.py')
module = importlib.util.module_from_spec(spec)
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
spec.loader.exec_module(module)


class CaptionMapTest(unittest.TestCase):
    def test_ambiguous_formatted_and_technical_strings_are_excluded(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            original = root / 'original.xml'; translated = root / 'english.xml'
            original.write_text('<resources><string name="a">中文</string><string name="b">中文</string><string name="c">你好 %s</string><string name="d">https://example.org/中文</string><string name="e">标题</string></resources>')
            translated.write_text('<resources>' + ''.join('<string name="' + k + '">' + json.dumps(v) + '</string>' for k, v in [('a', 'First'), ('b', 'Second'), ('c', 'Hello %s'), ('d', 'https://example.org/en'), ('e', 'Title')]) + '</resources>')
            result = module.build(original, translated)
            self.assertNotIn('中文', result)
            self.assertNotIn('你好 %s', result)
            self.assertNotIn('https://example.org/中文', result)
            self.assertEqual(result['标题'], 'Title')


if __name__ == '__main__':
    unittest.main()
