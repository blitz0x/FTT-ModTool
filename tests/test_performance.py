import unittest, os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from core import World
from viewport import Camera, TerrainView
from gpu_view import terrain_mesh
from native_gl import Renderer
from meshes import Mesh

class PerformanceTests(unittest.TestCase):
    def test_terrain_cache_reuses_mesh_and_invalidates(self):
        w=World(size=2,relief=0);v=TerrainView();v.reset(w);c=v.camera;c.width=900;c.height=650
        def color(z):return '#657564'
        b=v.elevation_bounds(w);a=terrain_mesh(w,c,color,b,v.terrain_cache);c.orbit(4,1)
        self.assertIs(a,terrain_mesh(w,c,color,b,v.terrain_cache))
        w.heights[16][16]+=4;v.invalidate_terrain();b=v.elevation_bounds(w);m=terrain_mesh(w,c,color,b,v.terrain_cache)
        self.assertIsNot(a,m);self.assertIn((2048,2048,544),m.vertices)
        w2=World(size=2,relief=0);v.elevation_bounds(w2);self.assertFalse(v.terrain_cache)
    def test_gpu_buffers_reused_and_pick(self):
        try:r=Renderer()
        except Exception as e:self.skipTest(str(e))
        self.addCleanup(r.close)
        if not r.vbo:self.skipTest('Buffer extension unavailable')
        c=Camera(width=100,height=100,extent=100,exaggeration=1,pitch=85,yaw=0)
        m=Mesh([(-50,-50,0),(50,-50,0),(0,50,0)],[(0,1,2)])
        r.begin(c,pick=True);r.draw(m,pick=7);self.assertEqual(r.pixel(50,50,100),7)
        ids=r.buffers[id(m)];r.begin(c,pick=True);r.draw(m,pick=3);self.assertEqual(r.pixel(50,50,100),3);self.assertEqual(ids,r.buffers[id(m)]);self.assertEqual(r.GetError(),0)
        r.release_buffers(id(m));self.assertNotIn(id(m),r.buffers)
    def test_maximize_and_coalesced_redraw(self):
        from app import App
        with TemporaryDirectory() as t,patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            app=App(Path(t)/'settings.json')
            try:
                from workflows import WORLD
                self.assertTrue(app.new_named_project("Performance",Path(t)));self.assertTrue(app.locations.create_exterior("Outside","PerformanceOutdoor",1,42,0));app.select_workflow(WORLD);app.update();app.redraw()
                with patch('app.sys.platform','win32'),patch.object(app,'state') as state:app.maximize_window();state.assert_called_once_with('zoomed')
                app.request_redraw();a=app.redraw_timer;app.request_redraw();self.assertEqual(a,app.redraw_timer)
                app.redraw();self.assertIsNone(app.redraw_timer)
                self.assertEqual(app.view.active_backend,'CPU / Tk software')
            finally:app.destroy()

    def test_padded_region_reuse(self):
        w=World(size=8,relief=0);v=TerrainView();v.reset(w);c=v.camera
        c.width=1100;c.height=700;c.zoom=8
        b=v.elevation_bounds(w);color=lambda _:'#657564'
        m=terrain_mesh(w,c,color,b,v.terrain_cache)
        # Small pan across a quantized tile boundary still uses padded region.
        c.x+=128
        self.assertIs(m,terrain_mesh(w,c,color,b,v.terrain_cache))

    def test_sparse_terrain_layers_share_full_lighting(self):
        from terrain_visual import material_meshes
        from test_gpu import dds
        w=World(size=2,relief=0);w.paint={'0':{'272':128}}
        m=Mesh([(0,0,0),(128,0,0),(0,128,16),(128,128,32),(256,128,0)],[(0,1,2),(1,3,2),(1,4,3)])
        passes=material_meshes(m,w,256,{256:('red',dds()),272:('green',dds())},{})
        self.assertEqual(len(passes[0].faces),3)
        self.assertEqual(passes[1].faces,[(0,1,2)])
        self.assertEqual(passes[1].parts,[(0,1,'green')])
        self.assertIs(Renderer.lighting(passes[0]),Renderer.lighting(passes[1]))
        self.assertIs(Renderer.lighting(m),Renderer.lighting(passes[0]))

    def test_paint_redraw_coalesces_and_release_flushes(self):
        from app import App
        with TemporaryDirectory() as t,patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            app=App(Path(t)/'settings.json')
            try:
                self.assertTrue(app.new_named_project('Performance',Path(t)));self.assertTrue(app.locations.create_exterior('Outside','PerformanceOutdoor',1,42,0));app.select_workflow('World Builder');app.update();app.clear_history();app.tool.set('Raise');app.snapshot_terrain_stroke('Raise','heights');app.stroke=True
                app.sculpt((1000,1000));timer=app.redraw_timer;self.assertIsNotNone(timer)
                app.sculpt((1100,1100));self.assertEqual(timer,app.redraw_timer)
                app.end_stroke();self.assertEqual(app.redraw_timer,timer);self.assertEqual(len(app.undo),1)
                # Release deliberately leaves the coalesced frame scheduled,
                # rather than blocking the event handler on immediate rendering.
                import tkinter as tk
                done=tk.BooleanVar(app,value=False);app.after(100,lambda:done.set(True));app.wait_variable(done)
                self.assertIsNone(app.redraw_timer)
            finally:app.destroy()
