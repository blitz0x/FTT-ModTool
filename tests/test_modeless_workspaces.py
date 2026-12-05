import unittest, time, queue, threading
from unittest.mock import patch
from core import World
from interiors import new_cell
from test_door_network import door
import test_core

class ModelessWorkspaces(unittest.TestCase):
    def setUp(self):
        from app import App
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):self.app=App(f.root/'settings.json')
        self.addCleanup(self.app.destroy);self.app.game_master=f.m
        w=self.app.world=World(size=1,relief=0);w.objects=[door(0)];c=new_cell(w,'Room');c['objects']=[door(0,4000,4000)];w.interiors.append(c)
        self.app.sync();self.app.update();self.errors=[];self.app.report_callback_exception=lambda *args:self.errors.append(args)
    def test_travel_interior_explorer_navigation_coexist(self):
        a=self.app;interior=a.open_interiors();travel=a.open_door_network((-1,0),interior);a.update()
        self.assertIs(travel.winfo_toplevel(),a);self.assertFalse(interior.winfo_ismapped());self.assertIsNone(a.grab_current())
        picker=travel.pick_door(1);a.update();self.assertIsNone(a.grab_current())
        interior.commit('Place additional door',lambda:interior.cell()['objects'].append(door(1,4500,4000)))
        picker.focus_force();picker.event_generate('<FocusIn>');a.update();self.assertIn('0:1',picker.items)
        picker.close();travel.apply_picked_door(1,(0,0));travel.save_pair();a.update();self.assertEqual(len(a.world.door_links),1)
        travel.show_door(0);a.update();self.assertFalse(travel.winfo_exists());self.assertTrue(interior.winfo_exists());self.assertEqual(a.workflows.active,'World Builder')
        explorer=a.open_project_explorer();nav=a.open_navigation();a.update();self.assertTrue(explorer.winfo_exists());self.assertTrue(nav.winfo_exists());self.assertIsNone(a.grab_current());self.assertFalse(self.errors)
    def test_stale_generation_and_context_switch(self):
        a=self.app;n=a.open_navigation();a.update();w=a.world;q=queue.Queue();q.put(({'0,0':[1]*256},'done'));n.generation_revision=a.workspace_revision;n.generation=(threading.Event(),q,w,a.game_master)
        a.snapshot('Change object');w.objects[0]['x']+=1;a.finish_edit();n.poll_generation();self.assertFalse(n.cells());self.assertIn('changed',n.status.get())
        from multiworld import add,switch
        a.world=switch(add(a.world,'Another','AnotherExterior',1),0);a.sync();i=a.open_interiors();t=a.open_door_network((-1,0));e=a.open_project_explorer();a.update()
        self.assertTrue(a.switch_exterior(1));a.update();self.assertFalse(i.winfo_exists());self.assertFalse(t.winfo_exists());self.assertFalse(n.winfo_exists());self.assertTrue(e.winfo_exists());self.assertIsNone(a.grab_current());self.assertFalse(self.errors)
    def test_remaster_does_not_grab(self):
        from PIL import Image
        from ftt.materials.texture_import import encode_dds
        from texture_remaster_ui import RemasterDialog
        a=self.app;raw=encode_dds(Image.new('RGBA',(16,16),(50,100,120,255)));d=RemasterDialog(a,raw,lambda _:None,a.mesh_executor);a.update();self.assertIsNone(a.grab_current());i=a.open_interiors();self.assertTrue(i.winfo_exists());d.close();self.assertTrue(i.winfo_exists());self.assertIsNone(a.grab_current())
