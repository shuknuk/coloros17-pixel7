import unittest
from tile_trial import ACTION, BASE, NAME, ET, render


class TileTrial(unittest.TestCase):
    def test_scope(self):
        source = BASE.read_bytes()
        before = ET.fromstring(source)
        after = ET.fromstring(render(source))
        for tag in ("uses-permission", "application", "application/activity"):
            self.assertEqual([x.attrib for x in before.findall(tag)],
                             [x.attrib for x in after.findall(tag)])
        self.assertEqual([x.get(NAME) for x in after.iter("action")],
                         ["android.intent.action.MAIN", ACTION])
        self.assertIn("android.intent.category.LAUNCHER", [x.get(NAME) for x in after.iter("category")])
        self.assertEqual(len(after.findall("application/activity/meta-data")), 2)
        with self.assertRaises(ValueError):
            render(render(source))
        with self.assertRaises(ValueError):
            render(source.replace(b".MainActivity", b".Changed"))


if __name__ == "__main__":
    unittest.main()
