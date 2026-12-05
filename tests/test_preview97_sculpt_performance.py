import unittest
from unittest.mock import patch
from types import SimpleNamespace
from core import World
from viewport import TerrainView
from paged_terrain import page_world, elevation_bounds
from terrain_sculpt import dab
from gpu_view import terrain_mesh

class StrokePerformance(unittest.TestCase):
    def test_conservative_bounds_no_global_scan_until_release(self):
        for paged in (False, True):
            w=World(size=8,relief=0)
            if paged:page_world(w)
            v=TerrainView();v.reset(w);v.elevation_bounds(w)
            with patch('paged_terrain.elevation_bounds', wraps=elevation_bounds) as scan:
                for tool in ('Raise','Lower','Raise'):
                    changed=[];self.assertGreater(dab(w,(8192,8192),tool,4,20,changed_bounds=changed),0)
                    v.sculpt_changed(w,changed);lo,hi=v.elevation_bounds(w)
                    actual=elevation_bounds(w.heights)
                    self.assertLessEqual(lo,actual[0]*8);self.assertGreaterEqual(hi,actual[1]*8)
                scan.assert_not_called();self.assertTrue(v.end_sculpt());self.assertEqual(v.elevation_bounds(w),tuple(n*8 for n in elevation_bounds(w.heights)));scan.assert_called_once()

    def test_preview_keeps_mesh_detail_and_preserves_heights(self):
        w=World(size=4,relief=0);v=TerrainView();v.reset(w);c=v.camera;c.width=1200;c.height=800;c.pitch=90;c.yaw=0
        color=lambda z:'#999999';before=v.elevation_bounds(w)
        full=terrain_mesh(w,c,color,before,v.terrain_cache)
        changed=[];dab(w,(8192,8192),'Raise',8,20,changed_bounds=changed);v.sculpt_changed(w,changed)
        preview=terrain_mesh(w,c,color,v.bounds,v.terrain_cache,interactive=v.sculpting,weights_cache=v.terrain_weights_cache)
        self.assertEqual(preview.faces,full.faces);self.assertEqual(w.heights[64][64],84)
        self.assertTrue(v.end_sculpt());full2=terrain_mesh(w,c,color,v.elevation_bounds(w),v.terrain_cache)
        self.assertEqual(len(full.faces),len(full2.faces));self.assertIn((8192,8192,84*8),full2.vertices)
        w.validate()

    def test_paint_weights_reused_and_invalidated(self):
        w=World(size=4,relief=0);v=TerrainView();v.reset(w);c=v.camera;c.width=1200;c.height=800;c.pitch=90;c.yaw=0
        w.paint={str(64*w.n+64):{'257':255}};color=lambda z:'#999999'
        def draw():return terrain_mesh(w,c,color,v.elevation_bounds(w),v.terrain_cache,interactive=True,weights_cache=v.terrain_weights_cache)
        m=draw()
        with patch('gpu_view.preview_weights',side_effect=AssertionError('unnecessary paint resampling')):
            changed=[];dab(w,(8192,8192),'Raise',8,20,changed_bounds=changed);v.sculpt_changed(w,changed);n=draw();self.assertIs(m.paint_weights,n.paint_weights)
        w.paint.clear();v.invalidate_paint();n=draw();self.assertFalse(n.material_ids)

    def test_dense_and_paged_dabs_identical(self):
        w=World(size=8,relief=0);p=World(size=8,relief=0);page_world(p)
        for tool in ('Raise','Lower','Noise','Smooth','Ramp','Terrace','Erosion','Flatten'):
            a=[];b=[];self.assertEqual(dab(w,(4096,4096),tool,8,12,changed_bounds=a),dab(p,(4096,4096),tool,8,12,changed_bounds=b));self.assertEqual(a,b)
        self.assertEqual(w.heights,[list(r) for r in p.heights]);p.validate()

class StrokeUI(unittest.TestCase):
    def test_preview_and_timing_in_real_editor(self):
        from app import App
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as folder, patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):
            a=App(Path(folder)/'settings.json');self.addCleanup(a.destroy);a.update()
            a.locations.create_exterior('Terrain','Terrain',4,42,0);a.update();a.tool.set('Raise');a.coords=lambda e:(8192,8192);a.brush.set('8');a.strength.set('4')
            before=a.world.heights[64][64];a.click(SimpleNamespace(x=100,y=100,state=0));a.redraw()
            self.assertTrue(a.view.sculpting);self.assertGreater(a.view.sculpt_vertices,0);self.assertTrue(a.canvas.find_withtag('sculpt-timing'))
            a.end_stroke();a.redraw();self.assertFalse(a.view.sculpting);self.assertGreater(a.world.heights[64][64],before)
            a.undo_action();a.redraw();self.assertEqual(a.world.heights[64][64],before);a.redo_action();self.assertGreater(a.world.heights[64][64],before)
