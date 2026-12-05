import gc,io,time,unittest
from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image
from ftt.materials.paint_layers import LayerDocument, TransferBrush
from ftt.characters.face_paint import UVProjection, replay_stroke

class TransferTests(unittest.TestCase):
    def gradient(self,size=(384,128)):
        w,h=size;a=np.empty((h,w,4),np.uint8);a[:,:,:3]=np.arange(w)[None,:,None]%251;a[:,:,3]=177
        return Image.fromarray(a)
    def test_clone_frozen_source_and_history(self):
        im=self.gradient();d=LayerDocument(im);m=np.ones((128,128),np.float32);brush=TransferBrush('Clone',-128/384,0)
        d.begin();d.dab({(1,0):m},brush,1);d.dab({(2,0):m},brush,1);d.finish()
        a=np.asarray(d.image);b=np.asarray(im);np.testing.assert_array_equal(a[:,128:256],b[:,:128]);np.testing.assert_array_equal(a[:,256:],b[:,128:256]);self.assertEqual(len(d.undo_stack),1);self.assertTrue(d.undo());self.assertEqual(d.image.tobytes(),im.tobytes());d.redo();np.testing.assert_array_equal(np.asarray(d.image),a)
    def test_clipping_and_alpha(self):
        im=self.gradient();d=LayerDocument(im);d.begin();d.dab({(0,0):np.ones((128,128),np.float32)},TransferBrush('Clone',-32/384,0),1);d.finish();a=np.asarray(d.image);b=np.asarray(im);np.testing.assert_array_equal(a[:,:32],b[:,:32]);np.testing.assert_array_equal(a[:,32:128],b[:,:96]);self.assertTrue((a[:,:,3]==177).all())
    def test_heal_retains_destination_tone_and_source_detail(self):
        a=np.zeros((256,512,4),np.uint8);a[:,:,:3]=180;a[:,:256,:3]=65+20*(np.arange(256)[None,:,None]%2);a[:,:,3]=211;im=Image.fromarray(a);d=LayerDocument(im);d.begin();d.dab({(3,0):np.ones((128,128),np.float32)},TransferBrush('Heal',-.5,0),1);d.finish();v=np.asarray(d.image);patch=v[10:100,400:480,0];self.assertAlmostEqual(float(patch.mean()),180,delta=2);self.assertGreater(float(patch.std()),7);self.assertTrue((v[:,:,3]==211).all());self.assertEqual(d.base.tobytes(),im.tobytes())
    def test_replay_matches_incremental_with_overlap(self):
        im=self.gradient((513,257));d=LayerDocument(im);r=LayerDocument(im);p=UVProjection((0,0,513,257));points=[(180,100),(250,110),(340,110),(400,120)]
        for mode in ('Clone','Heal'):
            b=TransferBrush(mode,-.25,0);s=(32,.6,b,.8);d.begin();last=points[0]
            for q in points:d.dab(p.segment(*last,*q,32,.6,im.size),b,.8);last=q
            d.finish();replay_stroke(r,p,points,s,None);self.assertEqual(d.image.tobytes(),r.image.tobytes())
    def test_mask_guard(self):
        d=LayerDocument(self.gradient());d.target='Hide';d.begin();self.assertRaises(ValueError,d.dab,{(0,0):np.ones((128,128))},TransferBrush('Clone',0,0),1);d.abort();self.assertFalse(d.layer().mask)

class TransferGuiTests(unittest.TestCase):
    def test_cross_view_source_and_high_res_export(self):
        self.addCleanup(gc.collect)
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
                m,c=fixture();a=np.full((512,2048,4),177,np.uint8);a[:,:,:3]=80;a[:,1200:1700,:3]=210;im=Image.fromarray(a);buf=io.BytesIO();im.save(buf,format='DDS');raw=buf.getvalue();m.textures={'head':raw};applied=[]
                with ThreadPoolExecutor(1) as pool:
                    d=FacePaintStudio(root,m,SimpleNamespace(path='head.dds'),raw,range(4),'head',applied.append,pool);root.update();d.fit_uv();d.radius.set(12);d.opacity.set(100);d.hardness.set(100)
                    def wait():
                        until=time.monotonic()+15
                        while (d.paint_jobs or d.job) and time.monotonic()<until:root.update();time.sleep(.015)
                        self.assertFalse(d.paint_jobs);self.assertIsNone(d.job);root.update()
                    l,t,rr,b=d.uv_rectangle();d.arm_source();d.uv_press(SimpleNamespace(x=int(l+.7*(rr-l)),y=int(t+.5*(b-t))));self.assertIsNotNone(d.clone_source);self.assertEqual(d.tool.get(),'Clone');d.symmetry.set(True)
                    x,y=d.canvas.winfo_width()//2,d.canvas.winfo_height()//2;uv=d.project().hit_uv(x,y);self.assertIsNotNone(uv);d.press(SimpleNamespace(x=x,y=y));d.release();wait();self.assertGreater(d.doc.image.getpixel((int(uv[0]*2048),int(uv[1]*512)))[0],180);d.undo();wait();self.assertEqual(d.doc.image.tobytes(),im.tobytes());d.redo();wait();d.apply();wait();self.assertEqual(dimensions(applied[-1]),im.size);d.destroy()
            finally:r.close()
        finally:root.destroy()
