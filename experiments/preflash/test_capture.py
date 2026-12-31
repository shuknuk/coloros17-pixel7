from pathlib import Path
import tempfile
import unittest
from capture import capture


class CaptureTest(unittest.TestCase):
    def test_fake_adb(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake = root / "fake"
            fake.write_text("""#!/bin/sh
test "$1" = -s && test "$2" = 2A181FDH200BDU || exit 2
shift 2
case "$*" in
  "shell getprop ro.product.device") echo panther ;;
  "shell pm list packages") echo package:com.oplus.wallpapers ;;
  "shell date +%s.%N") echo 1.1 ;;
  "shell dumpsys window"|"shell dumpsys display"|"shell dumpsys SurfaceFlinger"|"shell dumpsys dreams"|"shell dumpsys power") echo snapshot ;;
  "logcat -v epoch -T 1 "*) echo event; exec sleep 30 ;;
  *) exit 3 ;;
esac
""")
            fake.chmod(0o700)
            out = capture(fake, root, lambda _: None)
            self.assertEqual(len(list(out.glob("*-*.txt"))), 30)
            self.assertEqual((out / "events.log").read_text().strip(), "event")
            fake.write_text("#!/bin/sh\necho other\n")
            with self.assertRaises(RuntimeError):
                capture(fake, root, lambda _: None)


if __name__ == "__main__":
    unittest.main()
