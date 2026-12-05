import unittest
from unittest.mock import patch
from core import World
from regional_view import RegionalView
from test_door_network import door
import test_core

class RegionalViewTests(unittest.TestCase):
    def test_boundaries_selection_and_world_switch(self):
        w=World(size=3,relief=0)
        w.objects=[door(2,4095.9,4096),door(9,4096,4096),door(30,8192,4096),door(44,8191.9,8191.9)]
        region=RegionalView();region.set(w,(1,1,1,1))
        self.assertEqual([i for i,o in region.rows(w)],[1,3])
        self.assertEqual([i for i,o in region.rows(w,{0,2})],[0,1,2,3])
        w.objects[1]['x']=100;self.assertEqual([i for i,o in region.rows(w)],[3]);self.assertEqual([i for i,o in region.rows(w,{1})],[1,3])
        self.assertEqual([o['slot'] for o in w.objects],[2,9,30,44])
        other=World(size=3,relief=0);self.assertFalse(region.active(other));self.assertIsNone(region.area)
        with self.assertRaises(ValueError):region.set(w,(0,0,3,3))
    def test_large_scene_candidate_reduction(self):
        w=World(size=8,relief=0);w.objects=[door(i,(i%8)*4096+100,(i//8%8)*4096+100) for i in range(32768)]
        region=RegionalView();region.set(w,(0,0,0,0));self.assertEqual(len(region.rows(w)),512);self.assertEqual(len(w.objects),32768)
        region.clear();self.assertEqual(len(region.rows(w)),32768)
    def test_software_planner_isolation_and_select_all(self):
        from app import App
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=f.m;a.world=World(size=3,relief=0);a.world.objects=[door(0,1000,1000),door(3,6000,6000),door(7,7000,6000)]
        a.sync();a.update();errors=[];a.report_callback_exception=lambda *e:errors.append(e)
        p=a.open_cell_planner();a.update();p.area=(1,1,1,1);p.update_area();p.isolate_area();a.update();a.redraw()
        self.assertTrue(a.view.region.active(a.world));self.assertEqual([i for i,_ in a.view.frame_rows],[1,2]);self.assertNotIn('disabled',a.region_clear_button.state())
        a.all_objects();self.assertEqual(a.selected_indices(),[1,2]);self.assertEqual(len(a.world.objects),3)
        a.selected=0;a.redraw();self.assertEqual([i for i,_ in a.view.frame_rows],[0,1,2]);a.selected=None;a.redraw();self.assertEqual([i for i,_ in a.view.frame_rows],[1,2])
        a.clear_region();self.assertEqual([i for i,_ in a.view.frame_rows],[0,1,2]);self.assertIn('disabled',a.region_clear_button.state())
        p.isolate_area();a.update();a.mode.set('Map');self.assertFalse(a.view.region.active(a.world));self.assertFalse(errors)

    def test_opengl_region_preserves_pick_indices(self):
        from app import App
        from test_gpu import textured_nif
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        (f.root/'meshes').mkdir();(f.root/'meshes'/'rock.nif').write_bytes(textured_nif())
        with patch.dict('os.environ',{'NVF_SOFTWARE':'0'}):a=App(f.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=f.m;a.world=World(size=2,relief=0);a.select_workflow('World Builder');a.sync();a.update()
        if not a.view.renderer:self.skipTest(a.renderer_error)
        a.world.objects=[dict(slot=11,base=0x101,x=3900,y=6000,offset=40,angle=0,scale=1),dict(slot=22,base=0x101,x=4300,y=6000,offset=40,angle=0,scale=1)]
        a.selected=None;a.view.region.set(a.world,(1,1,1,1));a.view.camera.x=4300;a.view.camera.y=6000;a.view.camera.z=552;a.view.camera.zoom=12;a.redraw()
        self.assertIsNotNone(a.view.gpu_scene,a.view.gpu_error);self.assertEqual([i for i,_ in a.view.frame_rows],[1]);self.assertNotIn(1,[i for _,_,i in a.view.gpu_scene]);self.assertFalse(any(i==0 for i,*_ in a.view.objects))
        a.selected=0;a.redraw();self.assertEqual([i for i,_ in a.view.frame_rows],[0,1]);self.assertIsNotNone(a.view.gpu_scene,a.view.gpu_error)
