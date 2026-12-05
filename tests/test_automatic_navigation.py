import unittest,zipfile
from copy import deepcopy
from core import World,export,export_archive,walk,U
from ftt.travel.door_network import connect
from interiors import object_id
from ftt.navigation.nav_doors import verify
from multiworld import add,switch,STRIDE
from test_native_interior_doors import NativeInteriorDoorTests
from ftt.navigation.native_nav_publish import MAP_ID

class AutomaticNavigationTests(unittest.TestCase):
    def setUp(self):
        self.f=NativeInteriorDoorTests();self.f.setUp();self.addCleanup(self.f.doCleanups);self.w=self.f.w;self.w.auto_navigation=True;self.m=self.f.fx.m;self.root=self.f.fx.root
    def room(self,w,name):
        c=self.f.room(w,name);c.pop('navigation_export');c.pop('navigation_door_links');return c
    def test_default_and_archive_preserves_project(self):
        a=self.room(self.w,'A');b=self.room(self.w,'B');p=dict(x=20,y=20,z=8,angle=0);connect(self.w,self.m,(0,0),(1,0),landing_a=p,landing_b=p);before=deepcopy(vars(self.w));out=self.root/'Auto.zip';r=export_archive(self.w,self.m,out)
        with zipfile.ZipFile(out) as z:blob=z.read(r['plugin'])
        verify(blob);rs={r.id:r for r in walk(blob)};self.f.assert_marker(rs,a);self.f.assert_marker(rs,b);self.assertEqual(r['automatic_navigation']['interiors'],2);self.assertEqual(before,vars(self.w));self.assertFalse(any(x.typ=='NAVI' for x in rs.values()))
        self.w.auto_navigation=False;export(self.w,self.m,self.root/'Manual.esp');self.assertFalse(any(x.typ=='NAVM' for x in walk((self.root/'Manual.esp').read_bytes())))
    def test_stale_blocks_without_replacing_output_and_exclusion(self):
        c=self.room(self.w,'Room');out=self.root/'Auto.esp';export(self.w,self.m,out);before=out.read_bytes();c['objects'][0]['x']+=1
        with self.assertRaisesRegex(ValueError,'stale'):export(self.w,self.m,out)
        self.assertEqual(before,out.read_bytes());self.w.export_exclusions=['location:0:0'];export(self.w,self.m,out);self.assertFalse(any(x.typ=='NAVM' for x in walk(out.read_bytes())))
    def test_multiworld_migration_and_save(self):
        a=self.room(self.w,'A');w=add(self.w,'Other','Other',size=1);b=self.room(w,'B');p=dict(x=20,y=20,z=8,angle=0)
        from multiworld import connect as cross
        cross(w,self.m,(0,0,0),(1,0,0),distance=64).update(landing_a=p,landing_b=p)
        out=self.root/'Auto.esp';export(w,self.m,out);rs={r.id:r for r in walk(out.read_bytes())};self.f.assert_marker(rs,a);self.f.assert_marker(rs,b,STRIDE);w.auto_navigation=False;path=self.root/'Auto.ftt';w.save(path);self.assertFalse(switch(World.load(path),0).auto_navigation)
        d=vars(World(size=1)).copy();d.pop('auto_navigation');self.assertTrue(World(**d).auto_navigation)
    def test_original_home_door_late_finalization_and_navi(self):
        from test_npc_visual_placement import persistent_fixture
        from original_locations import include
        from original_scenery import allocate
        from test_door_network import door
        from ftt.navigation.interior_navigation import signature
        from ftt.navigation.native_nav_publish import verify as verify_map
        m=persistent_fixture(self.m);m.nav_version=11;m.navi_header=(MAP_ID,11,15)
        a=self.room(self.w,'Home');b=self.room(self.w,'Other room');a['spawn']=[20,20,8,0];a['objects'].append(door(1,100,100));a['navigation']['source']=signature(a);p=dict(x=20,y=20,z=8,angle=0)
        connect(self.w,m,(0,1),(1,0),landing_a=p,landing_b=p)
        include(self.w,m,0x106);area=self.w.original_areas[str(0x106)];key=allocate(self.w);area.setdefault('objects',{})[key]=dict(base=0x102,x=2000.,y=2000.,offset=512.,angle=0.,angle_x=0.,angle_y=0.,scale=1.,disabled=False);area['next_object']=int(key)+1
        a['objects'][0]['original_home_link']=dict(cell=0x106,object=key,reverse=False);self.w.navi_export=True
        out=self.root/'Original.esp';r=export(self.w,m,out);blob=out.read_bytes();verify(blob);self.assertTrue(verify_map(blob));rs={r.id:r for r in walk(blob)};ref=rs[object_id(a,a['objects'][0])];self.assertIn('XNDP',ref.fields());nav=rs[U('<I',ref.fields()['XNDP'])[0]];self.assertEqual(U('<6I',nav.fields()['DATA'])[-1],2);self.assertFalse(r.get('navigation_door_warnings'))
