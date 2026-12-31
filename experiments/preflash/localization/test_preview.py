import unittest
import xml.etree.ElementTree as ET
from preview import SOURCE, PKG, EDITS, preview


class PreviewTests(unittest.TestCase):
    def test_only_reviewed_text_changes(self):
        before = ET.parse(SOURCE / "overlays" / PKG / "strings.xml").getroot()
        after = ET.fromstring(preview())
        changes = set()
        for old, new in zip(before.iter(), after.iter()):
            if old.text != new.text:
                name = old.attrib["name"]
                self.assertEqual(old.tag, "string")
                self.assertEqual(new.text, '"' + EDITS[name] + '"')
                changes.add(name)
                new.text = old.text
        self.assertEqual(changes, set(EDITS))
        self.assertEqual(ET.tostring(before), ET.tostring(after))


if __name__ == "__main__":
    unittest.main()
