import unittest
from core import World, export, walk, U
from cell_planner import CellIndex,cell_at,bounds,focus_region
from world_capacity import expand_terrain,terrain_cell_id,terrain_nav_id
from viewport import Camera
from roads import RoadSettings, update_saved_road
from edit_history import FieldHistory
import test_core

class CellPlannerTests(unittest.TestCase):
    def test_region_indices_and_focus(self):
        w=World(size=4,relief=0);w.objects=[dict(slot=2,x=4096,y=4096),dict(slot=18,x=4095.99,y=4095.99),dict(slot=3,x=8192,y=4096),dict(slot=8,x=12288,y=12288)]
        w.water={'1,1':{}};w.navigation={'cells':{'1,1':[],'2,1':[]}}
        i=CellIndex(w);area=bounds((2,1),(1,1));self.assertEqual(i.indices(area),[0,2]);self.assertEqual(i.counts(area),(2,2,1,2))
        self.assertIsNone(cell_at(4*4096,0,4));self.assertEqual(cell_at(4096,4096,4),(1,1));self.assertIsNone(cell_at(-1,0,4))
        c=Camera();focus_region(c,w,area);self.assertEqual((c.x,c.y),(8192,6144));self.assertEqual(c.zoom,1.8)
        self.assertEqual([o['slot'] for o in w.objects],[2,18,3,8])

    def test_all_previous_terrain_ids_unchanged(self):
        for y in range(32):
            for x in range(32):
                a=0x1000+2*(y*16+x) if x<16 and y<16 else 0x31000+2*(y*32+x)
                b=0x30000+y*16+x if x<16 and y<16 else 0x31800+y*32+x
                self.assertEqual(terrain_cell_id(x,y),0x1000000+a);self.assertEqual(terrain_nav_id(x,y),0x1000000+b)

    def test_expansion_remaps_paint_and_road_history(self):
        w=World(size=1,relief=0);w.paint[str(7*w.n+3)]={'257':50}
        # Road patch keys must preserve physical vertices as stride changes.
        from roads import _record,_unapply
        from dataclasses import replace
        h=[r[:] for r in w.heights];h[10][9]+=1;paint={**w.paint,str(10*w.n+9):{'257':25}}
        edited=replace(w,heights=h,paint=paint)
        cfg=RoadSettings(grade=True,paint=True)
        edited.roads=[_record(w,edited,'Road',[(128,128),(2000,2000)],cfg,257,258)]
        expanded=expand_terrain(edited,2);self.assertEqual(expanded.paint[str(7*expanded.n+3)],{'257':50});self.assertEqual(expanded.paint[str(10*expanded.n+9)],{'257':25})
        self.assertEqual(expanded.roads[0]['height_patch'][0][0],10*expanded.n+9)
        self.assertEqual(expanded.roads[0]['paint_patch'][0][0],10*expanded.n+9)
        _unapply(expanded,expanded.roads[0]);self.assertEqual(expanded.heights[10][9],w.heights[10][9]);self.assertNotIn(str(10*expanded.n+9),expanded.paint)
        self.assertEqual(edited.heights[10][9],w.heights[10][9]+1)
        self.assertIn(str(10*edited.n+9),edited.paint)

    def test_undo_roundtrip_preserves_stride(self):
        w=World(size=1,relief=0);w.paint[str(w.n+5)]={'257':20}
        h=FieldHistory.capture(w,0,('size','heights','paint','roads'));larger=expand_terrain(w,2)
        for k in ('size','heights','paint','roads'):setattr(w,k,getattr(larger,k))
        redo=h.swap(w);self.assertEqual(w.size,1);self.assertIn(str(w.n+5),w.paint)
        redo.swap(w);self.assertEqual(w.size,2);self.assertIn(str(w.n+5),w.paint)
