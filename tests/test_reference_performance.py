"""Regression guards for reference render/loader isolation and finite scene loads."""
import unittest
from concurrent.futures import Future
from unittest.mock import patch
from types import SimpleNamespace
from meshes import Mesh
from test_location_workspace import IntegratedLocations
from test_reference_scene import ReferenceTests

class ReferencePerformance(unittest.TestCase):
    setUp=IntegratedLocations.setUp
    dock=ReferenceTests.dock
    def test_reference_requests_never_enter_shared_loader(self):
        a=self.a;d=self.dock();a.world.interiors[0]["objects"][0]["base"]=0x101;d.load((0,0));a.ensure_mesh_library()
        job=Future();d.loader=SimpleNamespace(submit=lambda *args,**kw:job,shutdown=lambda **kw:None)
        d.load_library=SimpleNamespace(load=lambda *a,**kw:None)
        d.local_meshes.clear();d.load_job=None
        cache=dict(a.mesh_cache);pending=set(a.mesh_pending)
        with patch.object(a,'mesh_for',side_effect=AssertionError('reference touched editor loader')):
            d.draw();self.assertIs(d.load_job[2],job)
            for _ in range(3):d.draw()
            self.assertIs(d.load_job[2],job)
            self.assertEqual(dict(a.mesh_cache),cache);self.assertEqual(a.mesh_pending,pending)
            job.set_result(Mesh([(0,0,0),(1,0,0),(0,1,0)],[(0,1,2)]));d.draw()
            self.assertTrue(d.local_meshes)
        a.locations.close_reference();self.assertIsNone(d.timer);self.assertIsNone(d.mesh_poll);self.assertIsNone(d.load_job);self.assertFalse(d.local_meshes)
    def test_hide_invalidates_inflight_mesh(self):
        a=self.a;d=self.dock();d.load((0,0));job=Future();job.set_running_or_notify_cancel();d.load_job=(d.load_generation,123,job)
        a.locations.hide_reference();self.assertIsNone(d.timer);self.assertIsNone(d.mesh_poll)
        job.set_result(Mesh([],[]));d.collect_mesh();self.assertNotIn(123,d.local_meshes)
    def test_gpu_cache_namespace(self):
        a=self.a;d=self.dock();a.use_gl.set(True);a.initialize_renderer();r=a.renderer
        if not r:self.skipTest(a.renderer_error)
        g,b,t,tex,sizes=r.geometry,r.buffers,r.textured,r.textures,r.texture_sizes
        with d.reference_render(r):
            self.assertIsNot(r.geometry,g);self.assertIsNot(r.buffers,b);self.assertTrue(r.textured);self.assertIsNot(r.textures,tex);self.assertIsNot(r.texture_sizes,sizes)
        self.assertIs(r.geometry,g);self.assertIs(r.buffers,b);self.assertEqual(r.textured,t);self.assertIs(r.textures,tex);self.assertIs(r.texture_sizes,sizes)
        a.locations.close_reference();self.assertIs(r.geometry,g);self.assertIs(r.buffers,b)
    def test_scene_eviction_does_not_requeue_on_every_draw(self):
        a=self.a;a.ensure_mesh_library();a.mesh_cache.clear();a.mesh_deferred.clear()
        for base in range(1000,1300):a.store_mesh(base,None,'test cache pressure')
        self.assertEqual(len(a.mesh_cache),256);self.assertIn(1000,a.mesh_deferred)
        with patch.object(a,'mesh_for') as get:
            for _ in range(100):self.assertIsNone(a.scene_mesh_for(1000))
            get.assert_not_called();a.scene_mesh_for(1000,True);get.assert_called_once_with(1000,True)
    def test_drag_redraw_coalesces(self):
        a=self.a;a.select_workflow('World Builder');a.update();a.selected=0;a.stroke=True
        a.redraw();
        with patch.object(a,'redraw',wraps=a.redraw) as draw:
            for x in range(1000,1100):a.move_selected((x,1000))
            self.assertEqual(draw.call_count,0);self.assertIsNotNone(a.redraw_timer)
        a.end_stroke();self.assertIsNotNone(a.redraw_timer);a.redraw();self.assertIsNone(a.redraw_timer)
