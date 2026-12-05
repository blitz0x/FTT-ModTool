import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch
from test_location_workspace import IntegratedLocations
from reference_scene import ReferenceDock, snapshot, locations, arm_copy, copy_shape, BG

class ReferenceTests(unittest.TestCase):
    setUp=IntegratedLocations.setUp
    def dock(self):
        a=self.a;a.geometry('1920x1000');a.select_workflow('World Builder');a.update();w=a.locations
        w.reference=ReferenceDock(w);w.show_reference();a.update();return w.reference
    def test_snapshot_no_mutation_and_original_browsing(self):
        a=self.a;before=deepcopy(a.world.__dict__);self.assertIn((-1,0x103),locations(a));self.assertIn((-1,0x106),locations(a));refs,terrain,_=snapshot(a,(0,-1));self.assertEqual(refs[0]['offset'],32+a.world.height(1000,1000));refs[0]['x']=1;self.assertIsNotNone(terrain);self.assertEqual(a.world.__dict__,before)
        refs,terrain,_=snapshot(a,(-1,0x106));self.assertIsNotNone(terrain);self.assertEqual(a.world.__dict__,before)
    def test_dock_and_place_exterior(self):
        a=self.a;d=self.dock();w=a.locations;source=a.world.interiors[0]['objects'][0];source.update(scale=1.5,angle=37,angle_x=12,angle_y=5);before=deepcopy(a.world.__dict__);self.assertTrue(d.load((0,0)));a.update();self.assertTrue(d.winfo_ismapped());self.assertTrue(a.canvas.winfo_ismapped());self.assertLess(a.canvas.winfo_rootx(),d.canvas.winfo_rootx());self.assertEqual(d.canvas['bg'],BG);d.select(0);d.copy();self.assertEqual(a.world.__dict__,before);o=a.placement_candidate((1200,1200),True);self.assertEqual((o['scale'],o['angle'],o['angle_x'],o['angle_y']),(1.5,37,12,5));self.assertNotIn('slot',o);self.assertNotIn('link',o)
        self.assertTrue(w.open((0,1)));a.update();self.assertTrue(d.winfo_ismapped());self.assertTrue(a.interior_window.canvas.winfo_ismapped());self.assertEqual(d.source,(0,0));a.select_workflow('Home');a.update();self.assertFalse(d.winfo_ismapped());a.select_workflow('World Builder');a.update();self.assertTrue(d.winfo_ismapped());w.close_reference();self.assertFalse(d.winfo_exists());self.assertFalse(self.errors)
    def test_copy_commit_interior_and_undo(self):
        a=self.a;d=self.dock();self.assertTrue(a.locations.open((0,1)));ed=a.interior_window;source=deepcopy(a.world.interiors[0]['objects'][0]);source.update(scale=2,angle=40,angle_x=12,angle_y=9,ref=123,link={'bad':True});before=deepcopy(a.world.interiors[0]);arm_copy(a.locations,source)
        with patch.object(ed,'plane_pick',return_value=(4200,4100)):
            ed.click(SimpleNamespace(x=100,y=100,state=0))
        self.assertEqual(len(ed.cell()['objects']),2);o=ed.cell()['objects'][-1];self.assertEqual((o['scale'],o['angle'],o['angle_x'],o['angle_y']),(2,40,12,9));self.assertNotIn('link',o);self.assertNotIn('ref',o);self.assertEqual(a.world.interiors[0],before);a.undo_action();self.assertEqual(len(ed.cell()['objects']),1);a.redo_action();self.assertEqual(len(ed.cell()['objects']),2);self.assertFalse(self.errors)
    def test_original_destination(self):
        a=self.a;d=self.dock();self.assertTrue(a.set_original_area_included(0x103,True));self.assertTrue(a.locations.open((-1,0x103)));ed=a.locations.original_editor.scene;src=deepcopy(a.world.interiors[0]['objects'][0]);src.update(scale=2,angle=40,angle_x=12,angle_y=9);arm_copy(a.locations,src);candidate=ed.placement_candidate(-100,-200,0,True);self.assertEqual(candidate['scale'],2);self.assertEqual(candidate['angle_x'],12);ed.commit_placement(candidate);self.assertEqual(len(a.world.original_areas[str(0x103)]['objects']),1);a.undo_action();self.assertEqual(len(a.world.original_areas[str(0x103)].get('objects',{})),0);self.assertFalse(self.errors)
    def test_invalid_asset_rejected(self):
        a=self.a
        with self.assertRaises(ValueError):copy_shape(dict(base=0x123456),a.game_master)
        with self.assertRaises(ValueError):copy_shape(dict(base=0x102,scale=100),a.game_master)
    def test_original_exterior_and_source_isolation(self):
        a=self.a;d=self.dock();a.set_original_area_included(0x106,True);self.assertTrue(a.locations.open((-1,0x106)));ed=a.locations.original_editor.scene
        src=dict(base=0x101,x=250,y=250,offset=8,angle=36,scale=1.25,angle_x=5,angle_y=6)
        arm_copy(a.locations,src);self.assertIsNone(ed.placement_candidate(-1,150,0,True));key=ed.commit_placement(ed.placement_candidate(256,256,16,True));self.assertTrue(d.load((-1,0x106)));before=deepcopy(a.world.original_areas);self.assertEqual(len(d.refs),1);d.select(0);d.copy();self.assertEqual(a.world.original_areas,before);self.assertEqual(ed.placement_candidate(300,300,16,True)['scale'],1.25);self.assertFalse(self.errors)
    def test_mesh_selection_gpu_and_read_only_keys(self):
        from meshes import Mesh
        a=self.a;d=self.dock();a.use_gl.set(True);a.initialize_renderer()
        if not a.renderer:self.skipTest(a.renderer_error)
        a.world.interiors[0]['objects'][0].update(base=0x101,angle=0,offset=0)
        self.assertTrue(d.load((0,0)));d.cut.set(False);d.camera.pitch=90;d.camera.yaw=0;d.camera.x=d.camera.y=4000;d.camera.z=0;d.camera.extent=300
        d.local_meshes[0x101]=Mesh([(-100,-100,0),(100,-100,0),(0,100,0)],[(0,1,2)])
        a.update();d.draw();self.assertTrue(d.gpu_scene);x,y,_=d.camera.project(4000,4000,0);d.pick(SimpleNamespace(x=int(x),y=int(y)));self.assertEqual(d.selected,0)
        before=deepcopy(a.world.__dict__);d.canvas.focus_force();d.canvas.event_generate('<Delete>');d.canvas.event_generate('<Control-z>');a.update();self.assertEqual(a.world.__dict__,before);self.assertFalse(self.errors)
