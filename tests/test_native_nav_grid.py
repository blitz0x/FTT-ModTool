import unittest,struct
from dataclasses import replace
from core import World, export, walk, sub
from ftt.navigation.native_nav_grid import build_grid,decode_grid,audit_grid
from ftt.navigation.nav_finalize import audit_records,audit_world,audit_plugin
import test_core

class NativeGridTests(unittest.TestCase):
    def setUp(self):
        self.v=[(-10,-10,0),(10,-10,0),(10,10,0),(-10,10,0)]
        self.t=[(0,1,2),(0,2,3)]
    def test_header_and_touch(self):
        b=build_grid(self.v,self.t,2);n,h,buckets=decode_grid(b,2)
        self.assertEqual(n,2);self.assertEqual(h,[10,10,-10,-10,0,10,10,0]);self.assertEqual(buckets,[(0,1)]*4)
        audit_grid(b,self.v,self.t)
    def test_row_major(self):
        v=[(0,0,0),(1,0,0),(0,1,0),(9,0,0),(10,0,0),(9,1,0),(0,9,0),(1,9,0),(0,10,0)]
        t=[(0,1,2),(3,4,5),(6,7,8)]
        self.assertEqual(decode_grid(build_grid(v,t,2),3)[2],[(0,),(1,),(2,),()])
    def test_malformed(self):
        b=build_grid(self.v,self.t,2)
        for bad in (b[:-1],b+b'\0',b[:38]+b'\xff\xff'+b[40:]):
            with self.assertRaises(ValueError):decode_grid(bad,2)
        with self.assertRaisesRegex(ValueError,'does not match'):audit_grid(b,[(x+1,y,z) for x,y,z in self.v],self.t)
        with self.assertRaises(InterruptedError):build_grid(self.v,self.t,2,lambda:True)
    def test_export_opt_in_and_audit(self):
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        w=World(size=2,relief=0);w.navigation={'export':True,'cells':{'0,0':[1]*256,'1,0':[1]*256}}
        p=f.root/'Nav.esm';r=export(w,f.m,p);self.assertEqual(r['navigation_preflight']['nvgd'],0)
        w.navigation['spatial_grid']=True;r=export(w,f.m,p);b=p.read_bytes();a=audit_plugin(b)
        self.assertEqual(a,r['navigation_preflight']);self.assertEqual(a,audit_world(w));self.assertEqual(a['nvgd'],2);self.assertEqual(a['border_edges'],16);self.assertFalse(a['navi_written'])
        rs=[r for r in walk(b) if r.typ=='NAVM'];fields=rs[0].fields();fields['NVGD']=fields['NVGD'][:-1];rs[0]=replace(rs[0],raw=b''.join(sub(k,v) for k,v in fields.items()))
        with self.assertRaisesRegex(ValueError,'NVGD'):audit_records(rs)
        w.navigation['export']=False;export(w,f.m,p);self.assertFalse(any(r.typ=='NAVM' for r in walk(p.read_bytes())))

    def test_multiworld_grid_and_roundtrip(self):
        from multiworld import add, switch, STRIDE
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        w=World(size=1,relief=0);w.navigation={'export':True,'spatial_grid':True,'cells':{'0,0':[1]*256}}
        w=add(w,'Second','Second',2,relief=0);w.navigation={'export':True,'spatial_grid':True,'cells':{'0,0':[1]*256,'1,0':[1]*256}}
        project=f.root/'grid.ftt';w.save(project);w=World.load(project);p=f.root/'Multi.esp';r=export(w,f.m,p)
        a=audit_plugin(p.read_bytes());self.assertEqual(a['nvgd'],3);self.assertEqual(a['border_edges'],16);self.assertEqual(a,r['navigation_preflight'])
        rs={r.id:r for r in walk(p.read_bytes()) if r.typ=='NAVM'};self.assertEqual(len(rs),3);self.assertIn(0x01030000+STRIDE,rs)
        before=p.read_bytes();export(switch(w,0),f.m,p);self.assertEqual(before,p.read_bytes())

if __name__=='__main__':unittest.main()
