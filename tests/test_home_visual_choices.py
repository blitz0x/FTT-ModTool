import unittest
from types import SimpleNamespace
from core import Master,record,z,group,export,walk,U
from ftt.construction.player_home import houses,transform,build_home
from ftt.construction.housing_templates import copy_layout
from workflow_wizards import open_task
import test_player_home as fixture

class HomeVisualChoices(unittest.TestCase):
    def test_filter(self):
        names=['GSHouse01','NVShackExterior01','BLD11CorIn01','Bld10Mid02','BLD11EndL01','HouseWall01','HouseWindow01','TestTree','Warehouse01','BuildingWall01','CabinInterior01']
        m=SimpleNamespace(entries={i:SimpleNamespace(id=i,edid=n,name='',model='architecture\\house\\'+n+'.nif',typ='STAT') for i,n in enumerate(names)})
        self.assertEqual({e.edid for e in houses(m)},set(names[:2]));self.assertEqual({e.edid for e in houses(m,True)},set(names[:2]+['Warehouse01']))
    def setUp(self):
        f=fixture.PlayerHome();f.setUp();self.addCleanup(f.doCleanups);self.a=f.a;self.f=f
        m=self.a.game_master;m.path.write_bytes(m.path.read_bytes()+group(0,'DOOR',record('DOOR',0x601,[('EDID',z('AlternateDoor')),('MODL',z('otherdoor.nif'))])))
        self.a.game_master=Master(m.path);self.a.sync();self.a.update()
    def test_tile_preview_no_commit(self):
        from test_npc_visual_placement import persistent_fixture
        a=self.a;a.game_master=persistent_fixture(a.game_master);a.sync();a.update();d=open_task(a,'home');mp=d.choose_original();a.update();mp.selected=(0,0);self.assertFalse(mp.preview_btn.instate(['disabled']));v=mp.preview();self.assertIsNotNone(v,mp.preview_status.get());a.update();self.assertTrue(v.preview_mode);self.assertEqual(v.mojave,(0,0));self.assertIsNone(d.original_cell);self.assertFalse(a.world.original_areas);v.close();self.assertEqual(mp.grab_current(),mp);self.assertEqual(mp.selected,(0,0));mp.choose();self.assertEqual(d.original_cell,0x106);d.destroy()
    def test_replace_existing_indoor_door_and_export(self):
        a=self.a;w=self.f.exterior();d=open_task(a,'home');d.house=a.game_master.entries[0x600];d.house_pose=transform(0x600,dict(x=1000,y=1000,offset=0,angle=0),w);d.door=a.game_master.entries[0x102];d.door_pose=transform(0x102,dict(x=1100,y=1000,offset=0,angle=0),w)
        original=copy_layout(a.game_master,0x400);d.set_layout(original);slot=d.inside_slots[d.inside.get()];old=dict(d.indoor_object());d.set_inside_asset(a.game_master.entries[0x601]);self.assertEqual(d.indoor_object(),dict(old,base=0x601));self.assertEqual(next(o for o in original.objects if o['slot']==slot),old);self.assertEqual(d.door_pose['base'],0x102);self.assertTrue(d.submit());a.update()
        out=self.f.f.f.f.root/'DifferentDoors.esp';export(a.world,a.game_master,out);refs=[r for r in walk(out.read_bytes()) if 'XTEL' in r.fields()];self.assertEqual(len(refs),2);self.assertEqual({U('<I',r.fields()['NAME'])[0] for r in refs},{0x102,0x601});self.assertEqual(U('<I',refs[0].fields()['XTEL'])[0],refs[1].id)
    def test_new_door_model_can_change_without_moving(self):
        a=self.a;d=open_task(a,'home');d.door=a.game_master.entries[0x102];d.set_layout(copy_layout(a.game_master,0x400));d.set_inside(dict(base=0x102,x=1000.,y=1000.,offset=8.,angle=90.,scale=1.,angle_x=0.,angle_y=0.));old=dict(d.inside_new);d.set_inside_asset(a.game_master.entries[0x601]);self.assertEqual(d.inside_new,dict(old,base=0x601));self.assertEqual(d.inside.get(),'New indoor door');d.destroy()
