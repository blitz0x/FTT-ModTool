import unittest
import test_world_toolbar
from scene_toolbar import TERRAIN_TOOLS

class DrawerTests(unittest.TestCase):
    setUp=test_world_toolbar.WorldToolbarTests.setUp
    def test_terrain_toggle_and_shortcuts(self):
        a=self.app;drawer=a.focus_view.brush.terrain_drawer
        self.assertFalse(drawer.opened)
        initial=a.canvas.winfo_height()
        for name in TERRAIN_TOOLS:
            if name in a.tool_buttons:self.assertFalse(a.tool_buttons[name].winfo_ismapped())
        self.assertFalse(a.focus_view.brush.advanced_sculpt.winfo_ismapped())
        a.activate_tool_hotkey('Raise');a.update()
        self.assertTrue(drawer.opened);self.assertTrue(a.radius_slider.winfo_ismapped())
        self.assertEqual(a.tool.get(),'Raise')
        self.assertGreater(initial,a.canvas.winfo_height())
        drawer.button.invoke();a.update()
        self.assertEqual(a.tool.get(),'Select');self.assertFalse(a.radius_slider.winfo_ismapped())
        self.assertFalse(drawer.opened);self.assertEqual(a.canvas.winfo_height(),initial)
        for name in TERRAIN_TOOLS:
            if name in a.tool_buttons:self.assertFalse(a.tool_buttons[name].winfo_ismapped())
        self.assertFalse(a.focus_view.brush.advanced_sculpt.winfo_ismapped())
    def test_npc_drawer(self):
        a=self.app;n=a.locations.npcs
        self.assertFalse(n.frame.winfo_ismapped());self.assertFalse(n.model_toggle.winfo_ismapped())
        a.locations.npc_button.invoke();a.update()
        self.assertTrue(n.active());self.assertTrue(n.model_toggle.winfo_ismapped())
        a.locations.npc_button.invoke();a.update()
        self.assertFalse(n.active());self.assertFalse(n.model_toggle.winfo_ismapped())
        self.assertEqual(a.locations.npc_button.cget('text'),'NPCs ▸')

class OriginalDrawerTests(unittest.TestCase):
    from test_original_workspace import Integration
    setUp=Integration.setUp
    app=Integration.app
    def test_original_drawers(self):
        a=self.app();n=a.locations.npcs
        for cid in (0x103,0x106):
            a.set_original_area_included(cid,True);self.assertTrue(a.locations.open((-1,cid)));a.update();v=a.locations.original_editor
            self.assertFalse(hasattr(v,'npc_drawer'));self.assertFalse(hasattr(v,'travel_drawer'))
            self.assertFalse(hasattr(v,'preview_btn'));self.assertTrue(a.locations.npc_button.winfo_ismapped())
            a.locations.npc_button.invoke();a.update();self.assertTrue(n.active());self.assertTrue(n.combo.winfo_ismapped())
            a.locations.npc_button.invoke();a.update();self.assertFalse(n.active());self.assertFalse(n.combo.winfo_ismapped())
        self.assertEqual(self.errors,[])
    def test_shared_original_placement_and_facing(self):
        from types import SimpleNamespace
        from narrative import state
        a=self.app();a.set_original_area_included(0x103,True);self.assertTrue(a.locations.open((-1,0x103)));a.update()
        v=a.locations.original_editor;n=a.locations.npcs;n.open(self.n);a.update();s=v.scene
        s.mode.set('Plane');s.plane.set('24');n.set_mode('Place / Move');s.draw()
        x,y,_=s.camera.project(-123,56,24);s.click(SimpleNamespace(x=x,y=y,state=0));a.update()
        p=state(a.world)['npcs'][self.n]['placement'];self.assertEqual((p['world'],p['cell']),(-1,0x103));self.assertAlmostEqual(p['x'],-123,places=4);self.assertAlmostEqual(p['y'],56,places=4);self.assertEqual(p['z'],24)
        self.assertIs(s,v.scene);self.assertIsNone(v.actor);self.assertEqual(n.mode,'Select')
        n.set_mode('Face toward');x,y,_=s.camera.project(0,56,24);s.click(SimpleNamespace(x=x,y=y,state=0));a.update();self.assertAlmostEqual(state(a.world)['npcs'][self.n]['placement']['angle'],90,places=4)
        n.fields['z'].set('30');n.apply();self.assertEqual(state(a.world)['npcs'][self.n]['placement']['z'],30)
        a.undo_action();self.assertEqual(state(a.world)['npcs'][self.n]['placement']['z'],24)
        self.assertTrue(a.locations.open((0,-1)));a.update();self.assertTrue(n.active());self.assertTrue(n.combo.winfo_ismapped());self.assertEqual(self.errors,[])
    def test_original_connections_creation_from_travel(self):
        a=self.app();a.set_original_area_included(0x103,True);self.assertTrue(a.locations.open((-1,0x103)));a.update()
        panel=a.open_door_network();a.update();self.assertIs(panel,a.workflows.travel_connections);self.assertTrue(panel.original_link.winfo_ismapped())
        win=panel.connect_original();a.update();self.assertIsNotNone(win);self.assertEqual(win.vanilla.ids['cell'][win.vanilla.labels['cell'].get()],0x103);win.close(force=True);self.assertEqual(self.errors,[])
    def test_new_npc_shared_location_context(self):
        from unittest.mock import patch
        a=self.app();a.set_original_area_included(0x103,True);self.assertTrue(a.locations.open((-1,0x103)));a.update();n=a.locations.npcs;n.open(self.n)
        with patch('narrative_ui.EditDialog') as dialog:
            n.new_npc();dialog.assert_called_once_with(a.workflows.narrative_panel,'npcs',None,location=(-1,0x103),guided=True)
        self.assertFalse(self.errors)
