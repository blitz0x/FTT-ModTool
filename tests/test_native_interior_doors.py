import unittest
from core import World,export,walk,U
from interiors import new_cell,object_id
from ftt.navigation.interior_navigation import pack_draft,signature
from ftt.navigation.interior_nav_export import nav_id
from ftt.navigation.nav_doors import verify,DOOR_FLAG
from ftt.travel.door_network import connect
from test_door_network import door
from multiworld import add,connect as cross,STRIDE
import test_core

class NativeInteriorDoorTests(unittest.TestCase):
    def setUp(self):
        self.fx=test_core.Tests();self.fx.setUp();self.addCleanup(self.fx.tearDown)
        self.w=World(size=1,relief=0,auto_navigation=False)
    def room(self,w,name,blocked=False):
        c=new_cell(w,name);w.interiors.append(c);c['objects']=[door(0,100,100)]
        faces=[[[0,0,0],[256,0,0],[0,256,0],1]]
        if blocked:faces.append([[0,0,24],[256,0,24],[0,256,24],0])
        c['navigation']=pack_draft(dict(step=64,source=signature(c),missing=[],faces=faces));c.update(navigation_export=True,navigation_door_links=True);return c
    def emit(self,w=None):
        p=self.fx.root/'TestDoorNav.esp';r=export(w or self.w,self.fx.m,p);b=p.read_bytes();verify(b);return {x.id:x for x in walk(b)},r
    def assert_marker(self,rs,c,off=0):
        ref=object_id(c,c['objects'][0])+off;nav=nav_id(c)+off
        self.assertEqual(U('<IhH',rs[ref].fields()['XNDP']),(nav,0,0));self.assertEqual(U('<IHH',rs[nav].fields()['NVDP']),(ref,0,0));self.assertTrue(U('<I',rs[nav].fields()['NVTR'],12)[0]&DOOR_FLAG)
    def test_two_interior_doors_and_optout(self):
        a=self.room(self.w,'A');b=self.room(self.w,'B');p=dict(x=20,y=20,z=8,angle=0)
        connect(self.w,self.fx.m,(0,0),(1,0),landing_a=p,landing_b=p)
        rs,r=self.emit();self.assertEqual(r['navigation_door_warnings'],[]);self.assert_marker(rs,a);self.assert_marker(rs,b)
        a['navigation_door_links']=False;rs,_=self.emit();self.assertNotIn('XNDP',rs[object_id(a,a['objects'][0])].fields());self.assert_marker(rs,b)
    def test_blocked_nearest_and_missing(self):
        a=self.room(self.w,'A',True);b=self.room(self.w,'B');connect(self.w,self.fx.m,(0,0),(1,0),landing_a=dict(x=20,y=20,z=25,angle=0),landing_b=dict(x=500,y=500,z=8,angle=0));rs,r=self.emit();self.assertEqual(len(r['navigation_door_warnings']),2);self.assertIn('Blocked',r['navigation_door_warnings'][0]);self.assertFalse(any('XNDP' in x.fields() for x in rs.values()))
    def test_cross_world_selective_and_reopen(self):
        a=self.room(self.w,'A');w=add(self.w,'Other','OtherWorld',size=1);b=self.room(w,'B');p=dict(x=20,y=20,z=8,angle=0);cross(w,self.fx.m,(0,0,0),(1,0,0),distance=64).update(landing_a=p,landing_b=p)
        rs,r=self.emit(w);self.assert_marker(rs,a);self.assert_marker(rs,b,STRIDE)
        path=self.fx.root/'test.json';w.save(path);w=World.load(path);rs,_=self.emit(w);self.assert_marker(rs,b,STRIDE)
        w.export_exclusions=['location:0:0'];rs,_=self.emit(w);self.assertFalse(any('XNDP' in x.fields() for x in rs.values()))
    def test_mixed_exterior_interior(self):
        a=self.room(self.w,'A');self.w.objects=[door(0,2000,2000)];self.w.navigation={'export':True,'door_links':True,'cells':{'0,0':[1]*256}};connect(self.w,self.fx.m,(-1,0),(0,0),landing_b=dict(x=20,y=20,z=8,angle=0));rs,r=self.emit();self.assert_marker(rs,a);self.assertEqual(sum(x.typ=='REFR' and 'XNDP' in x.fields() for x in rs.values()),2)
