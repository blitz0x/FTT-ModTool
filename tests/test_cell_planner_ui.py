import unittest
from unittest.mock import patch
from app import App
from core import World
from multiworld import add,switch
from test_door_network import door
import test_core

class PlannerUI(unittest.TestCase):
    def test_planner_focus_selection_and_world_switch(self):
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=f.m;a.world=World(size=3,relief=0);a.world.objects=[door(0,1000,1000),door(3,6000,6000)]
        a.world=add(a.world,'Second','SecondArea',2,relief=0);a.world.objects=[door(8,6000,1000)];a.world=switch(a.world,0);a.sync();a.update();errors=[];a.report_callback_exception=lambda *e:errors.append(e)
        p=a.open_cell_planner();a.update();self.assertIs(a.open_cell_planner(),p);p.area=(1,1,1,1);p.update_area();self.assertEqual(p.row_slots,[3]);self.assertIn('1 references',p.summary.get());p.select_area();a.update();self.assertEqual(a.selected_indices(),[1]);self.assertEqual(a.view.camera.x,6144)
        p.slot=1;p.area=(1,0,1,0);p.refresh();p.rows.selection_set(0);p.focus_reference();a.update();self.assertEqual(a.world.world_slot,1);self.assertEqual(a.world.objects[a.selected]['slot'],8);self.assertFalse(errors)
