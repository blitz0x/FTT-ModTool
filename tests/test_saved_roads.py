import json, unittest
from types import SimpleNamespace
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
from core import World, Entry, export
from roads import RoadSettings, update_saved_road, RoadConflict
from app import App
import test_core

class SavedRoadTests(unittest.TestCase):
    def setUp(self):
        self.w=World(size=2,relief=400)
        self.cfg=RoadSettings(512,384,False,True,True)
        self.a=[(512,1536),(7168,1536)];self.b=[(512,5120),(7168,5120)]
    def add(self,w,points,name='Road',texture=100,index=None,**kw):
        return update_saved_road(w,index,name=name,points=points,settings=self.cfg,texture=texture,base=99,**kw)[0]
    def test_move_and_delete_restore_footprint(self):
        old=self.add(self.w,self.a)
        moved=self.add(old,self.b,index=0)
        expected=self.add(self.w,self.b)
        self.assertEqual(moved.heights,expected.heights);self.assertEqual(moved.paint,expected.paint)
        self.assertEqual(len(moved.roads),1);self.assertEqual(moved.roads[0]['points'],[list(p) for p in self.b]);self.assertNotEqual(old.paint,moved.paint)
        removed=update_saved_road(moved,0,delete=True)[0]
        self.assertEqual(removed.heights,self.w.heights);self.assertEqual(removed.paint,self.w.paint);self.assertEqual(removed.roads,[])
    def test_crossing_roads_replay(self):
        cross=[(4096,512),(4096,7168)]
        a=self.add(self.w,self.a);both=self.add(a,cross,'Cross',101)
        edited=self.add(both,self.b,index=0)
        expected=self.add(self.add(self.w,self.b),cross,'Cross',101)
        self.assertEqual(edited.heights,expected.heights);self.assertEqual(edited.paint,expected.paint)
        remaining=update_saved_road(both,0,delete=True)[0]
        only=self.add(self.w,cross,'Cross',101)
        self.assertEqual(remaining.heights,only.heights);self.assertEqual(remaining.paint,only.paint)
    def test_manual_edit_conflict_and_force(self):
        old=self.add(self.w,self.a);key=str(12*old.n+20);old.paint[key]={'102':255};outside=str(60*old.n+3);old.paint[outside]={'103':255};before=json.dumps(old.__dict__)
        with self.assertRaises(RoadConflict):self.add(old,self.b,index=0)
        self.assertEqual(json.dumps(old.__dict__),before)
        moved=self.add(old,self.b,index=0,force=True)
        self.assertNotIn(key,moved.paint);self.assertEqual(moved.paint[outside],{'103':255})
    def test_save_load_and_export_equivalence(self):
        f=test_core.Tests();f.setUp()
        try:
            tex=f.m.terrain_texture;f.m.entries[100]=Entry(100,'LTEX','Road','');old=update_saved_road(self.w,name='A',points=self.a,settings=self.cfg,texture=100,base=tex)[0]
            p=f.root/'a.json';old.save(p);loaded=World.load(p);loaded.validate();self.assertEqual(loaded.roads,old.roads)
            out=f.root/'a.esm';export(loaded,f.m,out);raw=out.read_bytes();loaded.roads=[];export(loaded,f.m,out);self.assertEqual(raw,out.read_bytes())
            self.w.save(p);data=json.loads(p.read_text());data.pop('roads');p.write_text(json.dumps(data));self.assertEqual(World.load(p).roads,[])
        finally:f.tearDown()
    def test_gui_view_drag_apply_undo(self):
        f=test_core.Tests();f.setUp();a=App(f.root/'settings.json')
        try:
            f.m.entries[100]=Entry(100,'LTEX','Road','');a.game_master=f.m;a.world=World(size=1,relief=0);a.select_workflow('World Builder');a.mode.set('Map');a.sync();a.update()
            a.road_dialog();a.road_texture=100;a.road_click((512,1024));a.road_click((3500,1024));self.assertTrue(a.road_apply());self.assertEqual(len(a.world.roads),1);self.assertTrue(a.canvas.find_withtag('road_saved'))
            # Click and drag a previously saved handle directly in the map.
            x,y=a.road_project(512,1024);a.click(SimpleNamespace(x=x,y=y,state=0));self.assertEqual(a.road_index,0);self.assertEqual(a.road_drag_index,0)
            x,y=a.road_project(1024,2048);a.drag(SimpleNamespace(x=x,y=y));a.end_stroke();self.assertAlmostEqual(a.road_points[0][0],1024);self.assertAlmostEqual(a.road_points[0][1],2048);self.assertEqual(a.world.roads[0]['points'][0],[512,1024]);self.assertTrue(a.road_apply());self.assertAlmostEqual(a.world.roads[0]['points'][0][1],2048)
            a.undo_action();self.assertEqual(a.world.roads[0]['points'][0],[512,1024]);a.redo_action();self.assertAlmostEqual(a.world.roads[0]['points'][0][1],2048)
            a.tool.set('Select');a.redraw();self.assertTrue(a.canvas.find_withtag('road_saved'));a.road_show.set(False);a.road_preview();self.assertFalse(a.canvas.find_withtag('road_saved'))
            self.assertTrue(a.autosave())
        finally:a.destroy()
        b=App(f.root/'settings.json')
        try:self.assertEqual(len(b.world.roads),1);self.assertAlmostEqual(b.world.roads[0]['points'][0][1],2048)
        finally:b.destroy();f.tearDown()
