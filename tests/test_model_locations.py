import io, json, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
import creative_ai as creative
import ai_upscale as upscale
from texture_remaster import Settings,remaster
from ftt.materials.texture_import import encode_dds

class ModelLocations(unittest.TestCase):
    def test_custom_checkpoint_reuses_runtime(self):
        with tempfile.TemporaryDirectory() as folder,patch.object(creative,'ROOT',Path(folder)),patch('creative_ai.shutil.disk_usage',return_value=SimpleNamespace(free=30*1024**3)),patch('creative_ai.run') as run:
            root=Path(folder);model=root/'custom.safetensors';model.write_bytes(b'weights');second=root/'second.safetensors';second.touch();backend=creative.BACKENDS[2]
            def fake(args,*_):
                if 'venv' in args:
                    py=creative.python_for(backend);py.parent.mkdir(parents=True);py.touch()
            run.side_effect=fake
            creative.install(backend,model_path=str(model));self.assertTrue(creative.ready(backend,str(model)));self.assertFalse(creative.ready(backend));self.assertFalse(creative.ready(backend,str(second)))
            self.assertEqual(run.call_count,4);self.assertEqual(run.call_args.args[0][-3:],['prepare',str(model),backend]);self.assertEqual(model.read_bytes(),b'weights')
            run.reset_mock();creative.install(backend,model_path=str(second));self.assertEqual(run.call_count,1);self.assertTrue(creative.ready(backend,str(second)))
            model.unlink();self.assertFalse(creative.ready(backend,str(model)))
    def test_legacy_default_ready(self):
        with tempfile.TemporaryDirectory() as folder,patch.object(creative,'ROOT',Path(folder)):
            backend=creative.BACKENDS[0];p=creative.python_for(backend);p.parent.mkdir(parents=True);p.touch();(creative.runtime(backend)/'ready.json').write_text(json.dumps({'model':creative.MODEL}))
            self.assertTrue(creative.ready(backend))
    def test_custom_upscale_pair_and_install(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);param=root/'my model.param';weights=param.with_suffix('.bin');param.write_bytes(b'params');weights.write_bytes(b'weights');exe=root/'installed'/'realesrgan-ncnn-vulkan.exe'
            data=io.BytesIO()
            with zipfile.ZipFile(data,'w') as z:
                z.writestr('package/'+exe.name,b'exe');z.writestr('package/models/'+upscale.MODEL+'.param',b'default');z.writestr('package/models/'+upscale.MODEL+'.bin',b'default')
            with patch.object(upscale,'managed_engine',return_value=exe),patch.object(upscale.sys,'platform','win32'),patch('ai_upscale.urllib.request.urlopen',return_value=io.BytesIO(data.getvalue())) as download:
                self.assertEqual(upscale.install_engine(str(param)),str(exe));self.assertFalse((exe.parent/'models').exists());self.assertEqual(download.call_count,1)
                self.assertEqual(upscale.install_engine(str(param)),str(exe));self.assertEqual(download.call_count,1)
            self.assertEqual(upscale.verify_engine(exe,str(weights)),exe);self.assertEqual(weights.read_bytes(),b'weights')
            raw=encode_dds(Image.new('RGBA',(16,16),'red'))
            with patch('ai_upscale.infer',side_effect=lambda im,*_:im.resize((im.width*4,im.height*4))) as infer:
                remaster(raw,Settings(target=1024,ai=True,engine=str(exe),upscale_model=str(param)))
                self.assertEqual(infer.call_args.args[-1],str(param))
    def test_bad_model_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'not_a_model.ckpt';p.touch()
            with self.assertRaises(ValueError):creative.model_source(str(p))
            with self.assertRaises(ValueError):upscale.model_pair(str(p))
    def test_gui_paths_persist(self):
        import tkinter as tk
        from texture_remaster_ui import RemasterDialog
        from preferences import read_settings
        try:root=tk.Tk()
        except tk.TclError:self.skipTest('No display')
        root.withdraw()
        try:
            with tempfile.TemporaryDirectory() as folder,ThreadPoolExecutor(1) as pool:
                p=Path(folder);prefs=p/'settings.json';model=p/'custom.safetensors';model.touch();param=p/'x.param';param.touch();param.with_suffix('.bin').touch();raw=encode_dds(Image.new('RGBA',(16,16),'red'))
                with patch('texture_remaster_ui.settings_path',return_value=prefs):
                    d=RemasterDialog(root,raw,lambda x:None,pool);d.update();d.preview_settings=d.settings();d.set_model('creative',str(model));d.set_model('upscale',str(param));self.assertIsNone(d.preview_settings);self.assertEqual(d.settings().creative_model,str(model));self.assertEqual(d.settings().upscale_model,str(param));self.assertEqual(d.creative_location.get(),str(model));self.assertEqual(d.upscale_location.get(),str(param));d.close()
                    d=RemasterDialog(root,raw,lambda x:None,pool);self.assertEqual(d.settings().creative_model,str(model));self.assertEqual(d.settings().upscale_model,str(param));d.set_model('creative','');self.assertEqual(read_settings(prefs)['creative_model_path'],'');d.close()
        finally:root.destroy()
