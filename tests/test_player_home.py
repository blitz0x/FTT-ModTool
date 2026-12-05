import unittest
from core import Master,record,z,group,export,walk,U,World
from ftt.construction.player_home import houses,transform,build_home
from ftt.construction.housing_templates import copy_layout
from workflow_wizards import open_task
from multiworld import worlds
import test_housing_copy as fixture

class PlayerHome(unittest.TestCase):
    def setUp(self):
        f=fixture.HousingCopy();f.setUp();self.addCleanup(f.doCleanups);self.a=f.a;self.f=f
        m=self.a.game_master;m.path.write_bytes(m.path.read_bytes()+group(0,'STAT',record('STAT',0x600,[('EDID',z('TestHouseExterior')),('MODL',z('house.nif'))]))+group(0,'DOOR',record('DOOR',0x102,[('EDID',z('TestDoor')),('MODL',z('door.nif'))])))
        self.a.game_master=Master(m.path);self.a.sync();self.a.update()
    def exterior(self):
        a=self.a;self.assertTrue(a.locations.create_exterior('Garden','GardenTest',1,42,0,texture=0x100));return a.world
    def test_no_exterior_cancel(self):
        a=self.a;d=open_task(a,'home');self.assertIsNone(d.slot);self.assertTrue(d.finish_btn.instate(['disabled']));self.assertIs(d,open_task(a,'home'));d.destroy();self.assertFalse(a.world.interiors);self.assertTrue(a.world.draft_anchor)
    def test_actual_workflow_export_and_undo(self):
        a=self.a;w=self.exterior();d=open_task(a,'home');self.assertIn(0x600,[e.id for e in houses(a.game_master)]);self.assertEqual(d.slot,w.world_slot);d.house=a.game_master.entries[0x600];d.refresh();picker=d.place_house();a.update();# place using the same visual picker callback and terrain-relative height
        picker=d.grab_current();self.assertTrue(picker.asset_mode);self.assertEqual(picker.door_id,0x600);picker.update_target(dict(x=2000.,y=2000.,offset=0.,angle=90.));picker.apply();a.update();self.assertIsNotNone(d.house_pose);self.assertFalse(a.world.objects)
        d.door=a.game_master.entries[0x102];d.place_door();a.update();picker=d.grab_current();self.assertEqual(picker.door_id,0x102);self.assertTrue(any(o['base']==0x600 for o in picker.refs));picker.update_target(dict(x=2200.,y=2000.,offset=0.,angle=90.));picker.apply();a.update();self.assertIsNotNone(d.door_pose)
        h=d.choose_layout();a.update();
        if h.job is not None:h.after_cancel(h.job);h.job=None
        h.load(0x400);self.assertIsNotNone(h.layout,h.status.get());self.assertTrue(h.submit());a.update();self.assertIsNotNone(d.layout);self.assertTrue(d.inside.get());self.assertTrue(d.submit());a.update();self.assertEqual(len(a.world.objects),2);self.assertEqual(len(a.world.interiors),1);self.assertEqual(len(a.world.door_links),1);self.assertTrue(a.save());loaded=World.load(a.project);self.assertEqual(loaded.door_links,a.world.door_links)
        out=self.f.f.f.root/'Home.esp';export(loaded,a.game_master,out);refs=[r for r in walk(out.read_bytes()) if 'XTEL' in r.fields()];self.assertEqual(len(refs),2);self.assertEqual(U('<I',refs[0].fields()['XTEL'])[0],refs[1].id);self.assertEqual(U('<I',refs[1].fields()['XTEL'])[0],refs[0].id)
        a.undo_action();self.assertFalse(a.world.objects);self.assertFalse(a.world.interiors);a.redo_action();self.assertEqual(len(a.world.objects),2)
    def test_atomic_bad_door(self):
        a=self.a;w=self.exterior();p=copy_layout(a.game_master,0x400);house=transform(0x600,dict(x=1000,y=1000,offset=0,angle=0),w);door=transform(0x102,dict(x=1100,y=1000,offset=0,angle=0),w)
        with self.assertRaises(ValueError):build_home(w,a.game_master,w.world_slot,'Bad',house,door,p,999)
        self.assertFalse(w.objects);self.assertFalse(w.interiors)
