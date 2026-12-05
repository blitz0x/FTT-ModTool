import gc
import io,time,unittest
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
import numpy as np
from PIL import Image
from ftt.characters.face_paint import Projection,PaintDocument
from meshes import Mesh
from viewport import Camera
from ftt.materials.texture_import import dimensions,encode_dds


def fixture(occluder=False):
    # Camera yaw=0 pitch=0 looks along +Y; front has smaller depth.
    m=Mesh([(-5,-1,-5),(5,-1,-5),(5,-1,5),(-5,-1,5),(-5,3,-5),(5,3,-5),(5,3,5),(-5,3,5)],[(0,1,2),(0,2,3),(4,5,6),(4,6,7)],[(0,.9),(.45,.9),(.45,.1),(0,.1),(.55,.9),(1,.9),(1,.1),(.55,.1)],[(0,4,'head')])
    if occluder:
        m.vertices.extend([(-1,-3,-1),(1,-3,-1),(1,-3,1),(-1,-3,1)]);m.uvs.extend([(0,0)]*4);m.faces.extend([(8,9,10),(8,10,11)]);m.parts.append((4,2,None))
    c=Camera(width=320,height=320,yaw=0,pitch=0,extent=14,zoom=1.4,exaggeration=1)
    return m,c

class PaintingTests(unittest.TestCase):
    def setUp(self):self.addCleanup(gc.collect)
    def test_visible_surface_and_occlusion(self):
        m,c=fixture();p=Projection(m,c,range(4));d=PaintDocument(Image.new('RGBA',(512,512),(80,100,120,177)))
        self.assertTrue(d.dab(p.coverage(160,160,32,.5,d.image.size),(220,10,30),1));d.finish()
        arr=np.asarray(d.image);self.assertTrue((arr[:,:256,0]>80).any());self.assertTrue((arr[:,256:,0]==80).all());self.assertTrue((arr[:,:,3]==177).all());self.assertGreater(arr[256,115,0],180)
        self.assertTrue(d.undo());self.assertEqual(d.image.getpixel((115,256)),(80,100,120,177));self.assertTrue(d.redo());self.assertGreater(d.image.getpixel((115,256))[0],180)
        m,c=fixture(True);p=Projection(m,c,range(4));self.assertIsNone(p.hit_uv(160,160));self.assertFalse(p.coverage(160,160,4,1,(512,512)))
    def test_rotation_and_zoom(self):
        m,c=fixture();c.yaw=180;p=Projection(m,c,range(4));self.assertGreater(p.hit_uv(160,160)[0],.55);self.assertIsNone(p.hit_uv(0,0));c.zoom=2;p=Projection(m,c,range(4));self.assertGreater(p.hit_uv(160,160)[0],.55)
    def test_history_and_resolution(self):
        m,c=fixture();p=Projection(m,c,range(4));d=PaintDocument(Image.new('RGBA',(2048,1024),(80,100,120,177)))
        for x in (150,180):d.begin();d.dab(p.coverage(x,160,20,.3,d.image.size),(240,0,20),.5);d.finish()
        self.assertEqual(len(d.undo_stack),2);d.undo();self.assertEqual(d.revision,1);d.undo();self.assertEqual(d.revision,0);d.redo();self.assertEqual(d.revision,1)
        d.begin();d.dab(p.coverage(170,160,20,.5,d.image.size),(0,200,20),1);d.finish();self.assertFalse(d.redo());self.assertEqual(dimensions(encode_dds(d.image)),(2048,1024))
    def test_rendered_brush_matches_screen_location(self):
        from native_gl import Renderer
        from ftt.characters.face_paint_ui import preview_dds
        try:r=Renderer()
        except Exception as e:self.skipTest(str(e))
        try:
            m,c=fixture();c.preview_light=('Flat','100%','Front');d=PaintDocument(Image.new('RGBA',(256,256),(25,25,25,255)))
            d.dab(Projection(m,c,range(4)).coverage(125,110,14,.8,d.image.size),(240,20,20),1);d.finish();m.textures={'head':preview_dds(d.image)[0]};r.textured=True;r.begin(c);r.draw(m)
            pixel=r.pixel(125,110,c.height);other=r.pixel(125,210,c.height);self.assertGreater(pixel&255,150);self.assertLess(other&255,50)
        finally:r.close()

    def test_modeless_studio_apply_twice(self):
        import tkinter as tk
        from ftt.characters.face_paint_ui import FacePaintStudio
        from native_gl import Renderer
        try:root=tk.Tk()
        except tk.TclError:self.skipTest('No display')
        try:
            try:renderer=Renderer()
            except Exception as exc:self.skipTest(str(exc))
            try:
                root.models=[None,SimpleNamespace(renderer=renderer,preview_light=('Flat','100%','Front'),preview_materials=None,background_mode='Default')];root.front_angle=lambda mesh:0
                m,c=fixture();raw=encode_dds(Image.new('RGBA',(256,256),(80,100,120,255)));m.textures={'head':raw};applied=[]
                with ThreadPoolExecutor(1) as pool:
                    d=FacePaintStudio(root,m,SimpleNamespace(path='head.dds'),raw,range(4),'head',applied.append,pool);root.update();self.assertIsNone(d.grab_current());self.assertEqual(d.mesh.textures['head'],raw)
                    for i in range(2):
                        x,y=d.canvas.winfo_width()//2,d.canvas.winfo_height()//2;event=SimpleNamespace(x=x+25*i,y=y)
                        d.press(event);d.release();root.update();self.assertFalse(d.apply_btn.instate(['disabled']));d.apply();deadline=time.monotonic()+10
                        while d.job and time.monotonic()<deadline:root.update();time.sleep(.02)
                        self.assertIsNone(d.job);self.assertEqual(len(applied),i+1);self.assertEqual(dimensions(applied[-1]),(256,256));self.assertNotEqual(applied[-1],raw)
                    self.assertNotEqual(applied[0],applied[1]);self.assertEqual(d.saved_revision,d.doc.revision);d.close();root.update()
            finally:renderer.close()
        finally:root.destroy()

