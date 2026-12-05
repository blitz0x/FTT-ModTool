import gc
import io, os, tempfile, unittest, time
from types import SimpleNamespace
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image
from ftt.materials.paint_layers import LayerDocument
from ftt.characters.face_paint import UVProjection, MirrorProjection, replay_stroke

class LayerTests(unittest.TestCase):
    def make(self,size=(257,129)):
        return LayerDocument(Image.new('RGBA',size,(80,100,120,177)))
    def paint(self,d,color=(240,20,30),target='Paint',opacity=1):
        d.target=target;d.begin();d.dab({(0,0):np.ones((128,128),dtype=np.float32)},color,opacity);d.finish()
    def test_order_visibility_and_opacity(self):
        d=self.make();self.paint(d);self.assertEqual(d.image.getpixel((5,5)),(240,20,30,177));d.edit('add','Scars');self.paint(d,(0,0,0));self.assertEqual(d.image.getpixel((5,5)),(0,0,0,177));d.edit('opacity',50);self.assertEqual(d.image.getpixel((5,5)),(120,10,15,177));d.edit('down');self.assertEqual(d.image.getpixel((5,5)),(240,20,30,177));d.undo();self.assertEqual(d.image.getpixel((5,5)),(120,10,15,177));d.edit('visibility');self.assertEqual(d.image.getpixel((5,5)),(240,20,30,177));d.undo();d.edit('delete');self.assertEqual(len(d.layers),1);d.undo();self.assertEqual(len(d.layers),2);self.assertEqual(d.image.getpixel((5,5)),(120,10,15,177));d.redo();self.assertEqual(len(d.layers),1)
    def test_hide_reveal_and_undo(self):
        d=self.make();self.paint(d);p=d.layer().paint[0,0].tobytes();self.paint(d,target='Hide');self.assertEqual(d.image.getpixel((5,5)),(80,100,120,177));self.assertEqual(d.layer().paint[0,0].tobytes(),p);self.paint(d,target='Reveal',opacity=.5);self.assertAlmostEqual(d.image.getpixel((5,5))[0],160,delta=1);d.undo();self.assertEqual(d.image.getpixel((5,5)),(80,100,120,177));d.redo();d.edit('reset_mask');self.assertEqual(d.image.getpixel((5,5)),(240,20,30,177));d.undo();self.assertAlmostEqual(d.image.getpixel((5,5))[0],160,delta=1);self.assertEqual(d.base.getpixel((5,5)),(80,100,120,177))
    def test_no_buildup_in_stroke(self):
        d=self.make();d.begin();m={(0,0):np.ones((128,128),dtype=np.float32)};d.dab(m,(240,20,30),.5);d.dab(m,(240,20,30),.5);d.finish();self.assertAlmostEqual(d.image.getpixel((5,5))[0],160,delta=1);self.paint(d,opacity=.5);self.assertAlmostEqual(d.image.getpixel((5,5))[0],200,delta=1)
    def test_abort_restores_layer(self):
        d=self.make();d.begin();d.dab({(0,0):np.ones((128,128),dtype=np.float32)},(240,20,30),1);d.abort();self.assertEqual(d.image.tobytes(),d.base.tobytes());self.assertFalse(d.layer().paint);self.assertEqual(d.revision,0)
    def test_save_load_and_dimensions(self):
        d=self.make();self.paint(d);self.paint(d,target='Hide',opacity=.25);d.edit('add','Tattoo');self.paint(d,(2,3,4));d.edit('opacity',32);d.edit('rename','Eyebrows');d.edit('visibility')
        with tempfile.TemporaryDirectory() as tmp:
            f=os.path.join(tmp,'face.nvpaint');d.save(f);r=LayerDocument.load(f,d.image.size);self.assertEqual(d.image.tobytes(),r.image.tobytes());self.assertEqual([l.name for l in r.layers],['Makeup','Eyebrows']);self.assertEqual(r.layer().opacity,32);self.assertFalse(r.layer().visible);self.assertEqual(r.layers[0].mask[0,0].tobytes(),d.layers[0].mask[0,0].tobytes());r.edit('visibility');self.assertNotEqual(d.image.tobytes(),r.image.tobytes());self.assertRaises(ValueError,LayerDocument.load,f,(128,128))
    def test_proxy_keeps_layers_and_masks(self):
        d=self.make((513,257));self.paint(d);self.paint(d,target='Hide',opacity=.4);d.edit('add','Lips');self.paint(d,(250,0,0));d.edit('opacity',35);p=d.proxy((256,128));self.assertEqual(p.image.tobytes(),d.image.resize((256,128),Image.Resampling.BOX).tobytes());self.assertEqual(len(p.layers),2);self.assertEqual(p.layers[0].mask[0,0].getpixel((2,2)),153);p.edit('visibility');d.edit('visibility');self.assertAlmostEqual(p.image.getpixel((2,2))[0],d.image.getpixel((4,4))[0],delta=2)
    def test_mirrored_mask_replay(self):
        d=self.make((513,257));p=MirrorProjection(UVProjection((0,0,513,257)));pts=[(100,90),(140,90)];s=(15,.6,(240,20,30),1);replay_stroke(d,p,pts,s,(256,128));d.target='Hide';replay_stroke(d,p,[(100,90)],s,(256,128));a=np.asarray(d.image);self.assertTrue(np.array_equal(a,a[:,::-1]));self.assertEqual(d.image.getpixel((100,90)),d.base.getpixel((100,90)));self.assertGreater(d.image.getpixel((135,90))[0],80)

