import gc,io,os,tempfile,time,unittest
from dataclasses import replace
from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image,ImageChops
from ftt.materials.paint_presets import PRESETS,Stamp,render_mask
from ftt.materials.paint_layers import LayerDocument,MAX_LAYERS
from ftt.materials.texture_import import dimensions

class PresetTests(unittest.TestCase):
    def test_all_presets_nonempty_and_transformed(self):
        for name,(color,scale,opacity) in PRESETS.items():
            with self.subTest(name=name):
                s=Stamp(name,(40,20,10),scale,0,opacity);m=render_mask(s,1024)
                self.assertEqual(m.width,round(scale*1024));self.assertGreater(m.getextrema()[1],0);self.assertLessEqual(m.getextrema()[1],round(255*opacity/100))
                self.assertEqual(render_mask(replace(s,angle=90),1024).size,m.size[::-1])
    def test_stamp_layer_alpha_undo_and_save(self):
        im=Image.new('RGBA',(513,349),(180,125,80,123));d=LayerDocument(im);s=Stamp('Tattoo / Star',(0,0,0),.15,30,80)
        self.assertTrue(d.stamp(s,(.25,.52)));self.assertEqual(len(d.layers),2);self.assertEqual(d.layer().name,'Star');self.assertEqual(len(d.undo_stack),1)
        a=np.asarray(d.image);self.assertTrue((a[:,:,3]==123).all());self.assertTrue((a[:,:,0]<180).any());self.assertTrue((a[:,257:,0]==180).all());painted=d.image.tobytes();self.assertTrue(d.undo());self.assertEqual(d.image.tobytes(),im.tobytes());self.assertEqual(len(d.layers),1);self.assertTrue(d.redo());self.assertEqual(d.image.tobytes(),painted)
        d.selected=d.layers[-1].uid;d.edit('opacity',0);self.assertEqual(d.image.tobytes(),im.tobytes());d.undo()
        with tempfile.TemporaryDirectory() as tmp:
            path=os.path.join(tmp,'test.nvpaint');d.save(path);q=LayerDocument.load(path,im.size);self.assertEqual(q.image.tobytes(),painted);self.assertEqual(q.layer().name,'Star')
    def test_mirrored_asymmetric_stamp_and_overlap(self):
        im=Image.new('RGBA',(512,512),(200,150,100,255));s=Stamp('Makeup / Winged eyeliner',(0,0,0),.18,25,50);d=LayerDocument(im);d.stamp(s,(.25,.5),.5)
        a=np.asarray(d.image);self.assertTrue(np.array_equal(a,a[:,::-1]));self.assertEqual(len(d.layers),2);self.assertEqual(len(d.undo_stack),1)
        q=LayerDocument(im);q.stamp(s,(.5,.5),.5);self.assertGreaterEqual(np.asarray(q.image)[:,:,0].min(),100)
        q=LayerDocument(im);self.assertTrue(q.stamp(s,(0,0),.5));self.assertGreaterEqual(np.asarray(q.image)[:,:,0].min(),100)
    def test_invalid_and_limit_atomic(self):
        d=LayerDocument(Image.new('RGBA',(256,256),'white'));s=Stamp('Tattoo / Star',(0,0,0),.1)
        for bad in (replace(s,scale=float('nan')),replace(s,angle=181),replace(s,opacity=0),replace(s,name='x')):
            with self.assertRaises(ValueError):d.stamp(bad,(.5,.5))
        self.assertEqual(d.revision,0);self.assertEqual(len(d.layers),1)
        for i in range(MAX_LAYERS-1):d.edit('add',str(i))
        with self.assertRaises(ValueError):d.stamp(s,(.5,.5))
        self.assertEqual(len(d.layers),MAX_LAYERS)
    def test_high_res_proxy(self):
        d=LayerDocument(Image.new('RGBA',(2048,1024),(190,120,100,120)));d.stamp(Stamp('Scar / Jagged cut',(30,20,10),.11,45,90),(.51,.49));q=d.proxy((1024,512));self.assertEqual(q.image.tobytes(),d.image.resize(q.image.size,Image.Resampling.BOX).tobytes());self.assertEqual(q.layer().name,'Jagged cut')

class PresetGuiTests(unittest.TestCase):
    def setUp(self):self.addCleanup(gc.collect)
    def test_gui_high_res_both_views_and_export(self):
        import tkinter as tk
        from native_gl import Renderer
        from ftt.characters.face_paint_ui import FacePaintStudio
        from test_face_paint import fixture
        from unittest.mock import patch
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
                        deadline=time.monotonic()+15
                        while (d.paint_jobs or d.job) and time.monotonic()<deadline:root.update();time.sleep(.015)
                        self.assertFalse(d.paint_jobs);self.assertIsNone(d.job);root.update()
                    d.open_presets();root.update();p=d.preset_window;p.name.set('Tattoo / Crescent');p.defaults();p.angle.set('30');p.scale.set('9');p.arm();root.update();self.assertEqual(d.tool.get(),'Stamp');self.assertEqual(d.stamp_spec.angle,30)
                    l,t,right,bottom=d.uv_rectangle();d.uv_press(SimpleNamespace(x=int(l+(right-l)*.7),y=int(t+(bottom-t)*.4)));wait();self.assertEqual(len(d.doc.layers),2);self.assertEqual(d.live_doc.layer().name,'Crescent');first=d.doc.image.tobytes()
                    x,y=d.canvas.winfo_width()//2,d.canvas.winfo_height()//2;self.assertIsNotNone(d.project().hit_uv(x,y));d.press(SimpleNamespace(x=x,y=y));wait();self.assertEqual(len(d.doc.layers),3);second=d.doc.image.tobytes();self.assertNotEqual(first,second)
                    d.undo();wait();self.assertEqual(d.doc.image.tobytes(),first);d.redo();wait();self.assertEqual(d.doc.image.tobytes(),second);d.apply();wait();self.assertEqual(dimensions(applied[-1]),im.size)
                    with patch('ftt.characters.face_paint_ui.messagebox.askyesno',return_value=True):self.assertTrue(d.close())
            finally:r.close()
        finally:root.destroy()