class ResponsivePaintingTests(unittest.TestCase):
    def setUp(self):self.addCleanup(gc.collect)
    def test_continuous_brush_and_constant_opacity(self):
        m,c=fixture();p=Projection(m,c,range(4));im=Image.new('RGBA',(512,512),(80,100,120,177));a=PaintDocument(im);b=PaintDocument(im)
        a.begin();a.dab(p.segment(125,160,195,160,14,.5,im.size),(240,20,30),.5);a.finish()
        b.begin()
        for x in range(125,195,5):b.dab(p.segment(x,160,x+5,160,14,.5,im.size),(240,20,30),.5)
        b.finish();self.assertTrue(np.array_equal(np.asarray(a.image),np.asarray(b.image)))
        self.assertEqual(max(np.asarray(a.image)[:,:,0].ravel()),160);self.assertEqual(np.asarray(a.image)[:,:,3].min(),177)
        self.assertIsNotNone(a.take_dirty());self.assertIsNone(a.take_dirty());self.assertTrue(a.undo());self.assertIsNotNone(a.take_dirty());self.assertTrue(a.redo());self.assertTrue(np.array_equal(np.asarray(a.image),np.asarray(b.image)))
    def test_live_texture_updates_without_reupload(self):
        from native_gl import Renderer,LiveTexture
        try:r=Renderer()
        except Exception as e:self.skipTest(str(e))
        try:
            m,c=fixture();c.preview_light=('Flat','100%','Front');im=Image.new('RGBA',(256,256),(25,25,25,255));live=LiveTexture(im);m.live_textures={'head':live};r.begin(c);r.draw(m);before=r.texture_uploads;name=r.textures[('live','head')]
            d=PaintDocument(im);d.dab(Projection(m,c,range(4)).coverage(125,110,14,.8,im.size),(240,20,20),1);d.finish();live.update(d.image,d.take_dirty());r.begin(c);r.draw(m)
            self.assertEqual(r.texture_uploads,before);self.assertEqual(r.textures[('live','head')],name);self.assertIsNone(live.dirty);self.assertGreater(r.pixel(125,110,c.height)&255,150);self.assertLess(r.pixel(125,210,c.height)&255,50)
            r.forget_live_texture('head');self.assertNotIn(('live','head'),r.textures);r.begin(c);r.draw(m);self.assertGreater(r.pixel(125,110,c.height)&255,150);self.assertEqual(r.GetError(),0)
        finally:r.close()
    def test_worker_stroke_matches_full_resolution_reference(self):
        from ftt.characters.face_paint import replay_stroke
        m,c=fixture(True);p=Projection(m,c,range(4));im=Image.new('RGBA',(2048,1024),(80,100,120,177));a=PaintDocument(im);b=PaintDocument(im);points=[(120,150),(145,160),(175,165),(200,175)];settings=(12,.4,(240,20,20),.45)
        a.begin();last=points[0]
        for point in points:a.dab(p.segment(*last,*point,12,.4,im.size),settings[2],settings[3]);last=point
        a.finish();proxy=replay_stroke(b,p.worker_copy(),points,settings,(1024,512));self.assertEqual(a.image.tobytes(),b.image.tobytes());self.assertEqual(proxy.size,(1024,512));self.assertTrue(b.undo());self.assertEqual(b.image.tobytes(),im.tobytes());self.assertTrue(b.redo());self.assertEqual(b.image.tobytes(),a.image.tobytes())
    def test_high_res_gui_keeps_painting_while_worker_busy(self):
        import tkinter as tk
        import threading
        from unittest.mock import patch
        from ftt.characters.face_paint_ui import FacePaintStudio
        from native_gl import Renderer
        try:root=tk.Tk()
        except tk.TclError:self.skipTest('No display')
        gate=threading.Event()
        try:
            try:r=Renderer()
            except Exception as exc:self.skipTest(str(exc))
            try:
                root.models=[None,SimpleNamespace(renderer=r,preview_light=('Flat','100%','Front'),preview_materials=None,background_mode='Default')];root.front_angle=lambda mesh:0
                m,c=fixture();im=Image.new('RGBA',(2048,512),(80,100,120,255));buf=io.BytesIO();im.save(buf,format='DDS');raw=buf.getvalue();m.textures={'head':raw};applied=[]
                with ThreadPoolExecutor(1) as pool:
                    d=FacePaintStudio(root,m,SimpleNamespace(path='head.dds'),raw,range(4),'head',applied.append,pool);root.update();self.assertTrue(d.high_res);self.assertEqual(d.live_doc.image.size,(1024,256))
                    old=d.replay_full
                    def blocked(*args):
                        if not gate.wait(5):raise RuntimeError('worker timeout')
                        return old(*args)
                    with patch.object(d,'replay_full',blocked):
                        for i in range(2):
                            x,y=d.canvas.winfo_width()//2+i*35,d.canvas.winfo_height()//2
                            d.press(SimpleNamespace(x=x,y=y));d.move(SimpleNamespace(x=x+10,y=y+15));d.release();root.update()
                        self.assertEqual(len(d.paint_jobs),2);self.assertEqual(d.doc.revision,0);self.assertTrue(d.apply_btn.instate(['disabled']));self.assertTrue(d.undo_btn.instate(['disabled']));d.apply();self.assertFalse(applied);self.assertNotEqual(d.live_doc.image.getextrema()[0],(80,80))
                        gate.set();deadline=time.monotonic()+12
                        while d.paint_jobs and time.monotonic()<deadline:root.update();time.sleep(.02)
                        self.assertFalse(d.paint_jobs);self.assertEqual(d.doc.revision,2);self.assertFalse(d.apply_btn.instate(['disabled']));self.assertEqual(d.live_doc.image.tobytes(),d.doc.image.resize(d.preview_size,Image.Resampling.BOX).tobytes())
                    d.undo();deadline=time.monotonic()+12
                    while d.paint_jobs and time.monotonic()<deadline:root.update();time.sleep(.02)
                    self.assertEqual(d.doc.revision,1);d.redo();deadline=time.monotonic()+12
                    while d.paint_jobs and time.monotonic()<deadline:root.update();time.sleep(.02)
                    self.assertEqual(d.doc.revision,2);d.apply();deadline=time.monotonic()+15
                    while d.job and time.monotonic()<deadline:root.update();time.sleep(.02)
                    self.assertIsNone(d.job);self.assertEqual(dimensions(applied[0]),im.size);d.close();root.update()
            finally:gate.set();r.close()
        finally:root.destroy()

