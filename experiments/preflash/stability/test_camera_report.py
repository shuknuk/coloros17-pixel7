import unittest
from camera_report import summarize


class CameraReportTest(unittest.TestCase):
    def test_interleaving_and_pid_reuse(self):
        def line(pid, message, tag='AndroidRuntime'):
            return f'01-01 00:00:00.123 {pid} 99 E {tag}: {message}'
        result = summarize([
            line(8, 'Start proc 37:com.oplus.camera/u0a2 for content provider', 'ActivityManager'),
            line(37, 'FATAL EXCEPTION: main'),
            line(31, 'FATAL EXCEPTION: main'),
            line(37, 'Process: com.oplus.camera, PID: 37'),
            line(31, 'Process: com.oplus.camera.extra, PID: 31'),
            line(31, 'java.lang.IllegalArgumentException'),
            line(37, 'Caused by: java.lang.NullPointerException: private contents'),
            line(37, '    at gb.x0.p(FeatureManager.java:123)'),
            line(37, 'FATAL EXCEPTION: main'),
            line(37, 'Process: other, PID: 37'),
            line(37, 'java.lang.RuntimeException'),
        ])
        self.assertEqual(result, {
            'OEM Camera Java fatal blocks': 1, 'process starts': 1,
            'exception chain: java.lang.NullPointerException': 1,
            'frame: gb.x0.p(FeatureManager.java:123)': 1,
        })

    def test_warning_is_not_a_crash(self):
        self.assertFalse(summarize(['01-01 00:00:00.123 37 99 E FeatureManager: mTempFeatureMap is null!!']))


if __name__ == '__main__':
    unittest.main()
