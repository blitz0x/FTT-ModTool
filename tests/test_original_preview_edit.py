import unittest
from types import SimpleNamespace as E
from copy import deepcopy
from test_original_workspace import Integration
from test_original_scenery import SceneryExport,place
from test_world_builder_parity import WorldBuilderParity
from original_scenery import preview_transform
from preview_travel import original_cell_scene
from core import Master,World

class OriginalPreviewTransactions(unittest.TestCase):
    setUp=SceneryExport.setUp
    cell_group=SceneryExport.cell_group
    ref=SceneryExport.ref
    write=SceneryExport.write
    def app(self,w,m):
        return E(world=w,game_master=m,undo=[],redo=[],HISTORY_LIMIT=20,finish_edit=lambda:None,_original_area_changed=lambda:None)
    def test_added_transform_negative_coordinates_and_stale_guard(self):
        w=World(size=1);m=self.fixture.m;k=place(w,m,0x103,x=-100);a=self.app(w,m);before=deepcopy(w.original_areas);o=next(o for o in original_cell_scene(w,0x103,m)[0] if o['ref']==-int(k))
        self.assertTrue(preview_transform(a,0x103,o,dict(o,x=-256,angle=90)));self.assertEqual(w.original_areas['259']['objects'][k]['x'],-256);self.assertEqual(len(a.undo),1);self.assertEqual(a.undo[0][1].areas,before)
        with self.assertRaisesRegex(ValueError,'changed'):preview_transform(a,0x103,o,dict(o,x=123))
        self.assertEqual(len(a.undo),1)
    def test_original_protected_and_restore(self):
        base=self.fixture.m.path;base.write_bytes(base.read_bytes()+self.cell_group(0x400,self.ref(0x500,0x101,100),self.ref(0x501,0x101,200,0x400),name='Room'));m=Master(base);w=World(size=1)
        from original_locations import include
        include(w,m,0x400);a=self.app(w,m);rows={o['ref']:o for o in original_cell_scene(w,0x400,m)[0]};o=rows[0x500];self.assertTrue(o['movable']);self.assertFalse(rows[0x501]['movable']);self.assertTrue(preview_transform(a,0x400,o,dict(o,x=-200)))
        with self.assertRaisesRegex(ValueError,'protected'):preview_transform(a,0x400,rows[0x501],dict(rows[0x501],x=123))
        new=next(v for v in original_cell_scene(w,0x400,m)[0] if v['ref']==0x500);preview_transform(a,0x400,new,o);self.assertEqual(w.original_areas[str(0x400)]['overrides'],{})
    def test_exterior_boundary_rejected(self):
        w=World(size=1);m=self.fixture.m;k=place(w,m,0x106);a=self.app(w,m);o=next(v for v in original_cell_scene(w,0x106,m)[0] if v['ref']==-int(k));before=deepcopy(w.original_areas)
        with self.assertRaisesRegex(ValueError,'inside'):preview_transform(a,0x106,o,dict(o,x=-100))
        self.assertEqual(w.original_areas,before);self.assertFalse(a.undo)

class OriginalPreviewUI(unittest.TestCase):
    setUp=Integration.setUp
    app=Integration.app
    open=WorldBuilderParity.open
    def test_preview_transform_undo_redo(self):
        a,s=self.open(0x103);a.use_gl.set(True);a.initialize_renderer();a.update()
        if not a.renderer:self.skipTest(a.renderer_error)
        s.category.set('Search all');s.query.set('TestRock');self.assertTrue(s.select_by_id(0x101));k=s.add_at(-100,200,12);s.camera.x=-100;s.camera.y=0;s.plane.set('12');p=a.open_game_preview();a.update();p.show_tools.set(True);p.toggle_tools();p.draw();p.selected=next(o['slot'] for o in p.objects() if o['ref']==-int(k));o=dict(p.obj());p.drag=(0,0,o,'Move','X');p.transform_drag(E(x=-80,y=0,state=8|0x20000));expected=p.candidate['x'];self.assertLess(expected,-100);before=len(a.undo);p.transform_end();self.assertAlmostEqual(a.world.original_areas['259']['objects'][k]['x'],expected);self.assertEqual(len(a.undo),before+1);p.history(None,False);self.assertEqual(a.world.original_areas['259']['objects'][k]['x'],-100);p.history(None,True);self.assertAlmostEqual(a.world.original_areas['259']['objects'][k]['x'],expected);p.close();self.assertFalse(self.errors)
    def test_edge_outline(self):
        a,s=self.open(0x103);s.edge_snap.set(True);s.category.set('Search all');s.query.set('TestRock');self.assertTrue(s.select_by_id(0x101));k=s.add_at(-100,200,12);o=s.target();s.set_snap_hint(o,-200,200,-int(k));s.draw_snap_hint();self.assertEqual(len(s.canvas.find_withtag('snap_hint')),2);s.clear_ghost();s.draw();self.assertFalse(s.canvas.find_withtag('snap_hint'));self.assertFalse(self.errors)
