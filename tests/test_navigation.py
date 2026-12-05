import unittest
from unittest.mock import patch
from types import SimpleNamespace as E
from core import World,export,walk,U,P,fid,record,group,z
from ftt.navigation.navigation import *
import test_core

class NavTests(unittest.TestCase):
    def setUp(self):
        self.f=test_core.Tests();self.f.setUp();self.addCleanup(self.f.tearDown)
    def flat(self,size=1):
        w=World(size=size,relief=0);return w
    def test_generation_and_obstacles(self):
        w=self.flat();self.assertEqual(generate_cell(w,0,0),[1]*256)
        w.objects=[dict(slot=0,base=0x101,x=128,y=128)];self.assertEqual(generate_cell(w,0,0)[0],0)
        w.water={'0,0':dict(height=800,type=0)};self.assertEqual(sum(generate_cell(w,0,0)),0);self.assertGreater(sum(generate_cell(w,0,0,avoid_water=False)),0)
        w.water={};w.objects=[];w.heights=[[64+x*32 for x in range(w.n)] for y in range(w.n)];self.assertEqual(sum(generate_cell(w,0,0,35)),0)
    def test_connectivity(self):
        w=self.flat(2);w.navigation={'cells':{'0,0':[1]*256,'1,0':[2]*256}}
        meshes=build_meshes(w);self.assertEqual(components(meshes),[1024]);a,b=meshes[0,0],meshes[1,0];self.assertEqual(len(a['external']),16);self.assertEqual(len(b['external']),16)
        for cell,m in meshes.items():
            for ti,edges in enumerate(m['edges']):
                for ei,e in enumerate(edges):
                    if e<0:continue
                    if m['flags'][ti]&(1<<ei):
                        target,other=m['external'][e];dst=meshes[1-cell[0],0];self.assertEqual(target,nav_id(1-cell[0],0));self.assertIn((nav_id(*cell),ti),[dst['external'][i] for j,i in enumerate(dst['edges'][other]) if dst['flags'][other]&(1<<j)])
                    else:self.assertIn(ti,m['edges'][e])
        self.assertTrue(all(f&64 for f in b['flags']))
    def test_islands(self):
        w=self.flat();tiles=[0]*256;tiles[0]=1;tiles[-1]=1;w.navigation={'cells':{'0,0':tiles}};self.assertEqual(components(build_meshes(w)),[2,2])
    def test_plugin_and_disabled_export(self):
        w=self.flat(2);w.auto_navigation=False;p=self.f.root/'test.esm';export(w,self.f.m,p);before=p.read_bytes();w.navigation={'cells':{'0,0':[1]*256,'1,0':[2]*256}};export(w,self.f.m,p);self.assertEqual(before,p.read_bytes());w.navigation['export']=True;report=export(w,self.f.m,p);self.assertEqual(report['records']['NAVM'],2);rs={r.id:r for r in walk(p.read_bytes())};a=rs[nav_id(0,0)];self.assertEqual(a.path[-1],(9,fid(cell_id(0,0))));self.assertEqual(U('<6I',a.fields()['DATA']),(cell_id(0,0),289,512,16,0,0));self.assertGreater(U('<I',rs[0].fields()['HEDR'],8)[0],nav_id(1,0)&0xffffff)
        w.save(self.f.root/'world.json');self.assertEqual(World.load(self.f.root/'world.json').navigation,w.navigation)
    def test_dlc_remapping(self):
        from dlc import load_data
        body=group(0,'STAT',record('STAT',0x01000123,[('EDID',z('DLCWall'))]));(self.f.root/'DeadMoney.esm').write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,2,0x1000)),('MAST',z('FalloutNV.esm')),('DATA',P('<Q',0))],1)+body)
        w=self.flat(2);w.objects=[dict(slot=0,base=0x10000123,x=128,y=128)];w.navigation={'export':True,'cells':{'0,0':[1]*256,'1,0':[1]*256}};p=self.f.root/'dlc.esm';export(w,load_data(self.f.root),p);rs={r.id:r for r in walk(p.read_bytes())};r=rs[nav_id(0,0)+0x01000000];self.assertEqual(U('<I',r.fields()['DATA'])[0],cell_id(0,0)+0x01000000);self.assertEqual(U('<I',r.fields()['NVEX'],4)[0],nav_id(1,0)+0x01000000)
    def test_invalid(self):
        w=self.flat();w.navigation={'cells':{'0,0':[1]}};self.assertRaises(ValueError,w.validate)
    def test_gui(self):
        from app import App
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.flat();a.sync();d=a.open_navigation();a.update();d.generate(False);self.assertEqual(sum(d.cells()['0,0']),256);d.mode.set(0);ox,oy=d.origin;step=d.tile_size;d.begin(E(x=ox+step*.5,y=oy+step*.5));d.drag(E(x=ox+step*2.5,y=oy+step*.5));d.end();self.assertEqual(sum(d.cells()['0,0']),253);d.history(False);self.assertEqual(sum(d.cells()['0,0']),256);d.history(True);self.assertEqual(sum(d.cells()['0,0']),253);d.check();self.assertIn('connected regions',d.status.get());d.close()
