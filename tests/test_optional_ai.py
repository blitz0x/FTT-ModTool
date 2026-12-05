import tempfile, unittest, time
from pathlib import Path
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
import optional_ai as ai

class OptionalAITests(unittest.TestCase):
    def test_unknown_hardware_is_not_unsupported(self):
        with tempfile.TemporaryDirectory() as t,patch.object(ai,'_command',return_value=None):
            report=ai.hardware_report(Path(t)/'settings.json')
        self.assertIn('not verified',report);self.assertIn('not proof',report);self.assertIn('no inference',report)
    def test_report_detected_devices_and_disk(self):
        with tempfile.TemporaryDirectory() as t,patch.object(ai,'_command',side_effect=['RTX test, 32000, 555, 12.0','deviceName = Test GPU\ndeviceType = GPU']):
            report=ai.hardware_report(Path(t)/'settings.json')
        self.assertIn('RTX test',report);self.assertIn('Test GPU',report);self.assertIn('Free space',report)
    def test_no_download_for_discovery(self):
        with tempfile.TemporaryDirectory() as t,patch.object(ai,'verify_engine',side_effect=ValueError()),patch.object(ai,'runtime_ready',return_value=False),patch.object(ai,'ready',return_value=False),patch.object(ai,'reusable_local',return_value=False),patch('urllib.request.urlopen',side_effect=AssertionError('network prohibited')):
            self.assertIn('Conventional upscale is available',ai.installation_report(Path(t)/'prefs.json'))
    def test_standard_ui_and_optional_sections(self):
        import tkinter as tk
        from texture_remaster_ui import RemasterDialog
        from optional_ai_ui import open_optional_ai
        from ftt.materials.texture_import import encode_dds
        try:root=tk.Tk()
        except tk.TclError:self.skipTest('No display')
        root.withdraw()
        try:
            with tempfile.TemporaryDirectory() as t,ThreadPoolExecutor(1) as pool,patch('texture_remaster_ui.install',side_effect=AssertionError('unexpected install')),patch('texture_remaster_ui.install_engine',side_effect=AssertionError('unexpected install')):
                path=Path(t)/'prefs.json';raw=encode_dds(Image.new('RGBA',(16,16),'red'))
                dialog=RemasterDialog(root,raw,lambda _:None,pool,preferences_path=path)
                self.assertFalse(dialog.creative_options.winfo_manager());self.assertFalse(dialog.upscale_options.winfo_manager())
                dialog.mode.set('Creative Remaster');dialog.changed();self.assertEqual(dialog.creative_options.winfo_manager(),'pack')
                dialog.mode.set('Standard Upscale');dialog.method.set('AI — Real-ESRGAN');dialog.changed();self.assertFalse(dialog.creative_options.winfo_manager());self.assertEqual(dialog.upscale_options.winfo_manager(),'pack')
                dialog.method.set('Conventional');dialog.changed();self.assertFalse(dialog.upscale_options.winfo_manager())
                with patch('optional_ai_ui.hardware_report',return_value='Test report; no inference'):
                    window=open_optional_ai(dialog,path);window.scan();deadline=time.monotonic()+3
                    while window.timer is not None and time.monotonic()<deadline:root.update();time.sleep(.02)
                    self.assertIn('Test report',window.report.get('1.0','end'));window.destroy()
                dialog.close()
        finally:root.destroy()
