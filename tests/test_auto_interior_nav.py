import unittest
from types import SimpleNamespace as S
from copy import deepcopy
from meshes import Mesh
from ftt.navigation.auto_interior_nav import seed
from ftt.travel.door_network import is_door,is_travel_door,rows,connect
from ftt.travel.travel import door_rows
from ftt.navigation.interior_navigation import unpack_draft,signature
from interiors import new_cell
from core import World

def entry(i,name,typ='DOOR',model=''):
    return S(id=i,edid=name,name='',typ=typ,model=model)
def obj(slot,base,x=1024,y=1024):
    return dict(slot=slot,base=base,x=x,y=y,offset=0.,scale=1.,angle=0.)
def floor():return Mesh([(0,0,0),(256,0,0),(256,256,0),(0,256,0)],[(0,1,2),(0,2,3)])
class AutoNavigation(unittest.TestCase):
    def test_local_doors(self):
        m=S(entries={1:entry(1,'BathroomStallDoor01'),2:entry(2,'WoodDoor'),3:entry(3,'other',model='architecture/Bathroom_Stall_Door.nif')})
        w=World(size=1);c=new_cell(w,'Room');w.interiors.append(c);c['objects']=[obj(0,1),obj(1,2),obj(2,3)];w.objects=[obj(0,2)]
        self.assertFalse(is_door(m,c['objects'][0]));self.assertFalse(is_travel_door(m.entries[3]));self.assertEqual([o['slot'] for o,e in door_rows(w,m,c)],[1]);self.assertEqual(len(rows(w,m)),2)
        with self.assertRaises(ValueError):connect(w,m,(-1,0),(c['slot'],0))
        self.assertFalse(w.door_links);self.assertEqual(len(c['objects']),3)
    def test_seed_export_and_preserve(self):
        m=S(entries={1:entry(1,'FloorTile','STAT','floor.nif')});w=World(size=1);c=new_cell(w,'Room');c['objects']=[obj(0,1)];w.interiors.append(c)
        self.assertIn('enabled for publishing',seed(c,m,w,load=lambda _:floor()));self.assertTrue(c['navigation_export']);d=unpack_draft(c['navigation']);self.assertEqual(d['source'],signature(c));self.assertGreater(sum(bool(f[3]) for f in d['faces']),0);w.validate()
        c['navigation']['states']='0'+c['navigation']['states'][1:];before=deepcopy(c);seed(c,m,w,load=lambda _:self.fail('regenerated existing draft'));self.assertEqual(c,before)
    def test_missing_model_and_empty(self):
        m=S(entries={1:entry(1,'FloorTile','STAT','floor.nif'),2:entry(2,'Chair','FURN','chair.nif')});w=World(size=1);c=new_cell(w,'Room');c['objects']=[obj(0,1),obj(1,2,2000,2000)];seed(c,m,w,load=lambda b:floor() if b==1 else None);self.assertIn(2,c['navigation']['missing']);self.assertFalse(c.get('navigation_export',False));empty=new_cell(w,'Empty');seed(empty,m,w,load=lambda _:floor());self.assertNotIn('navigation',empty)
    def test_creation_undo_save_export(self):
        import test_housing_copy as fixture
        from unittest.mock import patch
        from core import record,z,group,Master,export,walk
        f=fixture.HousingCopy();f.setUp();self.addCleanup(f.doCleanups);a=f.a;m=a.game_master
        m.path.write_bytes(m.path.read_bytes()+group(0,'STAT',record('STAT',0x601,[('EDID',z('FloorTileTest')),('MODL',z('floor.nif'))])))
        a.game_master=Master(m.path);a.sync();a.update();m=a.game_master
        with patch('ftt.navigation.auto_interior_nav.seed',side_effect=lambda c,m,w:seed(c,m,w,load=lambda _:floor())):
            self.assertTrue(a.locations.create_interior('Nav room',[obj(0,0x601)]))
        self.assertTrue(a.world.interiors[0]['navigation_export']);self.assertTrue(a.save());loaded=World.load(a.project);self.assertEqual(loaded.interiors[0]['navigation'],a.world.interiors[0]['navigation']);out=f.f.f.root/'AutoNav.esp';export(loaded,m,out);self.assertTrue(any(r.typ=='NAVM' for r in walk(out.read_bytes())))
        a.undo_action();self.assertFalse(a.world.interiors);a.redo_action();self.assertTrue(a.world.interiors[0]['navigation_export'])
