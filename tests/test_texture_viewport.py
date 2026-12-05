import unittest,time
from PIL import Image
from ftt.materials.texture_viewport import TextureCamera,TextureDisplay
from texture_remaster import Settings,remaster,bake,decode,uses_upscaler
from ftt.materials.texture_import import encode_dds,dimensions
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

class TextureViewportTests(unittest.TestCase):
    def setUp(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        folder=TemporaryDirectory();self.addCleanup(folder.cleanup)
        patcher=patch('texture_remaster_ui.settings_path',return_value=Path(folder.name)/'settings.json');patcher.start();self.addCleanup(patcher.stop)
    def test_fit_and_resize(self):
        c=TextureCamera();r=c.region((4096,2048),(1000,800));self.assertEqual(r[0],(0,0,1,1));self.assertEqual(r[1],(0,150,1000,650))
        self.assertEqual(c.region((4096,2048),(500,400))[1],(0,75,500,325))
    def test_zoom_at_pointer_and_pan(self):
        c=TextureCamera();sz=(4096,4096);vp=(800,800);a=(100,-80)
        c.set_zoom(2,sz,vp,a);self.assertAlmostEqual(c.center[0]+100/1600,.5+100/800);self.assertAlmostEqual(c.center[1]-80/1600,.5-80/800)
        c.pan(100,-200,sz,vp);self.assertAlmostEqual(c.center[0],.5);c.pan(100000,-100000,sz,vp);self.assertEqual(c.center,(.25,.75));c.fit();self.assertEqual((c.center,c.zoom),((.5,.5),1))
    def test_linked_uv_and_overview(self):
        c=TextureCamera();c.set_zoom(4,(4096,2048),(800,400));r=c.region((4096,2048),(800,400))
        a=TextureDisplay(Image.new('RGBA',(4096,2048),(20,40,60,255)));b=TextureDisplay(Image.new('RGBA',(1024,512),(20,40,60,255)))
        self.assertEqual(a.render(r).tobytes(),b.render(r).tobytes());self.assertIsNone(a.overview)
        c.fit();r=c.region((4096,2048),(800,400));a.render(r);self.assertIsNotNone(a.overview);previous=a.overview;a.render(r);self.assertIs(a.overview,previous)
    def test_8k_same_size_creative(self):
        raw=encode_dds(Image.new('RGBA',(8192,64),(70,100,130,80)))
        for mode in ('Creative Remaster','Full Retexture'):
            with self.subTest(mode=mode),patch('creative_ai.generate',return_value=Image.new('RGB',(512,4),'red')) as gen,patch('ai_upscale.upscale',side_effect=AssertionError('unneeded upscaler')):
                s=Settings(target=8192,ai=True,mode=mode,creativity=55,preserve=20)
                result=remaster(raw,s);self.assertEqual(result.size,(8192,64));self.assertNotEqual(result.tobytes(),decode(raw).tobytes());self.assertEqual(result.getchannel('A').tobytes(),decode(raw).getchannel('A').tobytes());self.assertEqual(dimensions(bake(raw,s,prepared=result)),(8192,64));self.assertEqual(gen.call_count,1)
    def test_8k_same_size_neural(self):
        from ai_upscale import upscale,MODEL
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as tmp:
            p=Path(tmp);exe=p/'engine';exe.touch();(p/'models').mkdir()
            for ext in ('bin','param'):(p/'models'/f'{MODEL}.{ext}').touch()
            raw=encode_dds(Image.new('RGBA',(8192,16),(70,100,130,80)))
            s=Settings(target=8192,ai=True,engine=str(exe),ai_strength=100)
            with patch('ai_upscale.infer',side_effect=lambda im,*_:Image.new('RGB',(im.width*4,im.height*4),'red')) as runner:
                out=remaster(raw,s);self.assertEqual(out.size,(8192,16));self.assertEqual(out.getpixel((400,2))[:3],(255,0,0));self.assertEqual(runner.call_count,8);self.assertEqual(out.getchannel('A').tobytes(),decode(raw).getchannel('A').tobytes());self.assertNotEqual(bake(raw,s,prepared=out),raw);self.assertEqual(runner.call_count,8)

    def test_dialog_can_preview_from_original_texture(self):
        import tkinter as tk
        from texture_remaster_ui import RemasterDialog
        try:root=tk.Tk()
        except tk.TclError:self.skipTest('Tk display unavailable')
        root.withdraw()
        try:
            # Same dimensions deliberately: dimensions alone cannot prove correct source.
            current=encode_dds(Image.new('RGBA',(128,128),(220,10,30,80)))
            installed=encode_dds(Image.new('RGBA',(128,128),(30,220,60,80)))
            original=encode_dds(Image.new('RGBA',(128,128),(20,50,220,160)))
            applied=[]
            def wait(d):
                deadline=time.monotonic()+10
                while d.winfo_exists() and d.job and time.monotonic()<deadline:root.update();time.sleep(.02)
            with ThreadPoolExecutor(1) as pool,patch('texture_remaster_ui.ready',return_value=True),patch('creative_ai.generate',side_effect=lambda im,*_:im.copy()) as gen:
                d=RemasterDialog(root,current,applied.append,pool,original_raw=installed,archive_raw=original,archive_name='Fallout - Textures.bsa');root.update();d.draw()
                self.assertEqual(root.tk.call(str(d.photos[0]),'get',10,10),root.tk.call(str(d.photos[1]),'get',10,10));first=root.tk.call(str(d.photos[0]),'get',10,10)
                d.mode.set('Creative Remaster');d.changed();d.start(False);wait(d);self.assertIsNone(d.job);self.assertEqual(gen.call_args.args[0].getpixel((64,64)),decode(current).getpixel((64,64))[:3]);self.assertEqual(gen.call_count,1)
                d.source_box.set('Original texture');d.source_box.event_generate('<<ComboboxSelected>>');root.update()
                self.assertIsNone(d.preview_settings);self.assertIs(d.displays[0].image,d.source);self.assertIs(d.displays[1].image,d.source);self.assertNotEqual(root.tk.call(str(d.photos[0]),'get',10,10),first);self.assertEqual(root.tk.call(str(d.photos[0]),'get',10,10),root.tk.call(str(d.photos[1]),'get',10,10));self.assertIn('Fallout - Textures.bsa',d.source_detail.get())
                d.start(False);wait(d);self.assertEqual(gen.call_count,2);self.assertEqual(gen.call_args.args[0].getpixel((64,64)),decode(original).getpixel((64,64))[:3]);self.assertEqual(d.result.getchannel('A').tobytes(),decode(original).getchannel('A').tobytes())
                d.source_box.set('Installed texture');d.source_box.event_generate('<<ComboboxSelected>>');root.update();self.assertIsNone(d.preview_settings);self.assertEqual(d.source.getpixel((64,64)),decode(installed).getpixel((64,64)))
                d.source_box.set('Original texture');d.source_box.event_generate('<<ComboboxSelected>>');root.update();d.start(False);wait(d);self.assertEqual(gen.call_count,3)
                d.start(True);wait(d);self.assertEqual(gen.call_count,3);self.assertEqual(len(applied),1);self.assertEqual(decode(applied[0]).getpixel((64,64)),decode(original).getpixel((64,64)))
        finally:root.destroy()

    def test_archive_source_ignores_loose_override(self):
        import struct
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from meshes import MeshLibrary
        def archive(path,raw):
            P=lambda f,*v:struct.pack('<'+f,*v)
            folder=b'textures\0';name=b'head.dds\0';pos=36+16+1+len(folder)+16+len(name)
            path.write_bytes(P('4s8I',b'BSA\0',104,36,3,1,1,len(folder),len(name),1)+P('QII',0,1,52+len(name))+P('B',len(folder))+folder+P('QII',0,len(raw),pos)+name+raw)
        with TemporaryDirectory() as temp:
            root=Path(temp);(root/'textures').mkdir()
            installed=encode_dds(Image.new('RGBA',(8,8),'red'));original=encode_dds(Image.new('RGBA',(8,8),'blue'));other=encode_dds(Image.new('RGBA',(8,8),'green'))
            (root/'textures'/'head.dds').write_bytes(installed)
            archive(root/'AAA-mod.bsa',other);archive(root/'Fallout - Textures.bsa',original)
            lib=MeshLibrary(root);self.assertEqual(lib.read_asset('textures/head.dds'),installed);self.assertEqual(lib.archived_texture('textures/head.dds'),(original,'Fallout - Textures.bsa'));self.assertEqual(lib.archived_texture('textures/missing.dds'),(None,''))

    def test_dialog_viewports_and_same_size(self):
        import tkinter as tk
        from texture_remaster_ui import RemasterDialog
        try:root=tk.Tk()
        except tk.TclError:self.skipTest('Tk display unavailable')
        root.withdraw()
        try:
            raw=encode_dds(Image.new('RGBA',(256,256),(70,100,130,80)))
            with ThreadPoolExecutor(1) as pool,patch('texture_remaster_ui.ready',return_value=True),patch('creative_ai.generate',return_value=Image.new('RGB',(64,64),'red')) as gen,patch('texture_remaster_ui.verify_engine',side_effect=ValueError('not installed')):
                results=[];d=RemasterDialog(root,raw,results.append,pool);d.geometry('1250x1000');root.update();d.draw();self.assertGreater(d.photos[0].height(),100);first=d.photos[0].height()
                d.geometry('1450x1150');root.update();d.draw();self.assertGreater(d.photos[0].height(),first)
                c=d.labels[0];d.wheel_zoom(SimpleNamespace(num=4,delta=0,x=c.winfo_width()/2,y=c.winfo_height()/2,widget=c));self.assertGreater(d.camera.zoom,1);d.change_zoom(4)
                d.pan_start(SimpleNamespace(widget=c,x=100,y=100));d.pan_move(SimpleNamespace(widget=c,x=125,y=100));self.assertLess(d.camera.center[0],.5);d.recenter();self.assertEqual(d.camera.zoom,1)
                d.mode.set('Creative Remaster');d.method.set('AI — Real-ESRGAN');d.target.set('Original');d.changed();d.start(False);deadline=time.monotonic()+10
                while d.job and time.monotonic()<deadline:root.update();time.sleep(.02)
                self.assertIsNone(d.job);self.assertEqual(gen.call_count,1);self.assertEqual(d.result.size,(256,256));self.assertEqual(results,[]);d.start(True)
                while d.winfo_exists() and time.monotonic()<deadline:root.update();time.sleep(.02)
                self.assertEqual(len(results),1);self.assertEqual(gen.call_count,1);self.assertEqual(dimensions(results[0]),(256,256))
        finally:root.destroy()
