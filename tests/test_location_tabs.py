"""Browser-style location tabs and independent per-project UI persistence."""
import unittest
from unittest.mock import patch
from pathlib import Path
from test_location_workspace import IntegratedLocations
from app import App
from core import World
from interiors import new_cell
from multiworld import add, switch

class Tabs(unittest.TestCase):
    setUp=IntegratedLocations.setUp
    def test_close_inactive_and_active(self):
        a=self.a; w=a.locations; a.geometry('1920x1000')
        self.assertTrue(w.open((0,0)));self.assertTrue(w.open((0,1)));a.update()
        before=a.world.interiors[:]; self.assertIn((0,0),w.tab_close_buttons)
        w.tab_close_buttons[(0,0)].invoke();a.update()
        self.assertEqual(w.active,(0,1));self.assertEqual(w.opened,[(0,-1),(0,1)])
        self.assertEqual(a.world.interiors,before)
        self.assertIn((0,1),w.tab_close_buttons);w.tab_close_buttons[(0,1)].invoke();a.update()
        self.assertEqual(w.active,(0,-1));self.assertEqual(w.opened,[(0,-1)])
        self.assertTrue(w.tab_close_buttons[(0,-1)].instate(['disabled']));self.assertFalse(self.errors)
    def test_per_project_restore_and_no_project_write(self):
        a=self.a;w=a.locations;a.project=Path(a.preferences_path).with_name('tabs.nvfw.json');a.autosave()
        saved=a.project.read_bytes();self.assertTrue(w.open((0,0)));self.assertTrue(w.open((0,1)))
        self.assertTrue(w.close_tab((0,0)));a.select_workflow('Home');a.update()
        self.assertEqual(w.opened,[(0,-1),(0,1)]); self.assertEqual(a.project.read_bytes(),saved)
        w.reset();w.load_tabs();self.assertEqual(w.pending_active,(0,1));self.assertEqual(a.workflows.active,'Home')
        a.select_workflow('World Builder');a.update();self.assertEqual(w.active,(0,1));self.assertEqual(w.opened,[(0,-1),(0,1)])
        # Another project gets its own tab state, not the previous project's tabs.
        prior=a.project; a.project=prior.with_name('other.nvfw.json');w.reset();w.load_tabs();self.assertEqual(w.opened,[(0,-1)])
        a.project=prior;w.reset();w.load_tabs();self.assertEqual(w.active,(0,1));self.assertEqual(w.opened,[(0,-1),(0,1)]);self.assertFalse(self.errors)
    def test_overflow_retains_tabs(self):
        a=self.a;w=a.locations
        for n in range(7):a.world.interiors.append(new_cell(a.world,f'Room {n}'))
        a.sync();a.geometry('1100x650');a.update()
        for c in a.world.interiors:self.assertTrue(w.open((0,c['slot'])))
        a.update();self.assertEqual(len(w.opened),10);self.assertIn(w.active,w.tab_close_buttons)
        self.assertTrue(any(x.winfo_class()=='TMenubutton' for x in w.tabs.winfo_children()));self.assertTrue(w.close_tab((0,0)));self.assertEqual(len(w.opened),9);self.assertFalse(self.errors)
    def test_actual_session_restart(self):
        a=self.a;w=a.locations;self.assertTrue(w.open((0,0)));self.assertTrue(w.open((0,1)));a.select_workflow('Home');a.autosave();w.remember_tabs()
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):b=App(a.preferences_path)
        self.addCleanup(b.destroy);b.game_master=a.game_master;b.locations.master_ready();b.select_workflow('World Builder');b.update()
        self.assertEqual(b.locations.active,(0,1));self.assertEqual(b.locations.opened,[(0,-1),(0,0),(0,1)])
    def test_cross_world_does_not_add_unrequested_exterior(self):
        a=self.a;w=a.locations;a.world=add(a.world,'Other','OtherExterior',1,relief=0);a.world.interiors.append(new_cell(a.world,'Other room'));a.world=switch(a.world,0);a.sync()
        self.assertTrue(w.open((1,0)));a.update();self.assertEqual(w.opened,[(0,-1),(1,0)]);self.assertTrue(w.close_tab((0,-1)));self.assertEqual(w.opened,[(1,0)]);self.assertTrue(w.close_tab((1,0)));self.assertEqual(w.opened,[(1,-1)]);self.assertFalse(self.errors)

class OriginalTabs(unittest.TestCase):
    from test_original_workspace import Integration as Fixture
    setUp=Fixture.setUp
    app=Fixture.app
    def test_original_restore_after_master_load(self):
        a=self.app();w=a.locations;self.assertTrue(a.set_original_area_included(0x106,True));self.assertTrue(w.open((-1,0x106)));a.update();a.select_workflow('Home');a.autosave();w.remember_tabs()
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):b=App(a.preferences_path)
        self.addCleanup(b.destroy);self.assertIsNone(b.game_master);self.assertEqual(b.locations.pending_active,(-1,0x106))
        b.select_workflow('World Builder');b.update();self.assertEqual(b.locations.pending_active,(-1,0x106))
        b.game_master=a.game_master;b.locations.master_ready();b.update();self.assertEqual(b.locations.active,(-1,0x106));self.assertEqual(b.locations.opened,[(0,-1),(-1,0x106)]);self.assertIsNotNone(b.locations.original_editor.scene.terrain)
    def test_declined_original_close_retains_tab(self):
        a=self.app();w=a.locations;self.assertTrue(a.set_original_area_included(0x103,True));self.assertTrue(w.open((-1,0x103)));a.update()
        with patch.object(w.original_editor,'confirm_leave',return_value=False):self.assertFalse(w.close_tab((-1,0x103)))
        self.assertEqual(w.active,(-1,0x103));self.assertIn((-1,0x103),w.opened)
