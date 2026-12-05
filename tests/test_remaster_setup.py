import json,tempfile,time,unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from PIL import Image
import creative_ai as ai
from ftt.materials.texture_import import encode_dds
from texture_remaster import Settings

class SetupTests(unittest.TestCase):
    def test_local_checkpoint_reuses_prepared_family(self):
        with tempfile.TemporaryDirectory() as t,patch.object(ai,'ROOT',Path(t)):
            backend=ai.BACKENDS[0];py=ai.python_for(backend);py.parent.mkdir(parents=True);py.touch();(ai.runtime(backend)/'ready.json').write_text('{}')
            a=Path(t)/'first.safetensors';b=Path(t)/'second.safetensors';a.touch();b.touch()
            ai.model_marker(backend,str(a),'SDXL').write_text(json.dumps({'model':str(a),'backend':backend}))
            self.assertFalse(ai.ready(backend,str(b),'SDXL'));self.assertTrue(ai.reusable_local(backend,str(b),'SDXL'))
            self.assertFalse(ai.reusable_local(backend,str(b),'SD 1.5'));self.assertFalse(ai.reusable_local(backend,str(b),'FLUX.1 dev'))
            def run(args,cancel,progress,offline):
                self.assertTrue(offline);cfg=json.loads(Path(args[-1]).read_text());self.assertEqual(cfg['model'],str(b))
                Image.new('RGB',(16,16),'blue').save(args[-2]);return 'done'
            with patch.object(ai,'run',side_effect=run):
                result=ai.generate(Image.new('RGB',(16,16),'red'),Settings(creative_model=str(b),creative_family='SDXL'))
            self.assertEqual(result.getpixel((0,0)),(0,0,255));self.assertTrue(ai.ready(backend,str(b),'SDXL'))
            b.unlink();self.assertFalse(ai.reusable_local(backend,str(b),'SDXL'))

    def test_preview_setup_continues_and_cancel_does_not(self):
        import tkinter as tk
        from texture_remaster_ui import RemasterDialog
        try:root=tk.Tk()
        except tk.TclError:self.skipTest('No display')
        root.withdraw()
        try:
            with tempfile.TemporaryDirectory() as t,ThreadPoolExecutor(1) as pool,patch('texture_remaster_ui.settings_path',return_value=Path(t)/'prefs.json'),patch('texture_remaster_ui.reusable_local',return_value=False),patch('texture_remaster_ui.setup_reason',return_value='Selected model needs preparation.'):
                installed=[False];results=[];raw=encode_dds(Image.new('RGBA',(32,32),'red'))
                def install(*args):installed[0]=True;return 'ready'
                with patch('texture_remaster_ui.ready',side_effect=lambda *_:installed[0]),patch('texture_remaster_ui.install',side_effect=install) as installer,patch('texture_remaster_ui.messagebox.askyesno',return_value=False) as confirm,patch('creative_ai.generate',return_value=Image.new('RGB',(32,32),'blue')) as gen:
                    d=RemasterDialog(root,raw,results.append,pool);d.mode.set('Creative Remaster');d.changed()
                    self.assertTrue(d.preview_btn.instate(['!disabled']));self.assertTrue(d.apply_btn.instate(['!disabled']));self.assertIn('needs preparation',d.status.get());self.assertIn('Prepare',d.preview_btn.cget('text'))
                    d.preview_btn.invoke();confirm.assert_called_once();installer.assert_not_called();self.assertIsNone(d.job);self.assertEqual(results,[])
                    confirm.return_value=True;d.preview_btn.invoke();deadline=time.monotonic()+5
                    while d.job and time.monotonic()<deadline:root.update();time.sleep(.02)
                    self.assertIsNone(d.job);installer.assert_called_once();gen.assert_called_once();self.assertEqual(results,[]);self.assertIsNotNone(d.preview_settings)
                    d.apply_btn.invoke();deadline=time.monotonic()+5
                    while d.winfo_exists() and time.monotonic()<deadline:root.update();time.sleep(.02)
                    self.assertEqual(len(results),1);gen.assert_called_once()
        finally:root.destroy()
