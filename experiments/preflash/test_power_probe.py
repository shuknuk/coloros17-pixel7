import tempfile
import unittest
from pathlib import Path
from power_probe import snapshot, compare, QUERIES


class ProbeTest(unittest.TestCase):
    def test_queries(self):
        def fake(cmd):
            if cmd == "getprop ro.product.device":
                return "panther"
            if cmd == "pm list packages com.oplus.battery":
                return "package:com.oplus.battery"
            self.assertTrue(cmd.startswith(("settings get ", "dumpsys ", "service list",
                                            "cat /proc/", "logcat -d ")))
            self.assertFalse(set(cmd.split()) & {"put", "reset", "--reset", "-c", "--enable"})
            return "ok"
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(snapshot(Path(tmp) / "before", fake).keys(), QUERIES.keys())
            with self.assertRaises(RuntimeError):
                snapshot(Path(tmp) / "wrong", lambda _: "other")

    def test_advisories(self):
        first = {"boot": "a", "aod": "1"}
        self.assertFalse(compare(first, first))
        other = dict(first, boot="b", lift="1", wake="null", power="CameraActuatorPowerMode",
                     services="vendor.google.wireless_charger.IWirelessCharger/default")
        self.assertEqual(len(compare(first, other)), 4)
        self.assertEqual(len(compare(first, dict(first, lift="1"))), 0)


if __name__ == "__main__":
    unittest.main()
