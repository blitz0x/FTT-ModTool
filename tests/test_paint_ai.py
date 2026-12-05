import io,os,tempfile,time,unittest,threading,gc,json,sys
from pathlib import Path
from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor,CancelledError
from contextlib import nullcontext
from unittest.mock import patch,Mock
import numpy as np
from PIL import Image
from ftt.materials.paint_layers import LayerDocument
from ftt.characters.face_paint import UVProjection
from ftt.materials.paint_ai import prepare,generate_layer
from texture_remaster import Settings
from ftt.materials.texture_import import dimensions
import creative_ai as ai,creative_worker as worker

S=Settings(prompt='dark red makeup',creativity=40,preserve=0)

def paint(doc,x,y,radius=20,color=(33,197,232),opacity=1):
    w,h=doc.image.size;p=UVProjection((0,0,w,h));doc.begin();doc.dab(p.segment(x,y,x,y,radius,.5,doc.image.size),color,opacity);doc.finish()

def fake_gen(im,settings,cancel,progress,mask_image):
    assert im.size==mask_image.size
    return Image.new('RGB',im.size,(200,25,45))

class AIEditTests(unittest.TestCase):
    def test_exact_mask_and_undo(self):
        d=LayerDocument(Image.new('RGBA',(513,350),(110,100,90,123)));paint(d,150,90,color=(77,85,92));source=d.image.copy();d.edit('selection');paint(d,127,130,33,opacity=.75);paint(d,300,250,17);d.target='Hide';paint(d,127,130,9);d.target='Paint';d.edit('opacity',80);overlay=d.image.copy();uid,rev,box,crop,mask,tiles=prepare(d)
        self.assertEqual(crop.tobytes(),source.crop(box).convert('RGB').tobytes());self.assertTrue(mask.getbbox());self.assertEqual(mask.getpixel((127-box[0],130-box[1])),0)
        with patch('ftt.materials.paint_ai.generate',side_effect=fake_gen):res=generate_layer(d,S)
        self.assertEqual(d.image.tobytes(),overlay.tobytes());d.accept_ai(res.uid,res.revision,res.paint,res.name)
        self.assertIsNone(d.selection_layer());self.assertEqual(len(d.layers),2);self.assertEqual(d.layer().name,'AI: dark red makeup');full=Image.new('L',d.image.size)
        for key,m in tiles.items():full.paste(m,d.box(key)[:2])
        a=np.asarray(d.image);orig=np.asarray(source);self.assertTrue(np.array_equal(a[np.asarray(full)==0],orig[np.asarray(full)==0]));self.assertTrue((a[:,:,3]==123).all());self.assertFalse(np.array_equal(a,orig));result=d.image.tobytes();d.undo();self.assertIsNotNone(d.selection_layer());self.assertEqual(d.image.tobytes(),overlay.tobytes());d.redo();self.assertEqual(d.image.tobytes(),result)
    def test_empty_cancel_stale_and_persistence(self):
        d=LayerDocument(Image.new('RGBA',(256,256),'white'));d.edit('selection')
        with self.assertRaisesRegex(ValueError,'empty'):prepare(d)
        paint(d,4,5,20);before=d.image.tobytes();flag=threading.Event();flag.set()
        with self.assertRaises(CancelledError):generate_layer(d,S,flag)
        self.assertEqual(d.image.tobytes(),before)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'mask.nvpaint';d.save(p);q=LayerDocument.load(p,d.image.size);self.assertIsNotNone(q.selection_layer());self.assertEqual(q.image.tobytes(),before)
        with patch('ftt.materials.paint_ai.generate',side_effect=fake_gen):res=generate_layer(d,S)
        paint(d,60,80)
        with self.assertRaisesRegex(ValueError,'changed'):d.accept_ai(res.uid,res.revision,res.paint,res.name)
    def test_offline_mask_contract(self):
        def fake(args,cancel,progress,offline):
            self.assertTrue(offline);cfg=json.loads(Path(args[-1]).read_text());self.assertTrue(cfg['masked']);self.assertEqual(cfg['prompt'],S.prompt)
            with Image.open(args[-3]) as im,Image.open(Path(args[-3]).with_name('mask.png')) as m:
                self.assertEqual(im.size,m.size);self.assertEqual(max(im.size),384);self.assertEqual(m.getextrema(),(0,255));im.save(args[-2])
            return 'ok'
        mask=Image.new('L',(80,60));mask.paste(200,(20,20,45,40))
        with patch('creative_ai.ready',return_value=True),patch('creative_ai.run',side_effect=fake):out=ai.generate(Image.new('RGB',mask.size),S,mask_image=mask)
        self.assertEqual(out.size,(384,288))
    def test_worker_native_mask_and_flux_dispatch(self):
        torch=SimpleNamespace(cuda=SimpleNamespace(is_available=lambda:True,is_bf16_supported=lambda:True,mem_get_info=lambda:(48*1024**3,48*1024**3)),Generator=Mock(),inference_mode=nullcontext)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);src=p/'input.png';dst=p/'out.png';cfg=p/'job.json';Image.new('RGB',(333,215)).save(src);mask=Image.new('L',(333,215));mask.paste(255,(10,10,40,40));mask.save(p/'mask.png')
            for family in ('SD 1.5','SDXL','FLUX.1 Krea dev'):
                base=Mock();base.side_effect=lambda **kw:SimpleNamespace(images=[kw['image']]);inp=Mock();inp.side_effect=base.side_effect;adapter=Mock();adapter.from_pipe.return_value=inp
                cfg.write_text(json.dumps(dict(backend=ai.BACKENDS[0],profile='Auto',family=family,preset='Skin',prompt='makeup',creativity=40,full=False,seed=3,masked=True)))
                with patch.dict(sys.modules,{'torch':torch,'diffusers':SimpleNamespace(AutoPipelineForInpainting=adapter)}),patch.object(worker,'load',return_value=base):worker.generation(src,dst,cfg)
                if family.startswith('FLUX'):adapter.from_pipe.assert_not_called();self.assertNotIn('mask_image',base.call_args.kwargs)
                else:
                    adapter.from_pipe.assert_called_once_with(base);kw=inp.call_args.kwargs;self.assertEqual(kw['image'].size,kw['mask_image'].size);self.assertEqual(kw['mask_image'].getpixel((20,20)),255);self.assertEqual(kw['mask_image'].getpixel((330,210)),0)
                with Image.open(dst) as im:self.assertEqual(im.size,(333,215))

