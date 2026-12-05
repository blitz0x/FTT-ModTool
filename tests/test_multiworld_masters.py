"""Regression coverage for project-wide canonical master table merging."""
import unittest
from copy import deepcopy
from core import World, export, walk, fields, U, fid, string, node_count
from dlc import load_data, SLOTS, combine_master_tables
from multiworld import add, switch, STRIDE, connect
from interiors import new_cell
from test_door_network import door
import test_dlc_mo2
import test_location_sources
from core import record, group, z

DM=SLOTS['deadmoney.esm']; HH=SLOTS['honesthearts.esm']; OWB=SLOTS['oldworldblues.esm']

def asset(slot,low=0x101):return slot<<24|low

def table(records):return [string(v) for k,v in fields(records[0].data()) if k=='MAST']

class ProjectMasterTests(unittest.TestCase):
    def setUp(self):
        self.fixture=test_dlc_mo2.Integration();self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        self.root=self.fixture.root
        self.fixture.dlc('DeadMoney.esm',['FalloutNV.esm'])
        self.fixture.dlc('OldWorldBlues.esm',['FalloutNV.esm','HonestHearts.esm'])
        self.m=load_data(self.root)
    def project(self):
        w=World(size=1,texture=asset(DM,0x111),objects=[door(0),dict(slot=1,base=asset(DM),x=100,y=200)])
        w=add(w,'Hills','Hills',1)
        w.texture=asset(HH,0x111)
        w.objects=[door(0),dict(slot=1,base=asset(HH),x=200,y=300)]
        room=new_cell(w,'Room');room['objects']=[dict(slot=0,base=asset(OWB),x=4096,y=4096,offset=0,angle=0,scale=1)]
        w.interiors.append(room)
        connect(w,self.m,(0,-1,0),(1,-1,0))
        return w
    def test_disjoint_dlc_union_cross_doors_interiors_landscape(self):
        w=self.project();before=deepcopy(vars(w));p=self.root/'Mixed.esp'
        report=export(w,self.m,p);blob=p.read_bytes();rs=list(walk(blob));by={r.id:r for r in rs}
        self.assertEqual(table(rs),['FalloutNV.esm','DeadMoney.esm','HonestHearts.esm','OldWorldBlues.esm'])
        self.assertEqual(report['masters'],table(rs));own=4<<24
        self.assertEqual(by[own|0x3001].fields()['NAME'],fid(0x01000101))
        self.assertEqual(by[own|(0x3001+STRIDE)].fields()['NAME'],fid(0x02000101))
        self.assertTrue(any(r.typ=='REFR' and r.fields()['NAME']==fid(0x03000101) for r in rs))
        for offset,slot in [(0,1),(STRIDE,2)]:
            land=by[own|(0x1001+offset)]
            self.assertEqual({U('<I',v)[0] for k,v in fields(land.data()) if k=='BTXT'},{slot<<24|0x111})
        a=own|0x3000;b=own|(0x3000+STRIDE)
        self.assertEqual(U('<I',by[a].fields()['XTEL'])[0],b)
        self.assertEqual(U('<I',by[b].fields()['XTEL'])[0],a)
        self.assertEqual(by[b].path[-1][1],fid(own|(0x801+STRIDE)))
        self.assertEqual(U('<I',rs[0].fields()['HEDR'],4)[0],node_count(blob)-1)
        self.assertEqual(vars(w),before)
        export(switch(w,0),self.m,p);self.assertEqual(p.read_bytes(),blob)
    def test_interior_native_navigation_master_remap(self):
        from ftt.navigation.interior_navigation import generate,pack_draft
        from ftt.navigation.interior_nav_export import nav_id
        from interiors import cell_id
        from test_interior_navigation import floor
        w=self.project();w.auto_navigation=False;c=w.interiors[0];c['navigation']=pack_draft(generate(c,lambda _:floor(),lambda _:'Floors',clearance=0));c['navigation_export']=True
        p=self.root/'NativeInterior.esp';report=export(w,self.m,p);rs=list(walk(p.read_bytes()));own=len(table(rs))<<24
        nav=next(r for r in rs if r.typ=='NAVM');expected=own|((cell_id(c)&0xffffff)+STRIDE)
        self.assertEqual(nav.id,own|((nav_id(c)&0xffffff)+STRIDE));self.assertEqual(U('<I',nav.fields()['DATA'])[0],expected);self.assertEqual(nav.path[-1][1],fid(expected));self.assertEqual(report['navigation_preflight']['nvgd'],1)
    def test_dependency_order_and_missing_master(self):
        w=self.project();p=self.root/'Mixed.esp';export(w,self.m,p);old=p.read_bytes()
        (self.root/'OldWorldBlues.esm').unlink()
        with self.assertRaisesRegex(ValueError,'Missing official master'):
            export(w,load_data(self.root),p)
        self.assertEqual(p.read_bytes(),old)
    def test_pinned_original_cell_takes_precedence_over_ordinary_dlc(self):
        loc=test_location_sources.LocationSourceTests();loc.root=self.root
        # The original cell has source-local XOWN; its DLC must remain index 1.
        loc.write('HonestHearts.esm',['FalloutNV.esm'],loc.cell_group(0x01000400,name='HH Room',extra=[('XOWN',fid(0x01000999))]))
        m=load_data(self.root)
        w=World(size=1,objects=[dict(slot=0,base=asset(DM),x=100,y=200)])
        w=add(w,'Hills','Hills',1);w.route=dict(cell=asset(HH,0x400),door=0x102,x=100,y=200,z=10,angle=0)
        p=self.root/'Pinned.esp';export(w,m,p);rs=list(walk(p.read_bytes()));by={r.id:r for r in rs}
        self.assertEqual(table(rs),['FalloutNV.esm','HonestHearts.esm','DeadMoney.esm'])
        self.assertEqual(by[0x01000400].data(),m.interiors[asset(HH,0x400)].data())
        self.assertEqual(by[0x01000400].fields()['XOWN'],fid(0x01000999))
        self.assertEqual(by[0x03003000].fields()['NAME'],fid(0x02000101))
        gate=by[0x03000000|(0x802+STRIDE)]
        self.assertEqual(gate.path[-1][1],fid(0x01000400))
    def test_two_incompatible_opaque_contexts_fail_with_world_names(self):
        loc=test_location_sources.LocationSourceTests();loc.root=self.root
        for name in ('DeadMoney.esm','HonestHearts.esm'):
            loc.write(name,['FalloutNV.esm'],loc.cell_group(0x01000400,name=name+' Room',extra=[('XOWN',fid(0x01000999))]))
        m=load_data(self.root);w=World(size=1,route=dict(cell=asset(DM,0x400),door=0x102,x=100,y=200,z=10,angle=0))
        w=add(w,'Hills','Hills',1);w.route=dict(cell=asset(HH,0x400),door=0x102,x=100,y=200,z=10,angle=0)
        p=self.root/'Opaque.esp';p.write_bytes(b'prior valid build')
        with self.assertRaisesRegex(ValueError,r'incompatible master tables: .*DeadMoney.esm.*Hills.*HonestHearts.esm'):
            export(w,m,p)
        self.assertEqual(p.read_bytes(),b'prior valid build')
    def test_mo2_republish_mixed_master_project(self):
        from mo2 import Connection
        from unittest.mock import patch
        w=self.project();mods=self.root/'mods';mods.mkdir();profile=self.root/'Profile';profile.mkdir()
        exe=self.root/'ModOrganizer.exe';exe.touch();(profile/'modlist.txt').touch()
        (profile/'plugins.txt').write_text('FalloutNV.esm\nDeadMoney.esm\nHonestHearts.esm\nOldWorldBlues.esm\n')
        c=Connection(str(exe),str(mods),str(profile),'NVForever','NVForever')
        with patch('mo2.require_closed'),patch('mo2.active_game',return_value=[]):
            report,folder,name=c.publish(w,self.m);first=(folder/name).read_bytes()
            _,folder2,name2=c.publish(switch(w,0),self.m)
        self.assertEqual((folder,name),(folder2,name2));self.assertEqual((folder/name).read_bytes(),first)
        self.assertEqual(report['masters'],table(list(walk(first))))
    def test_selective_export_retains_independent_interior(self):
        w=self.project();p=self.root/'All.esp';export(w,self.m,p)
        first=list(walk(p.read_bytes()));w.export_exclusions=['location:1'];export(w,self.m,p)
        rs=list(walk(p.read_bytes()));names=table(rs)
        self.assertEqual(names,['FalloutNV.esm','DeadMoney.esm','HonestHearts.esm','OldWorldBlues.esm'])
        self.assertEqual(sum(r.typ=='WRLD' for r in rs),1)
        self.assertTrue(any(r.typ=='REFR' and r.fields()['NAME']==fid(0x03000101) for r in rs))
        self.assertEqual(next(r.id for r in first if r.typ=='REFR' and r.fields()['NAME']==fid(0x03000101)),next(r.id for r in rs if r.typ=='REFR' and r.fields()['NAME']==fid(0x03000101)))
    def test_order_independent_of_table_order(self):
        a=combine_master_tables(self.m,[[0,DM],[0,HH,OWB]])
        b=combine_master_tables(self.m,[[0,HH,OWB],[0,DM]])
        self.assertEqual(a,b);self.assertEqual(a,([0,DM,HH,OWB],[0]))

if __name__=='__main__':unittest.main()
