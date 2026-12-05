import unittest
from core import *
from dlc import load_data,SLOTS
from vanilla_interior import load_scene
import test_core

class LocationSourceTests(unittest.TestCase):
    def setUp(self):
        self.fixture=test_core.Tests();self.fixture.setUp();self.addCleanup(self.fixture.tearDown);self.root=self.fixture.root
    def write(self,name,deps,body):
        h=[('HEDR',P('<fII',1.34,node_count(body),0x1000))]
        for dep in deps:h.extend([('MAST',z(dep)),('DATA',P('<Q',0))])
        p=self.root/name;p.write_bytes(record('TES4',0,h,1 if name.endswith('.esm') else 0)+body);return p
    def ref(self,i,base,x,flags=0):return record('REFR',i,[('NAME',fid(base)),('DATA',P('<6f',x,20,30,0,0,0))],flags)
    def cell_group(self,i,*children,name='Room',extra=()):
        return group(0,'CELL',group(2,0,group(3,0,record('CELL',i,[('EDID',z(name)),('DATA',b'\1'),*extra]),group(6,i,group(9,i,*children)))))
    def test_dlc_location_and_safe_export(self):
        body=group(0,'STAT',record('STAT',0x01000101,[('EDID',z('DLC Rock'))]))+self.cell_group(0x01000400,self.ref(0x01000500,0x01000101,120),name='DLC Room',extra=[('XOWN',fid(0x01000999))])
        self.write('HonestHearts.esm',['FalloutNV.esm'],body)
        m=load_data(self.root);slot=SLOTS['honesthearts.esm'];cid=(slot<<24)|0x400
        self.assertIn(cid,m.interiors);self.assertEqual(m.entries[cid].source,'HonestHearts.esm');refs,_=load_scene(m,cid);self.assertEqual(refs[0]['base'],(slot<<24)|0x101);self.assertFalse(refs[0]['movable'])
        w=World(size=1,route=dict(cell=cid,door=0x102,x=100,y=200,z=10,angle=0));out=self.root/'Gate.esp';export(w,m,out);rs=list(walk(out.read_bytes()));self.assertEqual([string(v) for k,v in fields(rs[0].data()) if k=='MAST'],['FalloutNV.esm','HonestHearts.esm']);c=next(r for r in rs if r.id==0x01000400);self.assertEqual(c.fields()['XOWN'],fid(0x01000999));door=next(r for r in rs if r.id==0x02000802);self.assertEqual(door.path[-2:],((6,fid(c.id)),(8,fid(c.id))))
    def test_profile_override_preview_and_guard(self):
        base=self.fixture.m.path
        # Append a room with two original refs to the existing fixture.
        base.write_bytes(base.read_bytes()+self.cell_group(0x400,self.ref(0x500,0x101,100),self.ref(0x501,0x101,200),name='Profile Room'))
        mod=self.write('RoomEdit.esp',['FalloutNV.esm'],self.cell_group(0x400,self.ref(0x500,0x101,900),self.ref(0x501,0x101,200,0x20),self.ref(0x01000502,0x101,800),extra=[('XOWN',fid(0x01000999)),('XCLL',b'opaque light data')]))
        m=load_data(self.root,[base,mod]);refs,_=load_scene(m,0x400);self.assertEqual({o['x'] for o in refs},{900,800});self.assertTrue(all(not o['movable'] for o in refs));self.assertTrue(m.location_profile)
        out=self.root/'Gate.esp';w=World(size=1,route=dict(cell=0x400,door=0x102,x=100,y=200,z=10,angle=0));w.route['cell_source']='RoomEdit.esp';report=export(w,m,out);rs=list(walk(out.read_bytes()));self.assertEqual(report['masters'],['FalloutNV.esm','RoomEdit.esp']);cell=next(r for r in rs if r.id==0x400);self.assertEqual(cell.fields()['XOWN'],fid(0x01000999));self.assertEqual(cell.data(),m.interiors[0x400].data());self.assertFalse(any(r.id in (0x500,0x501,0x01000502) for r in rs));self.assertRaisesRegex(ValueError,'RoomEdit.esp',export,w,load_data(self.root),out)
    def test_incompatible_contexts_block_export(self):
        from world_gates import put
        base=self.fixture.m.path;base.write_bytes(base.read_bytes()+self.cell_group(0x400,name='Room')+self.cell_group(0x401,name='Room 2'))
        a=self.write('A.esp',['FalloutNV.esm'],self.cell_group(0x400));b=self.write('B.esp',['FalloutNV.esm'],self.cell_group(0x401));m=load_data(self.root,[base,a,b]);w=World(size=2,route=dict(cell=0x400,door=0x102,x=100,y=200,z=10,angle=0));put(w,1,dict(w.route,cell=0x401),dict(x=4500,y=4500));self.assertRaisesRegex(ValueError,'incompatible',export,w,m,self.root/'Bad.esp')
    def test_deleted_cell_blocks(self):
        base=self.fixture.m.path
        deleted=group(0,'CELL',group(2,0,group(3,0,record('CELL',0x103,[('DATA',b'\1')],0x20))))
        mod=self.write('Deleted.esp',['FalloutNV.esm'],deleted);m=load_data(self.root,[base,mod]);w=World(size=1,route=dict(cell=0x103,door=0x102,x=100,y=200,z=10,angle=0));self.assertRaisesRegex(ValueError,'Deleted.esp',export,w,m,self.root/'Bad.esp')
    def test_moved_out_reference(self):
        base=self.fixture.m.path;base.write_bytes(base.read_bytes()+self.cell_group(0x400,self.ref(0x500,0x101,100),name='Room'))
        mod=self.write('Move.esp',['FalloutNV.esm'],self.cell_group(0x01000401,self.ref(0x500,0x101,200),name='Other'))
        m=load_data(self.root,[base,mod]);self.assertEqual(load_scene(m,0x400)[0],[])

    def test_dlc_preview_roundtrip_poses(self):
        from preview_travel import original_scene,portals
        from ftt.travel.door_network import VANILLA
        from ftt.travel.arrival import landing,vanilla_landing
        self.write('HonestHearts.esm',['FalloutNV.esm'],self.cell_group(0x01000400,self.ref(0x01000500,0x101,-120)))
        m=load_data(self.root);cid=(SLOTS['honesthearts.esm']<<24)|0x400;w=World(size=1,route=dict(cell=cid,door=0x102,x=-100,y=200,z=10,angle=0))
        refs,terrain,_=original_scene(w,VANILLA,m);self.assertEqual(refs[0]['x'],-120);self.assertIsNone(terrain);self.assertEqual(next(portals(w,-1,m)).pose,vanilla_landing(w.route));self.assertEqual(next(portals(w,VANILLA,m)).pose[:3],landing(w)[:3])
    def test_winning_override_chain(self):
        base=self.fixture.m.path;a=self.write('A.esp',['FalloutNV.esm'],self.cell_group(0x103,extra=[('XOWN',fid(0x01000080))]));b=self.write('B.esp',['FalloutNV.esm','A.esp'],self.cell_group(0x103,extra=[('XOWN',fid(0x02000090))]));m=load_data(self.root,[base,a,b]);w=World(size=1,route=dict(cell=0x103,door=0x102,x=100,y=200,z=10,angle=0,cell_source='B.esp'));out=self.root/'Gate.esp';report=export(w,m,out);self.assertEqual(report['masters'],['FalloutNV.esm','A.esp','B.esp']);self.assertEqual(next(r for r in walk(out.read_bytes()) if r.id==0x103).fields()['XOWN'],fid(0x02000090));self.assertEqual(World.load(self.save_world(w)).route['cell_source'],'B.esp')
    def save_world(self,w):
        p=self.root/'world.json';w.save(p);return p

    def test_source_overwrite_guard(self):
        base=self.fixture.m.path;mod=self.write('A.esp',['FalloutNV.esm'],self.cell_group(0x103));m=load_data(self.root,[base,mod]);w=World(size=1,route=dict(cell=0x103,door=0x102,x=100,y=200,z=10,angle=0));before=mod.read_bytes();self.assertRaisesRegex(ValueError,'source plugin',export,w,m,mod);self.assertEqual(mod.read_bytes(),before)
    def test_profile_order_change_guard(self):
        from types import SimpleNamespace
        from location_sources import check_sources
        base=self.fixture.m.path;a=self.write('A.esp',['FalloutNV.esm'],self.cell_group(0x103));b=self.write('B.esp',['FalloutNV.esm'],self.cell_group(0x103));profile=self.root/'profile';profile.mkdir();mods=self.root/'mods';mods.mkdir();(profile/'plugins.txt').write_text('FalloutNV.esm\nA.esp\nB.esp\n');(profile/'loadorder.txt').write_text('FalloutNV.esm\nA.esp\nB.esp\n');(profile/'modlist.txt').write_text('');m=load_data(self.root,[base,a,b]);m.location_profile_check=(self.root,SimpleNamespace(profile=str(profile),mods=str(mods)),'project',tuple(p.resolve() for p in [base,a,b]));check_sources(m);(profile/'loadorder.txt').write_text('FalloutNV.esm\nB.esp\nA.esp\n');self.assertRaisesRegex(ValueError,'reload the active profile',check_sources,m)
