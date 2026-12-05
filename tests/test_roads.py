import unittest, json
from core import World, Entry, export, walk, fields
from roads import RoadSettings, centerline, build_road
from landscape import MAX_LAYERS, layer_parts
from app import App
import test_core

class RoadTests(unittest.TestCase):
    def test_curve_preserves_endpoints(self):
        w=World(size=1);points=[(100,100),(1000,100),(1000,2000)]
        p=centerline(w,points);self.assertEqual(p[0][:2],points[0]);self.assertEqual(p[-1][:2],points[-1]);self.assertGreater(len(p),3)
        self.assertEqual(len(centerline(w,points,False)),3)
    def test_grade_paint_and_shoulder(self):
        w=World(size=2,relief=0);n=w.n
        w.heights[16][32]=100
        old=json.dumps(w.__dict__);p=[(1024,2048),(7168,2048)]
        candidate,g,m=build_road(w,p,RoadSettings(512,512),100,99)
        self.assertGreater(g,0);self.assertGreater(m,0);self.assertEqual(candidate.heights[16][32],64)
        self.assertEqual(candidate.paint[str(16*n+32)],{'100':255})
        self.assertTrue(0<candidate.paint[str(20*n+32)]['100']<255)
        self.assertNotIn(str(24*n+32),candidate.paint);self.assertEqual(json.dumps(w.__dict__),old)
        candidate.validate()
        # Shared cell edge is written with a material on both sides.
        self.assertTrue(any(k=='ATXT' for k,v in layer_parts(candidate,0,0,99)))
        self.assertTrue(any(k=='ATXT' for k,v in layer_parts(candidate,1,0,99)))
    def test_paint_only_and_base_erase(self):
        w=World(size=1);p=[(1024,1024),(3072,1024)];s=RoadSettings(512,256,False,False,True)
        a,g,m=build_road(w,p,s,100,99);self.assertEqual(g,0);self.assertIs(a.heights,w.heights);self.assertGreater(m,0)
        b,_,_=build_road(a,p,s,99,99);self.assertNotIn(str(8*w.n+16),b.paint)
        self.assertTrue(a.paint)
    def test_invalid_paths_and_layer_cap(self):
        w=World(size=1);s=RoadSettings();p=[(100,100),(1000,1000)]
        for points in [[],[(0,0)],[(0,0),(0,0)],[(-1,0),(10,10)]]:
            with self.assertRaises(ValueError):build_road(w,points,s,100,99)
        for i in range(MAX_LAYERS):w.paint[str(i)]={str(100+i):255}
        before=json.dumps(w.__dict__)
        with self.assertRaisesRegex(ValueError,'limit'):build_road(w,p,s,200,99)
        self.assertEqual(json.dumps(w.__dict__),before)
    def test_grade_only_and_export(self):
        f=test_core.Tests();f.setUp()
        try:
            f.m.entries[0x110]=Entry(0x110,'LTEX','RoadDirt','');w=World(size=1,relief=0);w.heights[8][16]=90
            p=[(512,1024),(3500,1024)];a,g,m=build_road(w,p,RoadSettings(512,512,True,True,False));self.assertGreater(g,0);self.assertEqual(m,0)
            b,_,_=build_road(a,p,RoadSettings(512,512,True,False,True),0x110,f.m.terrain_texture)
            out=f.root/'Road.esm';export(b,f.m,out);self.assertTrue(any(k=='ATXT' for r in walk(out.read_bytes()) if r.typ=='LAND' for k,v in fields(r.data())))
        finally:f.tearDown()
    def test_gui_draft_apply_undo_recover(self):
        f=test_core.Tests();f.setUp();a=App(f.root/'settings.json')
        try:
            f.m.entries[0x110]=Entry(0x110,'LTEX','RoadDirt','');a.game_master=f.m;a.world=World(size=1,relief=0);a.select_workflow('World Builder');a.mode.set('Map');a.sync();a.update()
            a.tool_buttons['Road'].invoke();a.road_texture=0x110;a.road_click((500,500));a.road_click((2500,500));a.road_click((3000,2000));a.update();self.assertTrue(a.canvas.find_withtag('road_draft'));self.assertFalse(a.world.paint)
            a.road_list.selection_clear(0,'end');a.road_list.selection_set(1);a.road_move_point();a.road_click((2000,1000));self.assertEqual(a.road_points[1],(2000,1000));self.assertTrue(a.road_apply());self.assertEqual(len(a.undo),1);self.assertFalse(a.road_points);before=json.dumps(a.world.paint);self.assertNotEqual(before,'{}');a.undo_action();self.assertFalse(a.world.paint);a.redo_action();self.assertEqual(json.dumps(a.world.paint),before);self.assertTrue(a.autosave());a.road_cancel()
        finally:a.destroy()
        b=App(f.root/'settings.json')
        try:self.assertEqual(json.dumps(b.world.paint),before)
        finally:b.destroy();f.tearDown()
