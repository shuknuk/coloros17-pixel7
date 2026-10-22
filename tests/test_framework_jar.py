import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from finalize_framework_jar import canonical_smali


class SmaliComparisonTests(unittest.TestCase):
    def test_label_renaming_keeps_branch_graph(self):
        source = '.method public f()V\n    goto :end\n    :start\n    return-void\n    :end\n    goto :start\n.end method'
        renamed = source.replace(':end', ':cond_7').replace(':start', ':cond_8')
        self.assertEqual(canonical_smali(source), canonical_smali(renamed))
        changed = renamed.replace('goto :cond_7', 'goto :cond_8')
        self.assertNotEqual(canonical_smali(source), canonical_smali(changed))

    def test_label_text_in_string_is_preserved(self):
        source = '.method public f()V\n    const-string v0, ":end"\n    :end\n    return-void\n.end method'
        renamed = source.replace('    :end', '    :cond_0')
        self.assertEqual(canonical_smali(source), canonical_smali(renamed))
        self.assertNotEqual(canonical_smali(source), canonical_smali(source.replace('":end"', '":other"')))

    def test_default_static_values(self):
        source = '.field private static object:Lfoo; = null\n.field private static count:J = 0x0L'
        omitted = '.field private static object:Lfoo;\n.field private static count:J'
        self.assertEqual(canonical_smali(source), canonical_smali(omitted))

    def test_byte_defaults_preserve_nonzero_values(self):
        omitted = '.field private static value:B'
        self.assertEqual(canonical_smali(omitted),
                         canonical_smali(omitted + ' = 0x0t'))
        self.assertNotEqual(canonical_smali(omitted),
                            canonical_smali(omitted + ' = 0x1t'))
