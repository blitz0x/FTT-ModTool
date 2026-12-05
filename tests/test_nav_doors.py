import unittest,time
from unittest.mock import patch
from core import World,export,walk,U,P,record,group,z
from ftt.navigation.navigation import nav_id
from ftt.navigation.nav_doors import inspect,verify,triangle_at,DOOR_FLAG
from ftt.travel.door_network import connect,ref_id
from test_door_network import door
from interiors import new_cell
import test_core

class DoorNavTests(unittest.TestCase):
    def setUp(self):
        self.f=test_core.Tests();self.f.setUp();self.addCleanup(self.f.tearDown)
        self.w=World(size=1,relief=0,auto_navigation=False);self.w.objects=[door(0)];c=new_cell(self.w,'House');c['objects']=[door(0,4000,4000)];self.w.interiors.append(c);connect(self.w,self.f.m,(-1,0),(0,0));self.w.navigation={'export':True,'cells':{'0,0':[1]*256}}
    def export(self,w=None,m=None):
        p=self.f.root/'DoorNav.esp';report=export(w or self.w,m or self.f.m,p);return p.read_bytes(),report
    def test_opt_in_and_reciprocal_metadata(self):
        old,_=self.export();self.assertNotIn('XNDP',next(r for r in walk(old) if r.id==ref_id((-1,0))).fields())
        self.w.navigation['door_links']=True;blob,report=self.export();self.assertEqual(report['navigation_door_warnings'],[]);verify(blob)
        rs={r.id:r for r in walk(blob)};r=rs[ref_id((-1,0))];nav=rs[nav_id(0,0)];tri=inspect(self.w)[0].triangle
        self.assertEqual(U('<IhH',r.fields()['XNDP']),(nav.id,tri,0));self.assertEqual(U('<IHH',nav.fields()['NVDP']),(r.id,tri,0));self.assertEqual(U('<6I',nav.fields()['DATA'])[-1],1);self.assertTrue(U('<I',nav.fields()['NVTR'],tri*16+12)[0]&DOOR_FLAG);self.assertNotIn('XNDP',rs[ref_id((0,0))].fields())
        self.w.navigation['door_links']=False;self.assertEqual(old,self.export()[0])
    def test_blocked_and_height_mismatch(self):
        self.w.navigation['door_links']=True;self.w.navigation['cells']['0,0']=[0]*256
        self.assertIsNone(inspect(self.w)[0].triangle);blob,report=self.export();self.assertEqual(len(report['navigation_door_warnings']),1);self.assertFalse(any('XNDP' in r.fields() for r in walk(blob) if r.typ=='REFR'))
        self.w.navigation['cells']['0,0']=[1]*256;self.w.objects[0]['offset']=1000;self.assertEqual(inspect(self.w)[0].status,'Height mismatch');self.assertEqual(len(self.export()[1]['navigation_door_warnings']),1)
    def test_manual_mesh_and_save_reload(self):
        from ftt.navigation.manual_nav import from_tiles,split
        self.w.navigation['door_links']=True;first=inspect(self.w)[0].triangle;self.w.navigation['manual']={'0,0':split(from_tiles([1]*256),first)};p=self.f.root/'test.json';self.w.save(p);self.w=World.load(p);blob,_=self.export();rs={r.id:r for r in walk(blob)};self.assertEqual(U('<IhH',rs[ref_id((-1,0))].fields()['XNDP'])[1],inspect(self.w)[0].triangle)
    def test_cross_world_dlc(self):
        from multiworld import add,connect as cross,STRIDE
        from dlc import load_data
        w=World(size=1,relief=0);w.objects=[door(0)];w.navigation={'export':True,'door_links':True,'cells':{'0,0':[1]*256}};w=add(w,'Canyon','Canyon',1,relief=0);w.objects=[door(0,2500,2500)];w.navigation={'export':True,'door_links':True,'cells':{'0,0':[1]*256}};cross(w,self.f.m,(0,-1,0),(1,-1,0))
        body=group(0,'STAT',record('STAT',0x01000123,[('EDID',z('DLCWall'))]));(self.f.root/'DeadMoney.esm').write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,2,0x1000)),('MAST',z('FalloutNV.esm')),('DATA',P('<Q',0))],1)+body);w.objects.append(dict(slot=1,base=0x10000123,x=128,y=128));blob,report=self.export(w,load_data(self.f.root));verify(blob);self.assertEqual(report['navigation_door_warnings'],[]);rs={r.id:r for r in walk(blob)}
        for off in (0x01000000,0x01000000+STRIDE):
            ref=ref_id((-1,0))+off;nav=nav_id(0,0)+off;self.assertEqual(U('<I',rs[ref].fields()['XNDP'])[0],nav);self.assertEqual(U('<I',rs[nav].fields()['NVDP'])[0],ref)
    def test_gate(self):
        w=World(size=1,relief=0);w.route=dict(cell=0x103,door=0x102,x=800,y=200,z=10,angle=30);w.navigation={'export':True,'door_links':True,'cells':{'0,0':[1]*256}};blob,_=self.export(w);rs={r.id:r for r in walk(blob)};self.assertIn('XNDP',rs[0x01000803].fields());self.assertNotIn('XNDP',rs[0x01000802].fields())
    def test_selective_export_and_disabled_nav(self):
        self.w.navigation['door_links']=True;self.w.export_exclusions=['location:0:0'];blob,_=self.export();self.assertFalse(any('XNDP' in r.fields() or 'NVDP' in r.fields() for r in walk(blob)));self.assertTrue(self.w.door_links)
        self.w.export_exclusions=[];self.w.navigation['export']=False;blob,_=self.export();self.assertFalse(any(r.typ=='NAVM' or 'XNDP' in r.fields() for r in walk(blob)))
    def test_two_doors_on_same_triangle_and_boundary(self):
        from ftt.travel.door_network import link_landing
        from ftt.navigation.navigation import build_meshes
        w=World(size=2,relief=0);w.objects=[door(0,3850,1800),door(1,4000,1900)];w.navigation={'export':True,'door_links':True,'cells':{'0,0':[1]*256,'1,0':[1]*256}};p={'x':4096,'y':1800,'z':w.height(4096,1800)+8,'angle':0};connect(w,self.f.m,(-1,0),(-1,1),landing_a=p,landing_b=p);rows=inspect(w);self.assertEqual([r.cell for r in rows],[(1,0),(1,0)]);self.assertEqual(rows[0].triangle,rows[1].triangle);blob,_=self.export(w);verify(blob);nav=next(r for r in walk(blob) if r.id==nav_id(1,0));self.assertEqual(U('<6I',nav.fields()['DATA'])[-1],2)
    def test_cancel_and_runtime_case(self):
        from runtime_verification import cases
        with self.assertRaises(InterruptedError):inspect(self.w,lambda:True)
        self.assertIn('nav:0',{r['id'] for r in cases(self.w,self.w)})
    def test_ui(self):
        from app import App
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.f.m;a.sync();d=a.open_navigation();a.update();d.check_doors();end=time.monotonic()+10
        while d.generation and time.monotonic()<end:a.update();time.sleep(.02)
        self.assertIsNone(d.generation);self.assertIn('1/1',d.status.get());self.assertTrue(d.canvas.find_withtag('door_nav'));d.close()
