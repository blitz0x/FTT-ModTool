import unittest,tempfile,threading,sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from concurrent.futures import CancelledError
from PIL import Image
import creative_ai as ai
from creative_worker import choose_profile
from texture_remaster import Settings,remaster,bake
from ftt.materials.texture_import import encode_dds

class CreativeTests(unittest.TestCase):
    def test_profiles(self):
        self.assertEqual(choose_profile('NVIDIA CUDA 11.8','Auto',2),('Very low VRAM',384))
        self.assertEqual(choose_profile('NVIDIA CUDA 12.8','Auto',6),('Low VRAM',512))
        self.assertEqual(choose_profile('NVIDIA CUDA 12.8','Auto',10),('Standard',768))
        self.assertEqual(choose_profile('CPU only','Standard',0),('CPU',384))
    def test_source_and_composite(self):
        source=Image.new('RGB',(1024,768),(100,100,100));source.putpixel((45,45),(140,100,100))
        generated=Image.new('RGB',(64,48),(120,80,100))
        out=ai.composite(source,generated,50);self.assertEqual(out.size,source.size);self.assertEqual(out.getpixel((500,500)),(110,90,100));self.assertEqual(out.getpixel((45,45)),(150,90,100));self.assertIs(ai.composite(source,generated,100),source)
    def test_no_model_no_noise(self):
        raw=encode_dds(Image.new('RGBA',(16,16),(80,90,100,77)))
        with patch('creative_ai.ready',return_value=False):
            self.assertEqual(bake(raw,Settings()),raw)
            self.assertEqual(bake(raw,Settings(mode='Creative Remaster',data_map=True)),raw)
            with self.assertRaisesRegex(ValueError,'Install'):remaster(raw,Settings(mode='Creative Remaster'))
    def test_subprocess_and_cancel(self):
        self.assertIn('hello',ai.run([sys.executable,'-c','print("hello")'],None,offline=True))
        flag=threading.Event();timer=threading.Timer(.25,flag.set);timer.start()
        try:
            with self.assertRaises(CancelledError):ai.run([sys.executable,'-c','import time;time.sleep(30)'],flag)
        finally:timer.cancel()
    def test_install_plan(self):
        with tempfile.TemporaryDirectory() as folder,patch.object(ai,'ROOT',Path(folder)),patch('creative_ai.shutil.disk_usage',return_value=SimpleNamespace(free=30*1024**3)),patch('creative_ai.run') as runner,patch('ai_runtime.ensure_python',return_value=sys.executable):
            backend=ai.BACKENDS[1]
            def fake(args,*_):
                if 'venv' in args:
                    py=ai.python_for(backend);py.parent.mkdir(parents=True);py.touch()
            runner.side_effect=fake
            ai.install(backend);self.assertTrue(ai.ready(backend));self.assertFalse(ai.ready(ai.BACKENDS[0]));self.assertIn('https://download.pytorch.org/whl/cu118',runner.call_args_list[1].args[0]);self.assertEqual(runner.call_args_list[-1].args[0][-1],'download')
    def test_generation_contract(self):
        def fake(args,cancel,progress,offline):
            self.assertTrue(offline)
            from json import loads
            cfg=loads(Path(args[-1]).read_text());self.assertEqual(cfg['prompt'],'red lipstick');self.assertEqual(cfg['seed'],7)
            with Image.open(args[-3]) as im:self.assertLessEqual(max(im.size),768);im.save(args[-2])
            return 'done'
        with patch('creative_ai.ready',return_value=True),patch('creative_ai.run',side_effect=fake):
            out=ai.generate(Image.new('RGB',(2048,1024)),Settings(prompt='red lipstick',seed=7));self.assertEqual(out.size,(768,384))
