import unittest
from copy import deepcopy
from core import World,export,walk,record,group,P,U,fid
from ftt.navigation.navigation import nav_id,cell_id
from ftt.travel.door_network import connect,ref_id
from ftt.navigation.nav_doors import verify
from test_door_network import door
from multiworld import add,connect as cross,STRIDE,switch
import test_core

class AutomaticExteriorTests(unittest.TestCase):
    def setUp(self):
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown);self.f=f;self.m=f.m;self.out=f.root/'Auto.esp'
    def test_auto_border_and_preserved_draft(self):
        w=World(size=3,relief=0);w.objects=[door(0,1600,1800),door(1,5300,1800)]
        connect(w,self.m,(-1,0),(-1,1))
        tiles=[1]*256;tiles[0]=0;w.navigation={'cells':{'0,0':tiles}};before=deepcopy(vars(w))
        report=export(w,self.m,self.out);blob=self.out.read_bytes();verify(blob);rs={r.id:r for r in walk(blob)}
        self.assertEqual(vars(w),before);self.assertEqual(report['automatic_navigation']['exterior_cells'],6)
        self.assertGreater(report['navigation_preflight']['border_edges'],0)
        self.assertEqual(U('<6I',rs[nav_id(0,0)].fields()['DATA'])[2],510)
        for i in range(2):self.assertIn('XNDP',rs[ref_id((-1,i))].fields())
        self.assertTrue(all('NVGD' in r.fields() for r in rs.values() if r.typ=='NAVM'))
        self.assertFalse(any(r.typ=='NAVI' for r in rs.values()))
    def test_cross_world_inactive_coverage(self):
        w=World(size=1,relief=0);w.objects=[door(0)];w=add(w,'Other','OtherWorld',size=1,relief=0);w.objects=[door(0,2500,2500)];cross(w,self.m,(0,-1,0),(1,-1,0));before=deepcopy(vars(w))
        r=export(w,self.m,self.out);blob=self.out.read_bytes();verify(blob);rs={r.id:r for r in walk(blob)}
        self.assertEqual(r['automatic_navigation']['exterior_cells'],2);self.assertEqual(vars(w),before)
        for offset in (0,STRIDE):self.assertIn('XNDP',rs[ref_id((-1,0))+offset].fields())
    def test_manual_and_unused_worlds(self):
        w=World(size=1,relief=0);export(w,self.m,self.out);self.assertFalse(any(r.typ=='NAVM' for r in walk(self.out.read_bytes())))
        w.objects=[door(0),door(1,2500,2500)];connect(w,self.m,(-1,0),(-1,1));w.navigation={'export':False};export(w,self.m,self.out);self.assertFalse(any(r.typ=='NAVM' for r in walk(self.out.read_bytes())))
        w.navigation={};w.auto_navigation=False;export(w,self.m,self.out);self.assertFalse(any(r.typ=='NAVM' for r in walk(self.out.read_bytes())))
    def test_original_check_read_only(self):
        # Add a base-master navmesh around the original destination.
        m=self.m;nav=record('NAVM',0x700,[('NVER',P('<I',12)),('DATA',P('<6I',0x103,3,1,0,0,0)),('NVVX',P('<9f',0,0,0,2000,0,0,0,2000,0)),('NVTR',P('<6hI',0,1,2,-1,-1,-1,0))]);m.path.write_bytes(m.path.read_bytes()+group(0,'CELL',group(2,0,group(3,0,group(6,0x103,group(9,0x103,nav))))));before=m.path.read_bytes()
        w=World(size=1,relief=0,route=dict(cell=0x103,door=0x102,x=800,y=800,z=8,angle=0))
        report=export(w,m,self.out);self.assertEqual(report['original_navigation'][0]['mesh'],'00000700');self.assertFalse(report.get('original_navigation_warnings'));self.assertEqual(m.path.read_bytes(),before);self.assertFalse(any(r.id==0x700 for r in walk(self.out.read_bytes())))
        w.route['landing']=dict(x=3500,y=3500,z=8,angle=0);report=export(w,m,self.out);self.assertTrue(report['original_navigation_warnings']);self.assertEqual(m.path.read_bytes(),before)
    def test_actor_only_coverage(self):
        from ftt.navigation.auto_exterior_nav import prepare
        from core import Entry
        w=World(size=3,relief=0);self.m.entries[0x777]=Entry(0x777,'CREA','TestCreature','')
        w.objects=[dict(slot=0,base=0x777,x=5300,y=1800)]
        n,_,warnings,count=prepare(w,w,self.m)
        self.assertEqual(count,6);self.assertEqual(n['cells']['1,0'],[1]*256);self.assertFalse(warnings);self.assertFalse(w.navigation)
    def test_mojave_persistent_gate_uses_physical_cell(self):
        from ftt.navigation.original_nav_check import inspect
        m=self.m;nav=record('NAVM',0x701,[('NVER',P('<I',12)),('DATA',P('<6I',0x106,3,1,0,0,0)),('NVVX',P('<9f',0,0,0,2000,0,0,0,2000,0)),('NVTR',P('<6hI',0,1,2,-1,-1,-1,0))]);m.path.write_bytes(m.path.read_bytes()+group(0,'WRLD',group(1,0x104,group(6,0x106,group(9,0x106,nav)))))
        w=World(size=1,relief=0,route=dict(kind='mojave',cell=0x999,door=0x102,x=800,y=800,z=8,angle=0))
        row=inspect(w,m)[0];self.assertEqual(row['cell'],'00000106');self.assertEqual(row['mesh'],'00000701')
    def test_ui_switch_and_generate_coverage(self):
        import time
        from app import App
        from unittest.mock import patch
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=self.m;a.world=World(size=1,relief=0);a.world.objects=[door(0),door(1,2500,2500)];connect(a.world,self.m,(-1,0),(-1,1));a.sync();d=a.open_navigation();a.update()
        self.assertTrue(d.auto_export.get());self.assertTrue(d.manual_checks[0].instate(['disabled']));d.auto_export.set(False);d.toggle_auto();self.assertFalse(a.world.navigation['export']);d.auto_export.set(True);d.toggle_auto();self.assertNotIn('export',a.world.navigation)
        d.generate_travel();end=time.monotonic()+10
        while d.generation and time.monotonic()<end:a.update();time.sleep(.01)
        self.assertIn('0,0',a.world.navigation.get('cells',{}),d.status.get());self.assertNotIn('export',a.world.navigation);d.close()
