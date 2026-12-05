import unittest, math
from unittest.mock import patch
from core import World,record,group,P,U,fid,z,walk,export,export_archive,Master,fields,string
from original_locations import include,modified,exclude
from original_scenery import allocate,edits,movable_records,sources
import test_location_sources
from multiworld import add,switch
from dlc import load_data
import test_original_workspace

def object_at(base=0x101,x=100,y=200,z=20):return dict(base=base,x=x,y=y,offset=z,angle=30.,angle_x=10.,angle_y=5.,scale=1.5,disabled=False)
def place(w,m,cid,**kw):
    include(w,m,cid);a=w.original_areas[str(cid)];key=allocate(w);a.setdefault('objects',{})[key]=object_at(**kw);a['next_object']=int(key)+1;return key

class SceneryExport(unittest.TestCase):
    setUp=test_location_sources.LocationSourceTests.setUp
    write=test_location_sources.LocationSourceTests.write;ref=test_location_sources.LocationSourceTests.ref;cell_group=test_location_sources.LocationSourceTests.cell_group
    def test_export_interior_exterior_and_multiworld(self):
        m=self.fixture.m;w=World(size=1);a=place(w,m,0x103,x=-200);b=place(w,m,0x106);w=add(w,'Other','Other',1);w=switch(w,0);path=self.root/'project.json';w.save(path);w=World.load(path);p=self.root/'Scene.esp';export(w,m,p);rs=list(walk(p.read_bytes()));out={r.id:r for r in rs};self.assertEqual(out[0x01000000|int(a)].path[-2:],((6,fid(0x103)),(9,fid(0x103))));self.assertEqual(out[0x01000000|int(b)].path[-2:],((6,fid(0x106)),(9,fid(0x106))));self.assertEqual(U('<6f',out[0x01000000|int(a)].fields()['DATA'])[:3],(-200,200,20));self.assertEqual(modified(w,m)['cell',0x103]['objects'],1);self.assertFalse(exclude(w,0x103));self.assertTrue(export_archive(w,m,self.root/'Scene.zip')['plugin'].endswith('.esp'))
    def test_preserve_winning_world_and_cell(self):
        # Emulate DLC overriding both Mojave WRLD and one CELL, with source-local opaque refs.
        world=record('WRLD',0x104,[('EDID',z('WastelandNV')),('CNAM',fid(0x01000777))]);cell=record('CELL',0x106,[('DATA',b'\0'),('XCLC',P('<iii',0,0,0)),('XOWN',fid(0x01000999))]);body=group(0,'WRLD',world,group(1,0x104,group(4,0,group(5,0,cell))));self.write('LonesomeRoad.esm',['FalloutNV.esm'],body)
        m=load_data(self.root);self.assertIn(0x106,m.location_blocked);w=World(size=1);key=place(w,m,0x106);p=self.root/'Scene.esp';export(w,m,p);rs=list(walk(p.read_bytes()));by={r.id:r for r in rs};self.assertEqual([string(v) for k,v in fields(rs[0].data()) if k=='MAST'],['FalloutNV.esm','LonesomeRoad.esm']);self.assertEqual(by[0x106].fields()['XOWN'],fid(0x01000999));self.assertEqual(by[0x104].fields()['CNAM'],fid(0x01000777));self.assertEqual(by[0x02000000|int(key)].path[-2:],((6,fid(0x106)),(9,fid(0x106))))
    def test_transform_and_disable_only_safe_ref(self):
        base=self.fixture.m.path;base.write_bytes(base.read_bytes()+self.cell_group(0x400,self.ref(0x500,0x101,100),self.ref(0x501,0x101,200,0x400),name='Room'));m=Master(base);w=World(size=1);include(w,m,0x400);self.assertEqual(set(movable_records(m,0x400)),{0x500});o=object_at(x=-20);o.pop('base');o['disabled']=True;w.original_areas[str(0x400)]['overrides']={'1280':o};p=self.root/'Scene.esp';export(w,m,p);rs=list(walk(p.read_bytes()));r=next(r for r in rs if r.id==0x500);self.assertTrue(r.flags&0x800);self.assertEqual(U('<6f',r.fields()['DATA'])[:3],(-20,200,20));self.assertEqual(U('<f',r.fields()['XSCL'])[0],1.5);self.assertFalse(any(r.id==0x501 for r in rs));before=p.read_bytes();w.original_areas[str(0x400)]['overrides']['1281']=o
        with self.assertRaisesRegex(ValueError,'safe to edit'):export(w,m,p)
        self.assertEqual(p.read_bytes(),before)
    def test_invalid_cross_cell_atomic(self):
        m=self.fixture.m;w=World(size=1);k=place(w,m,0x106);p=self.root/'Scene.esp';export(w,m,p);old=p.read_bytes();w.original_areas[str(0x106)]['objects'][k]['x']=-1
        with self.assertRaisesRegex(ValueError,'inside'):export(w,m,p)
        self.assertEqual(p.read_bytes(),old)

class SceneryUI(unittest.TestCase):
    setUp=test_original_workspace.Integration.setUp
    app=test_original_workspace.Integration.app
    def test_place_transform_undo_navigation(self):
        a=self.app();a.geometry('1920x1080');a.set_original_area_included(0x103,True);a.locations.open((-1,0x103));a.update();s=a.locations.original_editor.scene
        self.assertEqual(set(s.tool_buttons),{'Select','Move','Rotate','Scale','Place'});self.assertFalse(s.preview_mode);self.assertTrue(s.inspector.winfo_ismapped());self.assertTrue(s.assets.winfo_ismapped());s.category.set('Search all');s.query.set('TestRock');a.update();self.assertTrue(s.select_by_id(0x101));k=s.add_at(-100,20,12);a.update();self.assertEqual(s.target()['base'],0x101);s.update_target({'angle':75.,'scale':2.});a.update();self.assertEqual(a.world.original_areas['259']['objects'][k]['angle'],75.);a.undo_action();a.update();self.assertEqual(s.target()['angle'],0.);a.redo_action();a.update();self.assertEqual(s.target()['scale'],2.);self.assertTrue(a.locations.open((0,-1)));a.update();self.assertTrue(a.locations.open((-1,0x103)));a.update();s=a.locations.original_editor.scene;self.assertTrue(any(r['ref']==-int(k) for r in s.refs));self.assertFalse(self.errors)