class AIGuiTests(unittest.TestCase):
    def setUp(self):self.addCleanup(gc.collect)
    def test_high_res_workflow(self):
        import tkinter as tk
        from native_gl import Renderer
        from ftt.characters.face_paint_ui import FacePaintStudio
        from test_face_paint import fixture
        try:root=tk.Tk()
        except tk.TclError:self.skipTest('No display')
        try:
            try:r=Renderer()
            except Exception as exc:self.skipTest(str(exc))
            try:
                root.models=[None,SimpleNamespace(renderer=r,preview_light=('Flat','100%','Front'),preview_materials=None,background_mode='Default')];root.front_angle=lambda mesh:0
                m,c=fixture();im=Image.new('RGBA',(2048,1024),(180,120,90,255));b=io.BytesIO();im.save(b,format='DDS');raw=b.getvalue();m.textures={'head':raw};applied=[]
                with ThreadPoolExecutor(1) as pool:
                    d=FacePaintStudio(root,m,SimpleNamespace(path='head.dds'),raw,range(4),'head',applied.append,pool);root.update()
                    def wait():
                        end=time.monotonic()+15
                        while (d.paint_jobs or d.job) and time.monotonic()<end:root.update();time.sleep(.015)
                        self.assertFalse(d.paint_jobs);self.assertIsNone(d.job);root.update()
                    d.open_ai();root.update();self.assertTrue(d.ai_window.winfo_exists());d.ai_window.select();root.update();self.assertTrue(d.doc.layer().selection);self.assertTrue(d.live_doc.layer().selection)
                    x,y=d.canvas.winfo_width()//2,d.canvas.winfo_height()//2;self.assertIsNotNone(d.project().hit_uv(x,y));e=SimpleNamespace(x=x,y=y);d.press(e);d.release(e);wait();self.assertTrue(d.doc.layer().paint);d.apply();self.assertFalse(applied);self.assertIn('disabled',d.apply_btn.state())
                    before=d.doc.image.tobytes()
                    with patch('ftt.materials.paint_ai.generate',side_effect=fake_gen):
                        self.assertTrue(d.start_ai(S));d.cancel_ai();wait();self.assertEqual(d.doc.image.tobytes(),before);self.assertIsNotNone(d.doc.selection_layer());self.assertTrue(d.start_ai(S));wait()
                    self.assertIsNone(d.doc.selection_layer());self.assertEqual(d.live_doc.layer().name,'AI: dark red makeup');d.undo();wait();self.assertIsNotNone(d.doc.selection_layer());self.assertEqual(d.doc.image.tobytes(),before);d.redo();wait();d.apply();wait();self.assertEqual(dimensions(applied[-1]),im.size)
                    with patch('ftt.characters.face_paint_ui.messagebox.askyesno',return_value=True):self.assertTrue(d.close())
            finally:r.close()
        finally:root.destroy()
