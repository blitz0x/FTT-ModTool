"""Door travel keeps project editing scoped to the destination, never the open tab."""
import unittest
from copy import deepcopy
from types import SimpleNamespace as E
import test_game_preview
from test_original_scenery import place
from ftt.travel.door_network import VANILLA
from multiworld import add,switch,worlds
from preview_travel import cell_portals
from game_preview import EYE_HEIGHT

class TransitionEdit(unittest.TestCase):
    setUp=test_game_preview.PreviewGUI.setUp
    def gate(self,w,x=-100,y=200):
        w.route=dict(cell=0x103,door=0x102,x=x,y=y,z=10,angle=0,landing=dict(x=x,y=y-160,z=18,angle=0));w.arrival=dict(x=2048,y=2248,angle=0)
    def enter(self):
        a=self.a;p=a.open_game_preview();a.update();p.show_tools.set(True);p.toggle_tools();p.camera.x=2048;p.camera.y=2088;p.camera.z=a.world.height(2048,2248)+EYE_HEIGHT;p.camera.yaw=0;self.assertTrue(p.use_door());return p
    def change(self,p,slot,**kwargs):
        p.selected=slot;o=dict(p.obj());p.drag=(0,0,o,'Move','X');p.candidate=dict(o,**kwargs);p.transform_end()
    def test_included_original_after_door_edit_undo_redo(self):
        a=self.a;self.gate(a.world);k=place(a.world,a.game_master,0x103,x=-100);p=self.enter();self.assertEqual(p.original_cell_id,0x103);self.assertFalse(p.readonly_scene());self.assertTrue(p.floating.winfo_manager());before=len(a.undo);slot=next(o['slot'] for o in p.objects() if o['ref']==-int(k));self.change(p,slot,x=-250);self.assertEqual(a.world.original_areas['259']['objects'][k]['x'],-250);self.assertEqual(len(a.undo),before+1);p.history(None,False);self.assertEqual(a.world.original_areas['259']['objects'][k]['x'],-100);p.history(None,True);self.assertEqual(a.world.original_areas['259']['objects'][k]['x'],-250);self.assertTrue(p.use_door());self.assertFalse(p.is_original());self.assertIsNone(p.selected);p.close();self.assertFalse(self.errors)
    def test_explicit_inclusion_not_on_travel(self):
        a=self.a;self.gate(a.world);before=deepcopy(a.world.original_areas);p=self.enter();self.assertTrue(p.readonly_scene());self.assertEqual(a.world.original_areas,before);self.assertTrue(p.include_button.winfo_manager());p.include_location();self.assertFalse(p.readonly_scene());self.assertIn('259',a.world.original_areas);p.history(None,False);self.assertTrue(p.readonly_scene());p.history(None,True);self.assertFalse(p.readonly_scene());p.close();self.assertFalse(self.errors)
    def test_cross_world_gate_and_remote_transform(self):
        a=self.a;self.gate(a.world);a.world.objects=[dict(slot=0,base=0x101,x=100,y=100,offset=0,angle=0,scale=1)];w=add(a.world,'Second','Second',size=1,relief=0);self.gate(w,400,700);w.objects=[dict(slot=0,base=0x101,x=500,y=500,offset=0,angle=0,scale=1)];a.world=switch(w,0);a.sync();a.update();p=self.enter();self.assertEqual(len({v.slot for v in cell_portals(a.world,0x103,a.game_master)}),2);p.camera.x=400;p.camera.y=540;p.camera.yaw=0;self.assertTrue(p.use_door());self.assertEqual(p.scene_world().world_slot,1);self.assertFalse(p.readonly_scene());self.assertTrue(p.floating.winfo_manager());self.change(p,0,x=650);self.assertEqual(a.world.world_slot,0);self.assertEqual(a.world.objects[0]['x'],100);self.assertEqual(worlds(a.world)[1].objects[0]['x'],650);p.history(None,False);self.assertEqual(p.objects()[0]['x'],500);p.history(None,True);self.assertEqual(p.objects()[0]['x'],650);self.assertTrue(p.use_door());self.assertEqual(p.original_cell_id,0x103);p.camera.x=-100;p.camera.y=40;p.camera.yaw=0;self.assertTrue(p.use_door());self.assertIsNone(p.remote_world);self.assertEqual(p.objects()[0]['x'],100);p.close();self.assertFalse(self.errors)
    def test_exterior_cell_after_gate(self):
        from test_world_gates import GateTests
        a=self.a;fixture=GateTests();fixture.f=self.f;fixture.add_mojave();a.game_master=fixture.f.m;w=a.world
        w.route=dict(kind='mojave',cell=0x109,door=0x102,x=-1000,y=500,z=640,angle=0,landing=dict(x=-1000,y=340,z=648,angle=0));w.arrival=dict(x=2048,y=2248,angle=0)
        cid=a.game_master.mojave_cells[(-1,0)].id;k=place(w,a.game_master,cid,x=-1000,y=500);p=self.enter();self.assertEqual(p.original_cell_id,cid);self.assertFalse(p.readonly_scene());slot=next(o['slot'] for o in p.objects() if o['ref']==-int(k));self.change(p,slot,x=-1200);self.assertEqual(w.original_areas[str(cid)]['objects'][k]['x'],-1200);before=deepcopy(w.original_areas);self.change(p,slot,x=100);self.assertEqual(w.original_areas,before);p.close();self.assertFalse(self.errors)
    def test_snap_numeric_preferences_and_alt_on_both_sides(self):
        from preferences import update_settings
        a=self.a;self.gate(a.world);k=place(a.world,a.game_master,0x103,x=-100);a.world.objects=[dict(slot=0,base=0x101,x=100,y=100,offset=0,angle=0,scale=1)]
        a.grid_snap.set(True);a.angle_snap.set(True);a.angle_step.set('90');a.grid_step.set('64');update_settings(a.preferences_path,interior_angle_snap=True,interior_angle_step=90,interior_grid_snap=True,interior_grid_step=64)
        p=self.enter();slot=next(o['slot'] for o in p.objects() if o['ref']==-int(k));p.selected=slot;o=dict(p.obj());p.drag=(0,0,o,'Rotate','Z');p.transform_drag(E(x=80,y=0,state=0));self.assertEqual(p.candidate['angle'],90);p.transform_drag(E(x=80,y=0,state=8|0x20000));self.assertEqual(p.candidate['angle'],70);p.transform_end();self.assertTrue(p.use_door());p.selected=0;o=dict(p.obj());p.drag=(0,0,o,'Rotate','Z');p.transform_drag(E(x=110,y=0,state=0));self.assertEqual(p.candidate['angle'],90);p.transform_drag(E(x=80,y=0,state=8|0x20000));self.assertEqual(p.candidate['angle'],40);p.transform_end();self.assertEqual(a.world.objects[0]['angle'],40);p.close();self.assertFalse(self.errors)
    def test_stale_remote_transform_and_invalid_link_edit_rejected(self):
        from multiworld import connect
        from test_door_network import door
        a=self.a;w=a.world;w.objects=[door(0,2048,2248)];w.objects[0]['angle']=0
        w=add(w,'Second','Second',size=1,relief=0);w.objects=[door(0,3000,3000),dict(slot=1,base=0x101,x=500,y=500,offset=0,angle=0,scale=1)];w.objects[0]['angle']=0
        connect(w,a.game_master,(0,-1,0),(1,-1,0));a.world=switch(w,0);a.sync();a.update();p=a.open_game_preview();a.update();p.camera.x=2048;p.camera.y=2088;p.camera.z=a.world.height(2048,2248)+32+EYE_HEIGHT;p.camera.yaw=0;self.assertTrue(p.use_door());before=len(a.undo);self.change(p,0,angle_x=90);self.assertEqual(worlds(a.world)[1].objects[0].get('angle_x',0),0);self.assertEqual(len(a.undo),before)
        p.selected=1;o=dict(p.obj());p.drag=(0,0,o,'Move','X');p.candidate=dict(o,x=999);worlds(a.world)[1].objects[1]['x']=600;p.transform_end();self.assertEqual(worlds(a.world)[1].objects[1]['x'],600);self.assertEqual(len(a.undo),before);p.close();self.assertFalse(self.errors)
