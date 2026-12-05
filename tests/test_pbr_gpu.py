from release_check import ROOT
import unittest,tempfile,uuid
from pathlib import Path
import numpy as np
from ftt.materials.pbr_creator import make_maps,render,PRESETS,SHAPES,LIGHTING
from pbr_library import Library,read_pack,write_pack

class GPUPreviewTests(unittest.TestCase):
    def setUp(self):
        from native_gl import Renderer
        from ftt.materials.pbr_gpu import PBRPreview
        try:r=Renderer()
        except Exception as e:self.skipTest(str(e))
        self.addCleanup(r.close);self.r=r;self.p=PBRPreview(r);self.addCleanup(self.p.close)
    def test_shader_cpu_parity_and_state(self):
        from viewport import Camera
        r=self.r;p=self.p;cam=Camera(width=100,height=100,extent=100)
        r.begin(cam);before=r.pixel(50,50,100);fb=p.get(0x8CA6);active=p.get(0x84E0)
        for name in ('Chrome','Wood','Black plastic','Tinted glass (opaque)'):
            m=make_maps(96,name,*PRESETS[name])
            for shape in SHAPES:
                for light in LIGHTING:
                    args=dict(size=96,shape=shape,lighting=light,rotation=23,angle=-20,tiling=2,glass_study=name.startswith('Tinted'))
                    a=np.asarray(p.render(m,**args)).astype(float);b=np.asarray(render(m,**args)).astype(float)
                    self.assertLess(np.abs(a-b).mean(),1.,(name,shape,light))
        self.assertEqual(p.get(0x8CA6),fb);self.assertEqual(p.get(0x84E0),active);self.assertEqual(r.pixel(50,50,100),before)
    def test_texture_cache_and_resize(self):
        m=make_maps(96,'Wood',*PRESETS['Wood']);p=self.p
        a=p.render(m,size=96);count=p.uploads;b=p.render(m,size=192,rotation=90);self.assertEqual(p.uploads,count);self.assertEqual(b.size,(192,192));self.assertNotEqual(a.tobytes(),p.render(m,size=96,rotation=90).tobytes())

    def test_orbit_pan_zoom_all_shapes(self):
        from ftt.materials.pbr_creator import geometry
        maps=make_maps(96,'Wood',*PRESETS['Wood']);p=self.p
        for shape in SHAPES:
            with self.subTest(shape=shape):
                args=dict(size=128,shape=shape,yaw=47,pitch=24,zoom=1.15,pan_x=.14,pan_y=-.09)
                a=np.asarray(p.render(maps,**args)).astype(float);b=np.asarray(render(maps,**args)).astype(float)
                self.assertLess(np.abs(a-b).mean(),1.2)
                self.assertNotEqual(p.render(maps,size=128,shape=shape).tobytes(),a.astype('uint8').tobytes())
                self.assertTrue(geometry(128,shape,47,24,1.15,.14,-.09)[2].any())
        # A uniform cube must change silhouette with orbit, not just texture coordinates.
        a=geometry(128,'Beveled cube')[2];b=geometry(128,'Beveled cube',47,24)[2]
        self.assertGreater(np.count_nonzero(a!=b),100)
        # A torus seen from its top retains a hole.
        self.assertFalse(geometry(128,'Torus',0,38)[2][59,64])

class DedupTests(unittest.TestCase):
    def test_reimport_and_archive_preserve_variants(self):
        name,e=read_pack(ROOT.joinpath('FTT_PBR_Example_Materials_v2.zip'))[0]
        with tempfile.TemporaryDirectory() as d:
            lib=Library(Path(d)/'lib');pack=Path(d)/'pack.zip';write_pack(pack,[(name,e),(name,e)])
            a=lib.import_pack(pack);self.assertEqual((len(a),a.skipped),(1,1));b=lib.import_pack(pack);self.assertEqual((len(b),b.skipped),(0,2));self.assertEqual(lib.save(name,e),a[0]);
            # Simulate existing duplicates, and same-name intentional variant.
            dup=uuid.uuid4().hex;write_pack(lib.path(dup),[(name,e)]);variant=dict(e,scalars={**e['scalars'],'roughness_scale':.25});v=lib.save(name,variant)
            count,backup,errors=lib.consolidate();self.assertEqual(count,1);self.assertFalse(errors);self.assertTrue((backup/(dup+'.fttmat')).is_file());self.assertEqual(lib.get(v),(name,variant));self.assertEqual(len(lib.list()[0]),2);self.assertEqual(lib.consolidate()[0],0)

