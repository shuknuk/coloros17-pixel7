import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from patch_pixel_audio_bt import patch as patch_audio_bt  # noqa: E402


class PixelFixesTests(unittest.TestCase):
    def test_optional_preloads_keeps_quick_app_and_breeno(self):
        preloads = json.loads((ROOT / 'rom/optional-preloads.json').read_text())
        self.assertIsInstance(preloads, list)
        self.assertGreaterEqual(len(preloads), 40)
        for item in preloads:
            self.assertFalse(Path(item).is_absolute())
            self.assertNotIn('..', Path(item).parts)
        self.assertNotIn('my_stock/app/Instant', preloads)
        self.assertNotIn('my_stock/app/InstantService', preloads)
        self.assertNotIn('my_stock/app/AIMemory', preloads)
        self.assertNotIn('my_stock/app/ColorDirectService', preloads)

    def test_capsule_and_framework_overlays_valid(self):
        cap_manifest = ET.parse(ROOT / 'rom/overlays/capsule/AndroidManifest.xml').getroot()
        overlay = cap_manifest.find('overlay')
        self.assertIsNotNone(overlay)
        self.assertEqual(
            overlay.get('{http://schemas.android.com/apk/res/android}targetPackage'),
            'com.oplus.systemui.plugins',
        )
        cap_dimens = ET.parse(ROOT / 'rom/overlays/capsule/res/values/dimens.xml').getroot()
        vals = {n.get('name'): n.text for n in cap_dimens.findall('dimen')}
        self.assertEqual(vals['capsule_height'], '32.0dip')

        fw_cfg = ET.parse(ROOT / 'rom/overlays/framework/res/values/config.xml').getroot()
        strings = {n.get('name'): n.text for n in fw_cfg.findall('string')}
        self.assertEqual(strings['config_dozeTapSensorType'], 'com.google.sensor.single_touch')
        self.assertEqual(strings['config_quickPickupSensorType'], 'com.google.sensor.quick_pickup')

    def test_tweaks_manifest_and_privapp_permissions(self):
        manifest = ET.parse(ROOT / 'rom/tweaks/AndroidManifest.xml').getroot()
        self.assertEqual(manifest.get('package'), 'dev.coloros.panther.tweaks')
        priv = ET.parse(ROOT / 'rom/tweaks/privapp-permissions-pixeltweaks.xml').getroot()
        perms = priv.find("privapp-permissions[@package='dev.coloros.panther.tweaks']")
        self.assertIsNotNone(perms)
        self.assertEqual(
            [p.get('name') for p in perms.findall('permission')],
            ['android.permission.WRITE_SECURE_SETTINGS'],
        )

    def test_patch_pixel_audio_bt(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            tree = tmp_path / 'tree'
            (tree / 'system/system/etc').mkdir(parents=True)
            (tree / 'product/my_product/etc/permissions').mkdir(parents=True)
            (tree / 'system/system/etc/audio_effects.xml').write_text('<audio_effects_conf/>')
            (tree / 'product/my_product/etc/permissions/audiox.xml').write_text(
                '<oplus-config><oplus-feature name="oplus.software.audio.audiox_support"/></oplus-config>'
            )
            (tree / 'product/my_product/build.prop').write_text(
                'ro.oplus.audio.effect.type=audiox_merge\n'
                'ro.audio.spatializer_type=oplus\n'
                'persist.bluetooth.a2dp_aac_abr.enable=true\n'
                'ro.build.display.id=keep_me\n'
            )
            pixel_effects = tmp_path / 'pixel_audio_effects.xml'
            pixel_effects.write_text('<audio_effects_conf version="2.0"/>')
            out = tmp_path / 'out'
            patch_audio_bt(SimpleNamespace(tree=tree, pixel_effects=pixel_effects, output=out))

            self.assertEqual((tree / 'system/system/etc/audio_effects.xml').read_text(), '<audio_effects_conf version="2.0"/>')
            self.assertNotIn('audiox_support', (tree / 'product/my_product/etc/permissions/audiox.xml').read_text())
            prop = (tree / 'product/my_product/build.prop').read_text()
            self.assertNotIn('audiox_merge', prop)
            self.assertNotIn('spatializer_type', prop)
            self.assertIn('persist.bluetooth.a2dp_offload.disabled=true', prop)
            self.assertIn('ro.build.display.id=keep_me', prop)
            report = json.loads((out / 'report.json').read_text())
            self.assertTrue(report['a2dp_offload_disabled'])


if __name__ == '__main__':
    unittest.main()
