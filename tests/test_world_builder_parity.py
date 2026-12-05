import unittest
from copy import deepcopy
from types import SimpleNamespace
from tkinter import ttk
from test_world_toolbar import descendants
import test_original_workspace

class WorldBuilderParity(unittest.TestCase):
    setUp=test_original_workspace.Integration.setUp
    app=test_original_workspace.Integration.app
    def open(self,cid):
        a=self.app();a.geometry('1500x850');a.set_original_area_included(cid,True);self.assertTrue(a.locations.open((-1,cid)));a.update();return a,a.locations.original_editor.scene
    def test_placement_controls_in_both_original_locations(self):
        a,s=self.open(0x106)
        for cid in (0x106,0x103):
            if cid==0x103:
                a.set_original_area_included(cid,True);self.assertTrue(a.locations.open((-1,cid)));a.update();s=a.locations.original_editor.scene
            labels={w.cget('text') for w in descendants(s.edit_flow) if isinstance(w,ttk.Checkbutton)}
            self.assertTrue({'Ghost','Ground'}.isdisjoint(labels))
            radios={w.cget('text'):w for w in descendants(s.inspector.location_content) if isinstance(w,ttk.Radiobutton)}
            radios['Click fixed Z plane'].invoke();self.assertEqual(s.mode.get(),'Plane')
            radios['Click loaded surface'].invoke();self.assertEqual(s.mode.get(),'Surface')
            self.assertFalse(self.errors)
    def test_original_exterior_tools_are_shared_and_guarded(self):
        a,s=self.open(0x106);self.assertEqual(set(s.tool_buttons),set(a.tool_buttons));before=deepcopy(a.world.__dict__);base=a.game_master.path.read_bytes()
        for name in ('Raise','Lower','Flatten','Smooth','Scatter','Paint','Erase','Road'):
            b=s.tool_buttons[name];self.assertTrue(b.instate(['disabled']));b.invoke()
        s.key_down(SimpleNamespace(keysym='6',state=0));self.assertEqual(s.tool.get(),'Select');self.assertEqual(before,a.world.__dict__);self.assertEqual(base,a.game_master.path.read_bytes())
        checks=[w for w in descendants(s) if isinstance(w,ttk.Checkbutton)];self.assertEqual([w.cget('text') for w in checks].count('Lighting'),1)
        self.assertTrue(s.visibility_buttons['Roads'].instate(['disabled']));self.assertEqual([s.right_tabs.tab(i,'text') for i in s.right_tabs.tabs()],['Asset library','Placed objects','Prefabs'])
        self.assertFalse(self.errors)
    def test_original_view_selector_and_tab_restore(self):
        a,s=self.open(0x106);s.view_mode.set('Map');s.set_original_view();self.assertEqual(s.camera.pitch,90);a.set_original_area_included(0x103,True);a.locations.open((-1,0x103));a.update();a.locations.open((-1,0x106));a.update();s=a.locations.original_editor.scene;self.assertEqual(s.view_mode.get(),'Map');self.assertEqual(s.camera.pitch,90);s.top();self.assertEqual(s.view_mode.get(),'3D terrain');self.assertNotEqual(s.camera.pitch,90);self.assertFalse(self.errors)
    def test_interior_library_and_scrub(self):
        a,s=self.open(0x103);self.assertEqual(s.category.get(),'Floors');self.assertTrue(s.search_entry.winfo_ismapped());s.category.set('Search all');s.query.set('TestRock');self.assertTrue(s.select_by_id(0x101));s.add_at(20,40,12);a.update();before=len(a.undo);s.scrub_start(SimpleNamespace(x_root=100),'scale');s.scrub_move(SimpleNamespace(x_root=120,state=0));s.scrub_move(SimpleNamespace(x_root=130,state=0));s.scrub_end();a.update();self.assertGreater(s.target()['scale'],1);self.assertEqual(len(a.undo),before+1);a.undo_action();a.update();self.assertEqual(s.target()['scale'],1);self.assertFalse(self.errors)

    def test_filter_selects_stable_exterior_slot_and_inline_transform(self):
        a=self.app();a.locations.open((a.world.world_slot,-1));a.world.objects=[dict(slot=10,base=0x101,x=100,y=200,offset=0,angle=0,scale=1),dict(slot=20,base=0x101,x=200,y=200,offset=0,angle=0,scale=1)];a.refresh_objects();a.update()
        a.placed_objects.query.set('020');self.assertEqual(a.objects.size(),1);a.objects.selection_set(0);a.object_select();self.assertEqual(a.selected,1)
        self.assertEqual(a.inline_vars['x'].get(),'200');a.inline_vars['x'].set('250');a.apply_inline_transform();self.assertEqual(a.world.objects[1]['x'],250);self.assertEqual(a.world.objects[0]['x'],100)
        a.undo_action();self.assertEqual(a.world.objects[1]['x'],200);self.assertFalse(self.errors)
    def test_original_filter_duplicate_and_camera(self):
        a,s=self.open(0x103);s.category.set('Search all');s.query.set('TestRock');self.assertTrue(s.select_by_id(0x101));k=s.add_at(20,40,12);s.object_filter.set('Added');self.assertEqual(s.objects.size(),1);s.objects.selection_set(0);s.list_select();self.assertEqual(s.selected,-int(k))
        before=deepcopy(a.world.original_areas);s.duplicate();a.update();self.assertEqual(len(s.area()['objects']),2);self.assertEqual(s.target()['x'],20+(s.grid_step_value() or 128));self.assertNotEqual(s.selected,-int(k));a.undo_action();a.update();self.assertEqual(a.world.original_areas,before)
        before=deepcopy(a.world.original_areas);a.geck_enabled.set(True);s.key_down(SimpleNamespace(keysym='Shift_L',state=0));old=s.camera.yaw;s.hover(SimpleNamespace(x=100,y=100));s.hover(SimpleNamespace(x=130,y=110));self.assertNotEqual(s.camera.yaw,old);s.camera_release(SimpleNamespace(keysym='Shift_L'));self.assertFalse(s.camera_held);self.assertEqual(a.world.original_areas,before);self.assertFalse(self.errors)
