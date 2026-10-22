import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_namespaces import namespace_accessible


class NamespaceAccessTests(unittest.TestCase):
    def test_search_paths_only_allow_direct_children(self):
        self.assertTrue(namespace_accessible('/system/lib64/libc.so', ['/system/lib64'], []))
        self.assertFalse(namespace_accessible('/system/lib64/private/libc.so', ['/system/lib64'], []))
        self.assertTrue(namespace_accessible('/lib.so', ['/'], []))

    def test_permitted_paths_allow_descendants_but_not_siblings(self):
        permitted = ['/system/lib64/hw']
        self.assertTrue(namespace_accessible('/system/lib64/hw/debug/libc.so', [], permitted))
        self.assertFalse(namespace_accessible('/system/lib64/hw-other/libc.so', [], permitted))
        self.assertFalse(namespace_accessible('/system/lib64/hw/../private/libc.so', [], permitted))

    def test_unrestricted_namespace(self):
        self.assertTrue(namespace_accessible('/any/libc.so', [], [], isolated=False))
