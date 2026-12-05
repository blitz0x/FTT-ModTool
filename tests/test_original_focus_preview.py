import time, unittest
from copy import deepcopy
from unittest.mock import patch
from test_world_builder_parity import WorldBuilderParity
from test_original_workspace import Integration
from game_preview import EYE_HEIGHT
from types import SimpleNamespace as E

class OriginalFocusPreview(unittest.TestCase):
    setUp=Integration.setUp
    app=Integration.app
    open=WorldBuilderParity.open
    def pump(self,a,seconds=.15):
        until=time.monotonic()+seconds
        while time.monotonic()<until:a.update();time.sleep(.01)
    def test_f11_overlay_and_restore_both_types(self):
        a=self.app();a.geometry("1300x800")
        for cid in (0x103,0x106):
            a.set_original_area_included(cid,True);a.locations.open((-1,cid));a.update();s=a.locations.original_editor.scene;w=a.locations.original_editor;f=w.focus;a.focus_force();s.canvas.focus_force();a.update()
            root=list(a.pack_slaves());body=list(s.inspector.master.pack_slaves());center=list(s.canvas.master.pack_slaves());before=deepcopy(a.world.__dict__);camera=(s.camera.x,s.camera.y,s.camera.z,s.camera.yaw);canvas=s.canvas
            s.canvas.event_generate('<F11>');self.pump(a);self.assertTrue(f.active);self.assertFalse(a.locations.bar.winfo_ismapped());self.assertIs(s.canvas,canvas);self.assertFalse(s.inspector.winfo_ismapped())
            f.pinned.set(True);f.pin_changed();self.pump(a);self.assertTrue(f.right.winfo_ismapped());self.assertEqual(f.progress,1)
            f.dismiss();self.pump(a);self.assertFalse(f.right.winfo_ismapped());f.toggle_inspector();a.update();self.assertTrue(s.inspector.winfo_ismapped());f.toggle_inspector();a.update()
            s.canvas.event_generate('<F2>');self.pump(a);self.assertFalse(s.viewbar.winfo_ismapped());s.canvas.event_generate('<F2>');self.pump(a);self.assertTrue(s.viewbar.winfo_ismapped())
            s.canvas.event_generate('<Escape>');self.pump(a);self.assertFalse(f.active);self.assertEqual(list(a.pack_slaves()),root);self.assertEqual(list(s.inspector.master.pack_slaves()),body);self.assertEqual(list(s.canvas.master.pack_slaves()),center);self.assertEqual(camera,(s.camera.x,s.camera.y,s.camera.z,s.camera.yaw));self.assertEqual(a.world.__dict__,before);self.assertFalse(self.errors)
    def test_switch_tab_while_fullscreen(self):
        a,s=self.open(0x103);f=a.locations.original_editor.focus;f.enter();self.pump(a);self.assertTrue(a.locations.open((a.world.world_slot,-1)));self.pump(a);self.assertFalse(f.active);self.assertIsNone(f.timer);self.assertTrue(a.canvas.winfo_ismapped());self.assertTrue(a.locations.bar.winfo_ismapped());self.assertFalse(self.errors)
    def test_direct_preview_without_gate_and_switch_location(self):
        a,s=self.open(0x103);a.use_gl.set(True);a.initialize_renderer();a.update()
        if not a.renderer:self.skipTest(a.renderer_error)
        s.category.set('Search all');s.query.set('TestRock');self.assertTrue(s.select_by_id(0x101));s.add_at(-100,-200,12);s.camera.x=-100;s.camera.y=-200;s.plane.set('12');a.update();before=deepcopy(a.world.__dict__);master=a.game_master.path.read_bytes()
        p=a.open_game_preview();a.update();p.draw();self.assertTrue(p.is_original());self.assertFalse(p.readonly_scene());self.assertIsNone(p.location());self.assertIsNone(p.original_terrain);self.assertEqual((p.camera.x,p.camera.y),(-100,-200));self.assertTrue(any(o['x']==-100 and o['y']==-200 for o in p.objects()));self.assertIn('Editable original scene',p.status.get());self.assertFalse(p.tools_check.instate(['disabled']));self.assertIsNotNone(p.photo);self.assertFalse(p.use_door());p.show_tools.set(True);p.toggle_tools();self.assertTrue(p.floating.winfo_manager());self.assertIsNone(p.obj());self.assertIsNone(p.collision_cache.scene(p).limits)
        p.camera.x=42;p.reset();self.assertEqual(p.camera.x,-100);p.speed.set('512');p.save_speed();p.close();a.update();self.assertEqual(a.world.__dict__,before);self.assertEqual(a.game_master.path.read_bytes(),master)
        a.set_original_area_included(0x106,True);a.locations.open((-1,0x106));a.update();s=a.locations.original_editor.scene;p=a.open_game_preview();a.update();p.draw();self.assertEqual(p.original_cell_id,0x106);self.assertIsNotNone(p.original_terrain);self.assertIsNone(p.ground);self.assertIsNotNone(p.photo);self.assertEqual(p.speed.get(),'512');self.assertFalse(p.night_button.instate(['disabled']));self.assertIsNotNone(p.collision_cache.scene(p).limits);p.close();self.assertFalse(self.errors)
    def test_direct_preview_uses_existing_gate(self):
        a,s=self.open(0x103);a.world.route=dict(cell=0x103,door=0x102,x=-100,y=200,z=10,angle=0,landing=dict(x=-100,y=40,z=18,angle=0));a.world.arrival=dict(x=2048,y=2248,angle=0);a.use_gl.set(True);a.initialize_renderer();a.update()
        if not a.renderer:self.skipTest(a.renderer_error)
        p=a.open_game_preview();a.update();p.fly.set(True);p.physics_changed();p.camera.x=-100;p.camera.y=40;p.camera.z=18+EYE_HEIGHT;p.camera.yaw=0;self.assertTrue(p.use_door());self.assertFalse(p.is_original());self.assertIsNone(p.original_cell_id);self.assertEqual(p.location(),-1);p.close();self.assertFalse(self.errors)

    def test_direct_negative_mojave_gate_and_geometry(self):
        from test_world_gates import GateTests
        from test_core import Tests
        from core import World
        from ftt.travel.door_network import VANILLA
        from preview_travel import original_cell_gate,original_cell_scene
        fixture=GateTests();fixture.f=E(m=self.m);fixture.add_mojave();self.m=fixture.f.m
        a=self.app();a.geometry('1300x800');a.set_original_area_included(0x111,True);a.locations.open((-1,0x111));a.update();s=a.locations.original_editor.scene
        a.world.route=dict(kind='mojave',cell=0x109,door=0x102,x=-1000,y=500,z=640,angle=0,landing=dict(x=-1000,y=340,z=648,angle=0));a.world.arrival=dict(x=2048,y=2248,angle=0)
        self.assertEqual(original_cell_gate(a.world,0x111,a.game_master),VANILLA);self.assertIsNone(original_cell_gate(a.world,0x106,a.game_master));rows,terrain,_,_=original_cell_scene(a.world,0x111,a.game_master);self.assertTrue(any(o['x']==-1000 for o in rows));self.assertEqual(terrain[1]['x'],-4096)
        a.use_gl.set(True);a.initialize_renderer();a.update()
        if not a.renderer:self.skipTest(a.renderer_error)
        s.camera.x=-1000;s.camera.y=340;s.plane.set('640');p=a.open_game_preview();a.update();p.draw();self.assertEqual(p.location(),VANILLA);self.assertEqual(p.original_cell_id,0x111);self.assertEqual(p.camera.x,-1000);self.assertEqual(p.collision_cache.scene(p).limits,(-4096,0,0,4096));self.assertIn('Editable original scene',p.status.get());p.fly.set(True);p.physics_changed();p.camera.x=-1000;p.camera.y=340;p.camera.z=648+EYE_HEIGHT;p.camera.yaw=0;self.assertTrue(p.use_door());self.assertEqual(p.location(),-1);p.close();self.assertFalse(self.errors)