class GPUStudioTests(unittest.TestCase):
    def test_live_backend_toggle(self):
        import os,time
        from unittest.mock import patch
        from app import App
        from pbr_materials_ui import open_studio
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'NVF_SOFTWARE':'0'}):
            a=App(Path(d)/'settings.json');self.addCleanup(a.destroy);a.update()
            if not a.renderer:self.skipTest(a.renderer_error)
            s=open_studio(a);a.update();s.new();s.preset.set('Chrome');s.set_preset();s.redraw_preview()
            self.assertIsNotNone(s.gpu_preview,s.backend_status.get());self.assertIn('OpenGL',s.backend_status.get())
            count=s.gpu_preview.uploads;s.rotation.set(60);s.redraw_preview();self.assertEqual(count,s.gpu_preview.uploads)
            s.backend_mode.set('CPU');s.redraw_preview();self.assertTrue(s.backend_status.get().startswith('CPU preview'))
            s.backend_mode.set('Auto (OpenGL)');s.redraw_preview();self.assertIn('OpenGL',s.backend_status.get());s.destroy()

    def test_viewport_events_and_continuous_motion(self):
        import os,time
        from unittest.mock import patch
        from app import App
        from pbr_materials_ui import open_studio
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'NVF_SOFTWARE':'0'}):
            a=App(Path(d)/'settings.json');self.addCleanup(a.destroy);a.update();s=open_studio(a);a.update()
            s.new();s.preset.set('Wood');s.set_preset();s.shape.set('Beveled Cube');s.redraw_preview()
            if not s.gpu_preview:self.skipTest(s.backend_status.get())
            count=s.gpu_preview.uploads;initial=s.live_photo;uv=s.rotation.get();s.live.focus_force();a.update()
            s.live.event_generate('<ButtonPress-2>',x=100,y=100);a.update()
            for i in range(1,25):
                s.live.event_generate('<B2-Motion>',x=100+i*2,y=100+i);a.update();time.sleep(.002)
            self.assertGreater(s.orbit_yaw,0);self.assertGreater(s.orbit_pitch,0);self.assertEqual(s.rotation.get(),uv)
            self.assertIsNot(s.live_photo,initial,'Preview must redraw before release')
            s.live.event_generate('<ButtonRelease-2>',x=148,y=124);a.update()
            s.live.event_generate('<ButtonPress-1>',x=100,y=100);s.live.event_generate('<B1-Motion>',x=120,y=110,state=257);s.live.event_generate('<ButtonRelease-1>',x=120,y=110);a.update();self.assertGreater(s.pan_x,0)
            s.live.event_generate('<MouseWheel>',delta=120);a.update();self.assertGreater(s.view_zoom,1)
            s.reset_view();self.assertEqual((s.orbit_yaw,s.orbit_pitch,s.pan_x,s.pan_y,s.view_zoom),(0,0,0,0,1))
            s.auto_orbit.set(True);s.toggle_spin();deadline=time.monotonic()+.2
            while time.monotonic()<deadline:a.update();time.sleep(.005)
            self.assertGreater(s.orbit_yaw,0);self.assertEqual(s.gpu_preview.uploads,count)
            s.auto_orbit.set(False);s.toggle_spin();self.assertIsNone(s.spin_job)
            for name in ('UV Sphere','Plane','Cylinder','Beveled Cube','Torus'):
                s.shape.set(name);s.redraw_preview();self.assertIn('OpenGL',s.backend_status.get())
            s.destroy()
