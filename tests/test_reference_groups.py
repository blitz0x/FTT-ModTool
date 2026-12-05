import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch
from test_location_workspace import IntegratedLocations
from test_reference_scene import ReferenceTests
from reference_scene import arm_group, group_objects, place_group

class ReferenceGroups(unittest.TestCase):
    setUp=IntegratedLocations.setUp
    dock=ReferenceTests.dock
    def sources(self):
        return [dict(base=0x101,x=100,y=200,offset=10,angle=30,angle_x=4,angle_y=8,scale=1.2,ref=123,link={'bad':1}),dict(base=0x102,x=200,y=250,offset=40,angle=50,angle_x=3,angle_y=7,scale=2)]
    def test_exterior_atomic_and_rotation(self):
        a=self.a;self.dock();src=self.sources();old=deepcopy(src);arm_group(a.locations,src);anchor=a.placement_candidate((2000,2000),True);anchor['angle']=120
        new=group_objects(a,anchor,'exterior');self.assertAlmostEqual(new[1]['x']-new[0]['x'],50);self.assertAlmostEqual(new[1]['y']-new[0]['y'],-100);self.assertAlmostEqual(new[1]['offset']+a.world.height(new[1]['x'],new[1]['y'])-new[0]['offset']-a.world.height(new[0]['x'],new[0]['y']),30);self.assertEqual(new[1]['angle'],140)
        before=deepcopy(a.world.objects);bad=dict(anchor,x=8191);n=len(a.undo)
        with self.assertRaises(ValueError):place_group(a,bad,'exterior')
        self.assertEqual(a.world.objects,before);self.assertEqual(len(a.undo),n)
        self.assertTrue(place_group(a,anchor,'exterior'));self.assertEqual(len(a.world.objects),3);self.assertEqual(len(a.undo),n+1);self.assertEqual(len(a.selection),2);self.assertNotIn('link',a.world.objects[-2]);self.assertEqual(src,old)
        a.undo_action();self.assertEqual(a.world.objects,before);a.redo_action();self.assertEqual(len(a.world.objects),3);self.assertFalse(self.errors)
    def test_created_interior_click_and_switch(self):
        a=self.a;self.dock();a.locations.open((0,1));ed=arm_group(a.locations,self.sources());before=deepcopy(a.world.interiors[0]);n=len(a.undo)
        with patch.object(ed,'plane_pick',return_value=(4200,4100)):
            ed.click(SimpleNamespace(x=100,y=100,state=0))
        self.assertEqual(len(ed.cell()['objects']),3);self.assertEqual(len(ed.selection_keys()),2);self.assertEqual(len(a.undo),n+1);self.assertEqual(a.world.interiors[0],before)
        a.locations.open((0,0));self.assertIsNone(ed.reference_group);self.assertFalse(self.errors)
    def test_original_locations(self):
        a=self.a;self.dock()
        for cid,xy in [(0x103,(-200,-300)),(0x106,(300,400))]:
            a.set_original_area_included(cid,True);self.assertTrue(a.locations.open((-1,cid)));ed=arm_group(a.locations,self.sources());anchor=ed.placement_candidate(*xy,16,True);self.assertTrue(place_group(ed,anchor,'original'));table=ed.area()['objects'];self.assertEqual(len(table),2);items=list(table.values());self.assertEqual(items[1]['offset']-items[0]['offset'],30);self.assertEqual(len(ed.selection_keys()),2);self.assertNotIn('ref',items[0]);a.undo_action();self.assertFalse(ed.area().get('objects'))
        self.assertFalse(self.errors)
    def test_original_boundary_atomic(self):
        a=self.a;self.dock();a.set_original_area_included(0x106,True);a.locations.open((-1,0x106));ed=arm_group(a.locations,self.sources());anchor=ed.placement_candidate(4050,400,16,True);before=deepcopy(a.world.original_areas);n=len(a.undo)
        with self.assertRaises(ValueError):place_group(ed,anchor,'original')
        self.assertEqual(a.world.original_areas,before);self.assertEqual(len(a.undo),n)
    def test_filter_selection_and_prefab(self):
        a=self.a;d=self.dock();a.world.interiors[0]['objects'].append(dict(self.sources()[1],slot=1));self.assertTrue(d.load((0,0)));d.select(0);d.select(1,True);self.assertEqual(d.selection,{0,1});d.query.set('unmatched');self.assertEqual(d.selection,{0,1});d.query.set('');self.assertEqual(len(d.list.curselection()),2)
        with patch('dark_dialogs.simpledialog.askstring',return_value='Room copy'):d.save_prefab()
        self.assertEqual(len(a.prefabs),1);self.assertEqual(len(a.prefabs[0]['objects']),2);d.copy();self.assertEqual(len(a.reference_group),2);d.select(None);self.assertFalse(d.selection);self.assertFalse(self.errors)
    def test_invalid_group_no_arm(self):
        a=self.a;self.dock();src=self.sources();src[1]['disabled']=True
        with self.assertRaises(ValueError):arm_group(a.locations,src)
        self.assertFalse(getattr(a,'reference_group',None))

if __name__=='__main__':unittest.main()
