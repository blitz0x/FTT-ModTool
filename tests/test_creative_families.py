import json, tempfile, unittest, sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from PIL import Image
import creative_ai as ai
import creative_worker as worker
from creative_models import FAMILIES,source_for
from texture_remaster import Settings

class FamilyTests(unittest.TestCase):
    def test_architecture_validation(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);(p/'model_index.json').write_text(json.dumps({'_class_name':'StableDiffusionXLPipeline'}))
            self.assertEqual(source_for(t,'SDXL'),str(p));self.assertRaises(ValueError,source_for,t,'SD 1.5')
            (p/'model_index.json').write_text(json.dumps({'_class_name':'FluxPipeline'}));(p/'transformer').mkdir()
            (p/'transformer'/'config.json').write_text(json.dumps({'guidance_embeds':True,'in_channels':64}))
            self.assertEqual(source_for(t,'FLUX.1 Krea dev'),str(p));(p/'transformer'/'config.json').write_text(json.dumps({'guidance_embeds':False}))
            self.assertRaises(ValueError,source_for,t,'FLUX.1 dev')
            file=p/'model.safetensors';file.touch();self.assertRaises(ValueError,source_for,str(file),'FLUX.1 dev');self.assertEqual(source_for(str(file),'SDXL'),str(file))
    def test_family_dispatch(self):
        fake=SimpleNamespace(float32='fp32',float16='fp16',bfloat16='bf16')
        classes={x.pipeline:Mock() for x in FAMILIES.values()}
        with patch.dict(sys.modules,{'torch':fake,'diffusers':SimpleNamespace(**classes)}):
            for name,spec in FAMILIES.items():
                worker.load(True,False,spec.repo,name)
                call=classes[spec.pipeline].from_pretrained.call_args
                self.assertEqual(call.args,(spec.repo,));self.assertTrue(call.kwargs['local_files_only']);self.assertEqual(call.kwargs['torch_dtype'],'bf16' if spec.flux else 'fp16')
    def test_profiles(self):
        self.assertEqual(worker.choose_profile(ai.BACKENDS[0],'Auto',5,'SDXL'),('Very low VRAM',512))
        self.assertEqual(worker.choose_profile(ai.BACKENDS[0],'Auto',24,'FLUX.1 dev'),('Low VRAM',768))
        self.assertRaises(ValueError,worker.choose_profile,'CPU only','Auto',0,'FLUX.1 Krea dev')
    def test_family_install_isolated(self):
        with tempfile.TemporaryDirectory() as t,patch.object(ai,'ROOT',Path(t)),patch.object(ai.shutil,'disk_usage',return_value=SimpleNamespace(free=70*1024**3)),patch.object(ai,'run') as run:
            backend=ai.BACKENDS[0];py=ai.python_for(backend);py.parent.mkdir(parents=True);py.touch();(ai.runtime(backend)/'ready.json').write_text('{}')
            ai.install(backend,model_family='SDXL');self.assertTrue(ai.ready(backend,'','SDXL'));self.assertFalse(ai.ready(backend))
            self.assertEqual(run.call_args.args[0][-2:],['download','SDXL'])
            ai.install(backend,model_family='FLUX.1 dev',token='test-token');self.assertTrue(ai.ready(backend,'','FLUX.1 dev'));self.assertFalse(ai.ready(backend,'','FLUX.1 Krea dev'))
            self.assertEqual(run.call_args.kwargs['token'],'test-token');self.assertNotIn('test-token',run.call_args.args[0]);self.assertNotIn('token',run.call_args_list[-2].kwargs)
    def test_flux_generation_contract(self):
        fake=SimpleNamespace(cuda=SimpleNamespace(is_available=lambda:True,is_bf16_supported=lambda:True,mem_get_info=lambda:(24*1024**3,24*1024**3)),Generator=Mock(),inference_mode=nullcontext)
        pipe=Mock();pipe.side_effect=lambda **kw:SimpleNamespace(images=[kw['image']])
        with tempfile.TemporaryDirectory() as t,patch.dict(sys.modules,{'torch':fake}),patch.object(worker,'load',return_value=pipe):
            p=Path(t);src=p/'src.png';dst=p/'out.png';cfg=p/'cfg.json';Image.new('RGB',(333,215)).save(src)
            cfg.write_text(json.dumps(dict(backend=ai.BACKENDS[0],profile='Auto',family='FLUX.1 Krea dev',preset='Skin',prompt='red lipstick',creativity=40,full=False,seed=3)))
            worker.generation(src,dst,cfg);pipe.enable_model_cpu_offload.assert_called_once();kw=pipe.call_args.kwargs;self.assertNotIn('negative_prompt',kw);self.assertEqual(kw['width']%16,0);self.assertEqual(kw['height']%16,0)
            with Image.open(dst) as im:self.assertEqual(im.size,(333,215))
    def test_gui_switching(self):
        import tkinter as tk
        from texture_remaster_ui import RemasterDialog
        from ftt.materials.texture_import import encode_dds
        try:root=tk.Tk()
        except tk.TclError:self.skipTest('No display')
        root.withdraw()
        try:
            with tempfile.TemporaryDirectory() as t,ThreadPoolExecutor(1) as pool:
                p=Path(t);a=p/'a.safetensors';b=p/'b.safetensors';a.touch();b.touch()
                with patch('texture_remaster_ui.settings_path',return_value=p/'settings.json'):
                    d=RemasterDialog(root,encode_dds(Image.new('RGBA',(16,16),'red')),lambda _:None,pool);d.set_model('creative',str(a));d.creative_family.set('SDXL');d.family_changed();self.assertEqual(d.creative_model.get(),'');d.set_model('creative',str(b));d.creative_family.set('SD 1.5');d.family_changed();self.assertEqual(d.creative_model.get(),str(a));d.creative_family.set('SDXL');d.family_changed();self.assertEqual(d.settings().creative_model,str(b));self.assertEqual(d.settings().creative_family,'SDXL');d.close()
        finally:root.destroy()
