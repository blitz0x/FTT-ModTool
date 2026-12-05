import tempfile, unittest, threading, os, time
from pathlib import Path
from unittest.mock import patch
from concurrent.futures import CancelledError,ThreadPoolExecutor
from PIL import Image
from ai_upscale import upscale,verify_engine,infer,MODEL
from texture_remaster import remaster,Settings,bake
from ftt.materials.texture_import import encode_dds,dimensions

class AIUpscaleTests(unittest.TestCase):
    def setUp(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        folder=TemporaryDirectory();self.addCleanup(folder.cleanup)
        patcher=patch('texture_remaster_ui.settings_path',return_value=Path(folder.name)/'settings.json');patcher.start();self.addCleanup(patcher.stop)
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.exe=self.root/'realesrgan-ncnn-vulkan';self.exe.touch();(self.root/'models').mkdir()
        for ext in ('bin','param'):(self.root/'models'/f'{MODEL}.{ext}').touch()
    def tearDown(self):self.tmp.cleanup()
    def fake(self,im,exe,tile,cancel):return im.resize((im.width*4,im.height*4),Image.Resampling.NEAREST)
    def test_verify_missing_model(self):
        self.assertEqual(verify_engine(self.exe),self.exe);(self.root/'models'/f'{MODEL}.bin').unlink()
        with self.assertRaisesRegex(ValueError,'Missing'):verify_engine(self.exe)
    def test_chunk_target_and_seams(self):
        im=Image.new('RGB',(1031,33),(55,90,121));calls=[]
        def runner(im,*args):calls.append(im.size);return self.fake(im,*args)
        result=upscale(im,(2048,66),self.exe,strength=100,runner=runner)
        self.assertEqual(result.size,(2048,66));self.assertEqual(len(calls),2);self.assertEqual(result.getextrema(),((55,55),(90,90),(121,121)))
    def test_8k_target(self):
        im=Image.new('RGB',(4096,64),(70,80,90))
        result=upscale(im,(8192,128),self.exe,runner=self.fake)
        self.assertEqual(result.size,(8192,128));self.assertEqual(result.getextrema(),((70,70),(80,80),(90,90)))
    def test_strength(self):
        im=Image.new('RGB',(16,16),(0,0,0))
        result=upscale(im,(32,32),self.exe,strength=50,runner=lambda im,*_:Image.new('RGB',(im.width*4,im.height*4),(200,100,40)))
        self.assertEqual(result.getpixel((0,0)),(100,50,20))
    def test_data_map_and_noop_never_invoke_ai(self):
        raw=encode_dds(Image.new('RGBA',(32,16),(70,100,120,80)))
        with patch('ai_upscale.upscale',side_effect=AssertionError):
            self.assertEqual(remaster(raw,Settings(target=1024,ai=True,data_map=True)).size,(1024,512));self.assertEqual(bake(raw,Settings(ai=True,ai_strength=0)),raw)
    def test_alpha_and_export(self):
        raw=encode_dds(Image.new('RGBA',(32,16),(70,100,120,80)))
        settings=Settings(target=1024,ai=True,engine=str(self.exe))
        with patch('ai_upscale.infer',side_effect=lambda im,*_:Image.new('RGB',(im.width*4,im.height*4),(20,30,40))) as runner:
            result=remaster(raw,settings);self.assertEqual(result.getchannel('A').tobytes(),remaster(raw,Settings(target=1024)).getchannel('A').tobytes());self.assertEqual(runner.call_count,1)
            self.assertEqual(dimensions(bake(raw,settings,prepared=result)),(1024,512));self.assertEqual(runner.call_count,1)
    def test_cancel_between_chunks(self):
        cancel=threading.Event()
        def runner(im,*args):cancel.set();return self.fake(im,*args)
        with self.assertRaises(CancelledError):upscale(Image.new('RGB',(1031,16)),(2048,32),self.exe,cancel=cancel,runner=runner)
    @unittest.skipIf(os.name=='nt','POSIX fake executable')
    def test_external_command_and_cancel(self):
        self.exe.write_text('#!/usr/bin/env python3\nimport sys\nfrom PIL import Image\na=sys.argv; im=Image.open(a[a.index("-i")+1]);im.resize((im.width*4,im.height*4)).save(a[a.index("-o")+1])\n');self.exe.chmod(0o755)
        self.assertEqual(infer(Image.new('RGB',(9,7),'red'),self.exe,64,None).size,(36,28))
        self.exe.write_text('#!/usr/bin/env python3\nimport time\ntime.sleep(60)\n');cancel=threading.Event();timer=threading.Timer(.2,cancel.set);timer.start();start=time.monotonic()
        try:
            with self.assertRaises(CancelledError):infer(Image.new('RGB',(9,7),'red'),self.exe,64,cancel)
            self.assertLess(time.monotonic()-start,5)
        finally:timer.cancel()
    def test_dialog_ai_and_data_controls(self):
        import tkinter as tk
        from texture_remaster_ui import RemasterDialog
        raw=encode_dds(Image.new('RGBA',(32,16),(70,100,120,80)))
        try:root=tk.Tk()
        except tk.TclError:self.skipTest('Tk display unavailable')
        root.withdraw();results=[]
        try:
            with ThreadPoolExecutor(1) as pool,patch('ai_upscale.infer',side_effect=self.fake) as runner:
                d=RemasterDialog(root,raw,results.append,pool);d.engine.set(str(self.exe));d.method.set('AI — Real-ESRGAN');d.method_changed();d.target.set('1K');d.changed();d.start(False)
                deadline=time.monotonic()+8
                while d.job and time.monotonic()<deadline:root.update();time.sleep(.02)
                self.assertIsNone(d.job);self.assertEqual(runner.call_count,1);self.assertEqual(d.result.size,(1024,512));d.data.set(True);d.changed();self.assertFalse(d.settings().ai);self.assertEqual(str(d.method_box.cget('state')),'disabled');d.data.set(False);d.changed();d.start(True)
                while d.winfo_exists() and time.monotonic()<deadline:root.update();time.sleep(.02)
                self.assertEqual(len(results),1);self.assertEqual(runner.call_count,1)
        finally:root.destroy()
