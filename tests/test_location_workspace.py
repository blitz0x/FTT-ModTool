import unittest
from unittest.mock import patch
from app import App
from core import World
from interiors import new_cell
from test_door_network import door
from multiworld import add,switch,connect
import test_core

class IntegratedLocations(unittest.TestCase):
    def setUp(self):
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):self.a=App(f.root/'settings.json')
        a=self.a;self.addCleanup(a.destroy);a.game_master=f.m;a.world=World(size=2,relief=0);a.world.objects=[door(0,1000,1000)]
        for n in ('Store','Basement'):
            c=new_cell(a.world,n);c['objects']=[door(0,4000,4000)];a.world.interiors.append(c)
        a.sync();a.update();self.errors=[];a.report_callback_exception=lambda *e:self.errors.append(e)
    def test_embed_and_restore(self):
        a=self.a;d=a.open_interiors(0);a.update();self.assertIs(d.winfo_toplevel(),a);self.assertTrue(d.winfo_ismapped());self.assertFalse(a.canvas.winfo_ismapped());d.camera.x=1234;d.obj_slot=0;d.tool.set('Move');d.cut.set(True)
        a.locations.open((0,1));a.update();self.assertEqual(d.cell_slot,1);self.assertNotEqual(d.camera.x,1234);d.camera.x=5678
        a.locations.open((0,-1));a.update();self.assertTrue(a.canvas.winfo_ismapped());self.assertFalse(d.winfo_ismapped());a.locations.open((0,0));a.update();self.assertEqual(d.camera.x,1234);self.assertEqual(d.obj_slot,0);self.assertEqual(d.tool.get(),'Move');self.assertTrue(d.cut.get())
        a.select_workflow('Home');a.update();self.assertFalse(d.winfo_ismapped());a.select_workflow('World Builder');a.update();self.assertTrue(d.winfo_ismapped());self.assertFalse(a.canvas.winfo_ismapped());self.assertEqual(d.camera.x,1234);self.assertFalse(self.errors)
    def test_doors_and_cross_world(self):
        from ftt.travel.door_network import connect as local
        a=self.a;local(a.world,a.game_master,(-1,0),(0,0));a.locations.open((0,-1));a.selected=0;self.assertTrue(a.locations.follow_selected());self.assertEqual(a.locations.active,(0,0));self.assertEqual(a.interior_window.obj_slot,0);self.assertTrue(a.locations.follow_selected());self.assertEqual(a.locations.active,(0,-1))
        a.world=add(a.world,'Other','OtherExterior',2,relief=0);a.world.objects=[door(0,1000,1000)];a.world=switch(a.world,0);connect(a.world,a.game_master,(0,1,0),(1,-1,0));a.sync();a.locations.open((0,1));a.interior_window.obj_slot=0;a.interior_window.camera.x=4567;self.assertTrue(a.locations.follow_selected());self.assertEqual(a.world.world_slot,1);self.assertTrue(a.locations.follow_selected());self.assertEqual(a.locations.active,(0,1));self.assertEqual(a.interior_window.obj_slot,0);self.assertFalse(self.errors)
    def test_empty_project(self):
        a=self.a;a.world.interiors=[];a.sync();d=a.open_interiors();a.update();self.assertTrue(a.locations.visible_interior());self.assertTrue(d.winfo_ismapped());self.assertFalse(a.canvas.winfo_ismapped())
        with patch('interior_ui.simpledialog.askstring',return_value='New room'):d.create_cell()
        a.update();self.assertEqual(a.locations.active,(0,0));self.assertEqual(d.cell()['name'],'New room');self.assertFalse(self.errors)

    def test_location_navigation_does_not_save(self):
        from pathlib import Path
        from core import World
        a=self.a;a.world=add(a.world,'Other','OtherExterior',1,relief=0);a.world=switch(a.world,0);a.sync()
        a.project=Path(a.preferences_path).with_name('multi.nvfw.json');a.project_stamp=None
        self.assertTrue(a.autosave());self.assertFalse(a.recovery_changed());saved=a.project.read_bytes()
        if a.auto_timer is not None:a.after_cancel(a.auto_timer);a.auto_timer=None
        with patch('app.atomic_text',side_effect=AssertionError('navigation must not write')):
            self.assertTrue(a.locations.open((1,-1)));self.assertFalse(a.recovery_changed())
            a.autosave_tick();a.after_cancel(a.auto_timer);a.auto_timer=None
            self.assertTrue(a.locations.open((0,0)));self.assertFalse(a.recovery_changed())
            self.assertTrue(a.locations.open((1,-1)));self.assertFalse(a.recovery_changed())
            a.autosave_tick();a.after_cancel(a.auto_timer);a.auto_timer=None
        self.assertEqual(a.project.read_bytes(),saved)
        a.world.name='Edited Other';a.name.set('Edited Other');self.assertTrue(a.locations.open((0,-1)))
        self.assertTrue(a.recovery_changed());self.assertTrue(a.autosave());self.assertEqual(switch(World.load(a.project),1).name,'Edited Other');self.assertFalse(a.recovery_changed())
        self.assertTrue(a.locations.open((1,-1)));self.assertFalse(a.recovery_changed())
        with patch('app.atomic_text',wraps=__import__('session').atomic_text) as writes:
            self.assertTrue(a.autosave());self.assertNotIn(a.project,[call.args[0] for call in writes.call_args_list])
        self.assertFalse(self.errors)
