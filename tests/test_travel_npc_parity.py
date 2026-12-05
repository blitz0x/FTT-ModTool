from world_capacity import generated_door_slot
import unittest
from unittest.mock import patch
from test_original_workspace import Integration
from ftt.actors.npc_placement import set_placement
from ftt.travel.original_travel import local_gates,original_cell
from multiworld import add,switch
from world_gates import put
from narrative import state

class Parity(unittest.TestCase):
    setUp=Integration.setUp
    app=Integration.app
    def test_shared_placement_validation(self):
        old=self.w.narrative
        p=set_placement(self.w,self.n,(-1,0x103),(-123,56,24),450,master=self.m)
        self.assertEqual(p['npcs'][self.n]['placement'],dict(world=-1,cell=0x103,x=-123,y=56,z=24,angle=90))
        self.assertIs(self.w.narrative,old)
        with self.assertRaises(ValueError):set_placement(self.w,self.n,(-1,0x106),(-1,56,24),0,master=self.m)
        self.w.narrative=set_placement(self.w,self.n,(-1,0x106),(100,56,24),0,master=self.m)
        self.assertEqual(self.w.narrative['npcs'][self.n]['placement']['grid'],[0,0])
    def test_gate_identity_and_round_trip(self):
        a=self.app();w=a.world;w.route=dict(cell=0x103,door=0x102,x=100,y=200,z=10,angle=30)
        w=add(w,'Other','Other',size=1);w.route=dict(cell=0x103,door=0x102,x=400,y=700,z=10,angle=0);w=switch(w,0);a.world=w;a.sync();a.update()
        self.assertEqual([r[:2] for r in local_gates(w,self.m,0x103)],[(0,0),(1,0)])
        self.assertTrue(a.locations.open((-1,0x103)));a.update();v=a.locations.original_editor
        self.assertTrue(v.select_gate(1,0));self.assertTrue(v.follow_gate());a.update();self.assertEqual(a.world.world_slot,1);self.assertEqual(a.generated_selection,1000000)
        self.assertTrue(a.locations.follow_selected());a.update();v=a.locations.original_editor;self.assertEqual(v.gate_rows[v.gate_choice.get()][:2],(1,0));self.assertFalse(self.errors)
        n=v.connections();a.update();self.assertIsNotNone(n);self.assertEqual(n.vanilla.values['x'].get(),'400');n.close()
    def test_new_gate_presets_cell_and_unplace(self):
        a=self.app();a.set_original_area_included(0x103,True);self.assertTrue(a.locations.open((-1,0x103)));a.update();v=a.locations.original_editor
        self.assertTrue(v.edit());v.accept_position(dict(x=-123,y=56,offset=24,angle=90));a.update();self.assertFalse(v.unplace_btn.instate(['disabled']))
        with patch('dark_dialogs.messagebox.askyesno',return_value=True):v.unplace()
        self.assertIsNone(state(a.world)['npcs'][self.n]['placement']);a.undo_action();self.assertEqual(state(a.world)['npcs'][self.n]['placement']['x'],-123)
        n=v.new_gate();a.update();self.assertIsNotNone(n);r=n.vanilla;self.assertEqual(r.ids['cell'][r.labels['cell'].get()],0x103);self.assertIsNone(r.selected_route());self.assertFalse(self.errors)
        n.close(force=True)
    def test_gate_draft_guard_and_direct_landing(self):
        a=self.app();a.world.route=dict(cell=0x103,door=0x102,x=100,y=200,z=10,angle=30);a.sync();a.update()
        self.assertTrue(a.locations.open((-1,0x103)));a.update();v=a.locations.original_editor
        v.scene.draw();self.assertTrue(v.scene.canvas.find_withtag('original-gate:0:0'))
        picker=v.edit_arrival();a.update();self.assertIsNotNone(picker);self.assertEqual(picker.selected,'landing');picker.close()
        route=a.travel_window.vanilla;route.new_gate();route.dest['x'].set('1200');before=route.state()
        with patch('ftt.travel.vanilla_travel_ui.messagebox.askyesno',return_value=False):self.assertFalse(route.new_at_original(0x106))
        self.assertEqual(route.state(),before);self.assertEqual(a.world.route['cell'],0x103)
        with patch('ftt.travel.vanilla_travel_ui.messagebox.askyesno',return_value=True):self.assertTrue(route.new_at_original(0x106))
        self.assertEqual(route.ids['cell'][route.labels['cell'].get()],(0,0));self.assertEqual(route.slot,1);self.assertIsNone(route.selected_route());a.travel_window.close(force=True)
    def test_generated_interior_entrance_roundtrip(self):
        from interiors import new_cell
        from test_door_network import door
        from ftt.travel.travel import set_link
        from test_travel import link
        a=self.app();c=new_cell(a.world,'Room');c['objects']=[door(0,4000,4000)];a.world.interiors.append(c);set_link(a.world,self.m,0,0,link());a.sync()
        self.assertTrue(a.locations.open((0,0)));a.interior_window.select_many((0,));self.assertTrue(a.locations.follow_selected());self.assertEqual(a.generated_selection,generated_door_slot(0,0));self.assertTrue(a.locations.follow_selected());self.assertEqual(a.locations.active,(0,0));self.assertEqual(a.interior_window.obj_slot,0);self.assertFalse(self.errors)
