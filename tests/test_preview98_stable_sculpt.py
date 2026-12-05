import unittest, math
from unittest.mock import patch
from core import World
from viewport import TerrainView,terrain_sample_step
from gpu_view import terrain_mesh
from terrain_visual import material_meshes
from native_gl import Renderer
from terrain_sculpt import dab
from paged_terrain import page_world
from terrain_render_fast import np,terrain_colors,client_arrays

class StableSculpt(unittest.TestCase):
    def setup_world(self,paged=False):
        w=World(size=8 if paged else 4,relief=0)
        if paged:page_world(w)
        v=TerrainView();v.reset(w);v.camera.width=1200;v.camera.height=800;v.camera.pitch=90;v.camera.yaw=0
        w.paint={str(j*w.n+i):{'257':128} for j in range(60,85) for i in range(60,85)}
        def color(z):
            lo,span=color.terrain_range;t=(z-lo)/span
            return '#%02x%02x%02x'%tuple(max(0,min(255,int(a+b*t))) for a,b in ((58,135),(72,103),(66,65)))
        def draw():
            lo,hi=v.elevation_bounds(w);color.terrain_range=(lo/8,max(1,(hi-lo)/8))
            return terrain_mesh(w,v.camera,color,v.bounds,v.terrain_cache,{},interactive=v.sculpting,weights_cache=v.terrain_weights_cache,layout_cache=v.terrain_layout_cache,sampling_state=v.terrain_sampling)
        return w,v,draw,color
    def test_same_topology_and_untouched_heights_through_stroke(self):
        for paged in (False,True):
            with self.subTest(paged=paged):
                w,v,draw,_=self.setup_world(paged);before=draw();self.assertTrue(before.faces)
                p=(8192,8192);bounds=[];dab(w,p,'Raise',8,20,changed_bounds=bounds);v.sculpt_changed(w,bounds,(56,56,72,72))
                during=draw();self.assertIs(before.faces,during.faces);self.assertIs(before.paint_weights,during.paint_weights);self.assertIsNot(before.vertices,during.vertices)
                for a,b in zip(before.vertices,during.vertices):
                    self.assertEqual(a[:2],b[:2]);self.assertEqual(b[2],w.heights[b[1]//128][b[0]//128]*8)
                    if math.hypot(a[0]-p[0],a[1]-p[1])>=8*128:self.assertEqual(a,b)
                self.assertTrue(v.end_sculpt());after=draw();self.assertEqual(during.vertices,after.vertices);self.assertEqual(during.faces,after.faces)
                self.assertNotEqual(before.vertices,during.vertices)
    def test_resolution_does_not_switch_when_bounds_expand(self):
        w,v,_,_=self.setup_world();cam=v.camera
        for budget in (48,128):
            state={};a=terrain_sample_step(cam,w,budget,budget,state);b=terrain_sample_step(cam,w,budget+1,budget,state);self.assertEqual(a,b)
            cam.zoom*=2;self.assertGreater(terrain_sample_step(cam,w,budget+1,budget,state),a)
    def test_material_topology_reuse_and_paint_invalidation(self):
        w,v,draw,_=self.setup_world();m=draw();raw=b'example';materials={256:('base',raw),257:('paint',raw)};old=material_meshes(m,w,256,materials,{})
        bounds=[];dab(w,(8192,8192),'Raise',8,20,changed_bounds=bounds);v.sculpt_changed(w,bounds,(56,56,72,72));new=draw();layers=material_meshes(new,w,256,materials,{})
        for a,b in zip(old,layers):
            self.assertIs(a.faces,b.faces);self.assertIs(a.uvs,b.uvs);self.assertIs(b.vertices,new.vertices);self.assertIs(b.lighting_source,new);self.assertIs(a.vertices,m.vertices)
        w.paint.clear();v.invalidate_paint();clean=draw();self.assertFalse(clean.material_ids);self.assertEqual(len(material_meshes(clean,w,256,materials,{})),1)
    @unittest.skipIf(np is None,'optional NumPy unavailable')
    def test_fast_colors_and_normals_match_scalar(self):
        from landscape import vertex_color
        from meshes import Mesh
        w,v,draw,color=self.setup_world();bounds=[];dab(w,(8192,8192),'Raise',8,20,changed_bounds=bounds);v.sculpt_changed(w,bounds);m=draw()
        expected=[tuple(int(c[k:k+2],16)/255 for k in (1,3,5)) for c in (vertex_color(w,x//128,y//128,color(z/8),{},weights=weights) for (x,y,z),weights in zip(m.vertices,m.paint_weights))]
        np.testing.assert_array_equal(m.colors,expected)
        scalar=Mesh(m.vertices,m.faces);np.testing.assert_allclose(Renderer.lighting(m),Renderer.lighting(scalar),rtol=1e-13,atol=1e-13)
        with patch('terrain_render_fast.np',None):self.assertIsNone(terrain_colors(m,color,{}))
    @unittest.skipIf(np is None,'optional NumPy unavailable')
    def test_client_arrays_exact_layout(self):
        w,v,draw,_=self.setup_world();m=draw();p,uv,col,idx=client_arrays(m,Renderer.lighting(m),1)
        self.assertEqual(len(p),3*len(m.vertices));self.assertEqual(len(col),4*len(m.vertices));self.assertEqual(list(idx[:6]),[i for f in m.faces[:2] for i in f]);self.assertEqual(list(uv[:4]),[0.,0.,0.,0.])
        self.assertEqual(col[3],1.)

class StableViewport(unittest.TestCase):
    def test_real_gl_stroke_and_release(self):
        from app import App
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from types import SimpleNamespace
        with TemporaryDirectory() as folder,patch.dict('os.environ',{'NVF_SOFTWARE':'0'}):
            a=App(Path(folder)/'settings.json');self.addCleanup(a.destroy);a.update()
            if not a.renderer:self.skipTest(a.renderer_error)
            a.locations.create_exterior('Stable sculpt','StableSculpt',4,42,0);a.update();a.view.camera.pitch=90;a.view.camera.yaw=0
            a.tool.set('Raise');a.coords=lambda e:(8192,8192);a.brush.set('8');a.strength.set('4');a.redraw()
            self.assertIsNotNone(a.view.gpu_scene,a.view.gpu_error);self.assertFalse(a.view.gpu_error)
            before=a.view.gpu_terrain;self.assertTrue(before.faces)
            a.click(SimpleNamespace(x=100,y=100,state=0));a.redraw()
            self.assertIsNotNone(a.view.gpu_scene,a.view.gpu_error);self.assertFalse(a.view.gpu_error)
            during=a.view.gpu_terrain;self.assertEqual(during.faces,before.faces);self.assertNotEqual(during.vertices,before.vertices)
            for _ in range(4):a.sculpt((8192,8192));a.redraw();self.assertFalse(a.view.gpu_error)
            during=a.view.gpu_terrain;a.end_stroke();a.redraw();after=a.view.gpu_terrain
            self.assertEqual(during.vertices,after.vertices);self.assertEqual(during.faces,after.faces);self.assertFalse(a.view.gpu_error)
            a.undo_action();a.redraw();self.assertEqual(a.view.gpu_terrain.vertices,before.vertices)
            a.redo_action();a.redraw();self.assertEqual(a.view.gpu_terrain.vertices,after.vertices)
