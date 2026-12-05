import unittest
from copy import deepcopy
from unittest.mock import patch
from types import SimpleNamespace as E
from test_location_workspace import IntegratedLocations
from reference_scene import group_objects
from ftt.construction.prefabs import load_library

class AssemblyParity(unittest.TestCase):
    setUp=IntegratedLocations.setUp
    def test_capture_transfer_and_undo(self):
        a=self.a;a.locations.open((0,0));d=a.interior_window
        d.cell()['objects']=[dict(slot=0,base=0x101,x=4000,y=4000,offset=10,angle=10,scale=1),dict(slot=1,base=0x101,x=4200,y=4000,offset=40,angle=30,scale=.5)]
        d.select_many((0,1));d.refresh()
        with patch('ftt.construction.prefab_ui.simpledialog.askstring',return_value='Test assembly'):d.prefab_capture()
        self.assertEqual(len(a.prefabs),1);p=a.prefabs[0];self.assertEqual(load_library(a.prefab_path),[p]);self.assertEqual(d.prefab_current()['id'],p['id'])
        # Capture once, place in all three other location types.
        a.locations.open((0,-1));a.prefab_refresh(p['id']);a.prefab_angle.set('90');a.prefab_scale.set('2');a.prefab_lift.set('15');a.prefab_place_mode();self.assertTrue(a.prefab_place((2000,2000),True));self.assertEqual(len(a.world.objects),3)
        a.undo_action();self.assertEqual(len(a.world.objects),1)
        for cid in (0x103,0x106):
            a.set_original_area_included(cid,True);self.assertTrue(a.locations.open((-1,cid)));s=a.locations.original_editor.scene;s.grid_snap.set(False);s.angle_snap.set(False);s.prefab_refresh(p['id']);s.prefab_angle.set('90');s.prefab_scale.set('2');s.prefab_lift.set('15');s.prefab_place_mode();self.assertEqual(s.tool.get(),'Place');anchor=s.placement_candidate(1000,1000,20,True);out=group_objects(s,anchor,'original');self.assertAlmostEqual(out[0]['x'],1000);self.assertAlmostEqual(out[0]['y'],1200);self.assertAlmostEqual(out[1]['y'],800);self.assertAlmostEqual(out[1]['offset']-out[0]['offset'],60);self.assertEqual(out[0]['scale'],2)
            n=len(a.undo);before=deepcopy(a.world.original_areas)
            with patch.object(s,'pick_placement',return_value=anchor):s.place(E(x=100,y=100,state=0))
            self.assertEqual(len(s.area()['objects']),2);self.assertEqual(len(a.undo),n+1);a.undo_action();self.assertEqual(a.world.original_areas,before)
        a.locations.open((0,1));d=a.interior_window;d.prefab_refresh(p['id']);d.prefab_angle.set('0');d.prefab_scale.set('1');d.prefab_lift.set('0');d.prefab_place_mode();d.grid_snap.set(False);d.plane.set('50');n=len(a.undo)
        with patch.object(d,'plane_pick',return_value=(5000,5000)):d.click(E(x=100,y=100,state=0))
        self.assertEqual(len(d.cell()['objects']),3);self.assertEqual(len(a.undo),n+1);a.undo_action();self.assertEqual(len(d.cell()['objects']),1);self.assertFalse(self.errors)
    def test_arrays_atomic_and_rigid(self):
        a=self.a;a.locations.open((0,0));d=a.interior_window
        d.cell()['objects']=[dict(slot=i,base=0x101,x=4000+200*i,y=4000,offset=i*10,angle=0,scale=1) for i in range(2)];d.select_many((0,1));d.refresh();before=deepcopy(d.cell()['objects']);n=len(a.undo)
        with self.assertRaises(ValueError):d.add_copies(2,3000,0,0)
        self.assertEqual(d.cell()['objects'],before);self.assertEqual(len(a.undo),n)
        self.assertTrue(d.add_copies(2,0,500,20,90));out=d.cell()['objects'];self.assertEqual(len(out),6);self.assertAlmostEqual(out[2]['x'],out[3]['x']);self.assertAlmostEqual(out[2]['y']-out[3]['y'],200);self.assertEqual(out[2]['offset'],20);self.assertEqual(len(a.undo),n+1);a.undo_action();self.assertEqual(d.cell()['objects'],before)
        a.set_original_area_included(0x106,True);a.locations.open((-1,0x106));s=a.locations.original_editor.scene;s.category.set('Search all');s.query.set('TestRock');s.select_by_id(0x101);s.grid_snap.set(False);k1=s.add_at(1000,1000,10);k2=s.add_at(1200,1000,20);s.select_many((-int(k1),-int(k2)));before=deepcopy(a.world.original_areas);n=len(a.undo)
        with self.assertRaises(ValueError):s.add_copies(2,2000,0,0)
        self.assertEqual(a.world.original_areas,before);self.assertEqual(len(a.undo),n);self.assertTrue(s.add_copies(2,0,500,20,90));self.assertEqual(len(s.area()['objects']),6);self.assertEqual(len(a.undo),n+1);a.undo_action();self.assertEqual(a.world.original_areas,before);self.assertFalse(self.errors)