class UVAndMirrorTests(unittest.TestCase):
    def setUp(self):self.addCleanup(gc.collect)
    def test_uv_continuous_stroke_and_mirror_odd_width(self):
        from ftt.characters.face_paint import UVProjection,MirrorProjection
        size=(301,259);p=UVProjection((20,10,321,269));m=MirrorProjection(p);d=PaintDocument(Image.new('RGBA',size,(80,100,120,177)))
        d.begin();d.dab(m.segment(90,95,110,115,16,.5,size),(240,20,30),.5);d.finish();a=np.asarray(d.image)
        self.assertTrue(np.array_equal(a,a[:,::-1]));self.assertEqual(a[:,:,0].max(),160);self.assertGreater(a[95,75,0],80);self.assertTrue((a[:,:,3]==177).all())
        self.assertTrue(d.undo());self.assertEqual(d.image.getextrema()[0],(80,80));self.assertTrue(d.redo());self.assertTrue(np.array_equal(a,np.asarray(d.image)))
    def test_custom_axis_clipped_and_no_double_opacity(self):
        from ftt.characters.face_paint import UVProjection,MirrorProjection
        size=(300,220);p=MirrorProjection(UVProjection((0,0,300,220)),.4);d=PaintDocument(Image.new('RGBA',size,(80,100,120,177)))
        d.begin();d.dab(p.segment(30,60,120,60,14,1,size),(240,20,30),.5);d.finish();a=np.asarray(d.image)
        self.assertTrue(np.array_equal(a[:,:240],a[:,:240][:,::-1]));self.assertTrue((a[:,240:,0]==80).all());self.assertEqual(a[:,:,0].max(),160)
        # Mirroring outside the texture is clipped, not wrapped.
        d.begin();d.dab(p.segment(280,120,280,120,10,1,size),(240,20,30),1);d.finish();self.assertEqual(d.image.getpixel((0,120))[0],80);self.assertEqual(d.image.getpixel((280,120))[0],240)
    def test_mirror_head_projection_and_worker(self):
        from ftt.characters.face_paint import MirrorProjection,replay_stroke
        m,c=fixture();p=MirrorProjection(Projection(m,c,range(4)));size=(2048,1024);im=Image.new('RGBA',size,(80,100,120,177));d=PaintDocument(im)
        replay_stroke(d,p.worker_copy(),[(130,160),(150,165)],(18,.4,(240,20,30),.6),(1024,512));a=np.asarray(d.image);self.assertTrue(np.array_equal(a,a[:,::-1]));self.assertGreater(a[:,:1024,0].max(),80);self.assertTrue(d.undo());self.assertEqual(d.image.tobytes(),im.tobytes())
    def test_uv_gui_zoom_pick_and_high_res_apply(self):
        import tkinter as tk
        from ftt.characters.face_paint_ui import FacePaintStudio
        from native_gl import Renderer
        try:root=tk.Tk()
        except tk.TclError:self.skipTest('No display')
        try:
            try:r=Renderer()
            except Exception as exc:self.skipTest(str(exc))
            try:
                root.models=[None,SimpleNamespace(renderer=r,preview_light=('Flat','100%','Front'),preview_materials=None,background_mode='Default')];root.front_angle=lambda mesh:0
                m,c=fixture();im=Image.new('RGBA',(2048,1024),(80,100,120,177));buf=io.BytesIO();im.save(buf,format='DDS');raw=buf.getvalue();m.textures={'head':raw};applied=[]
                with ThreadPoolExecutor(1) as pool:
                    d=FacePaintStudio(root,m,SimpleNamespace(path='head.dds'),raw,range(4),'head',applied.append,pool);root.update();d.fit_uv();d.symmetry.set(True);d.set_color('#f0141e');d.opacity.set(100);d.radius.set(9)
                    l,t,right,b=d.uv_rectangle();x=int(l+(right-l)*.25);y=int(t+(b-t)*.5);e=SimpleNamespace(x=x,y=y,delta=120);before=UVProjection_for_test(d,x,y);d.zoom_uv(e);after=UVProjection_for_test(d,x,y);self.assertAlmostEqual(before[0],after[0]);self.assertAlmostEqual(before[1],after[1]);d.uv_press(e);d.uv_move(SimpleNamespace(x=x+10,y=y));d.uv_release();root.update()
                    self.assertTrue(d.paint_jobs);self.assertFalse(d.apply_btn.instate(['!disabled']));deadline=time.monotonic()+10
                    while d.paint_jobs and time.monotonic()<deadline:root.update();time.sleep(.02)
                    self.assertFalse(d.paint_jobs);a=np.asarray(d.doc.image);self.assertTrue(np.array_equal(a,a[:,::-1]));self.assertGreater(a[:,:,0].max(),80);self.assertTrue((a[:,:,3]==177).all());self.assertEqual(d.doc.revision,1)
                    d.tool.set('Pick color');d.uv_press(e);self.assertEqual(d.tool.get(),'Paint');self.assertNotEqual(d.color,'#506478');d.undo();deadline=time.monotonic()+10
                    while d.paint_jobs and time.monotonic()<deadline:root.update();time.sleep(.02)
                    self.assertEqual(d.doc.image.tobytes(),im.tobytes());d.redo();deadline=time.monotonic()+10
                    while d.paint_jobs and time.monotonic()<deadline:root.update();time.sleep(.02)
                    self.assertEqual(d.doc.revision,1);d.apply();deadline=time.monotonic()+15
                    while d.job and time.monotonic()<deadline:root.update();time.sleep(.02)
                    self.assertEqual(dimensions(applied[0]),im.size);d.close();root.update()
            finally:r.close()
        finally:root.destroy()

def UVProjection_for_test(d,x,y):
    from ftt.characters.face_paint import UVProjection
    return UVProjection(d.uv_rectangle()).hit_uv(x,y)