class LayerGuiTests(unittest.TestCase):
    def setUp(self):self.addCleanup(gc.collect)
    def test_high_res_layer_workflow(self):
        import tkinter as tk
        from ftt.characters.face_paint_ui import FacePaintStudio
        from native_gl import Renderer
        from test_face_paint import fixture
        from ftt.materials.texture_import import dimensions
        try:root=tk.Tk()
        except tk.TclError:self.skipTest('No display')
        try:
            try:r=Renderer()
            except Exception as exc:self.skipTest(str(exc))
            try:
                root.models=[None,SimpleNamespace(renderer=r,preview_light=('Flat','100%','Front'),preview_materials=None,background_mode='Default')];root.front_angle=lambda mesh:0
                m,c=fixture();im=Image.new('RGBA',(2048,512),(80,100,120,177));buf=io.BytesIO();im.save(buf,format='DDS');raw=buf.getvalue();m.textures={'head':raw};applied=[]
                with ThreadPoolExecutor(1) as pool,tempfile.TemporaryDirectory() as tmp:
                    d=FacePaintStudio(root,m,SimpleNamespace(path='head.dds'),raw,range(4),'head',applied.append,pool);root.update();d.fit_uv()
                    def wait():
                        until=time.monotonic()+15
                        while (d.paint_jobs or d.job) and time.monotonic()<until:root.update();time.sleep(.015)
                        self.assertFalse(d.paint_jobs);self.assertIsNone(d.job);root.update()
                    def stroke():
                        l,t,right,b=d.uv_rectangle();e=SimpleNamespace(x=int((l+right)/2),y=int((t+b)/2));d.uv_press(e);d.uv_release();wait()
                    d.opacity.set(100);d.hardness.set(100);stroke();painted=d.doc.image.tobytes();self.assertNotEqual(painted,im.tobytes())
                    d.layer_target.set('Hide');d.select_target();stroke();self.assertNotEqual(d.doc.image.tobytes(),painted);self.assertTrue(d.doc.layer().mask)
                    d.undo();wait();self.assertEqual(d.doc.image.tobytes(),painted)
                    with patch('ftt.characters.face_paint_ui.simpledialog.askstring',return_value='Scar'):d.layer_action('add')
                    self.assertTrue(d.structure_busy);wait();self.assertEqual(d.doc.layer().name,'Scar');self.assertEqual(d.live_doc.layer().name,'Scar');d.layer_target.set('Paint');d.select_target();d.set_color('#f00000');stroke();self.assertEqual(len(d.doc.layers),2)
                    d.layer_opacity.set('25');d.layer_action('opacity');wait();self.assertEqual(d.doc.layer().opacity,25);d.layer_action('visibility');wait();self.assertFalse(d.doc.layer().visible);self.assertEqual(d.doc.image.tobytes(),painted)
                    f=os.path.join(tmp,'face.nvpaint');d.file_job('save',f);wait();self.assertTrue(os.path.isfile(f));d.layer_action('visibility');wait();self.assertNotEqual(d.doc.image.tobytes(),painted);d.file_job('open',f);wait();self.assertEqual(d.doc.image.tobytes(),painted);self.assertFalse(d.doc.layer().visible);d.apply();wait();self.assertEqual(dimensions(applied[-1]),im.size);self.assertTrue(d.close())
            finally:r.close()
        finally:root.destroy()
