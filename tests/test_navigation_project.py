import unittest
from unittest.mock import patch
from copy import deepcopy
from core import World,export,walk,U
from ftt.navigation.navigation_project import prepare,rehearse,inspect,route,apply_settings
from test_native_interior_doors import NativeInteriorDoorTests
from ftt.travel.door_network import connect
from ftt.navigation.native_nav_publish import MAP_ID
from multiworld import add,connect as cross,switch

class ProjectNavTests(unittest.TestCase):
    def setUp(self):
        self.f=NativeInteriorDoorTests();self.f.setUp();self.addCleanup(self.f.doCleanups);self.w=self.f.w;self.m=self.f.fx.m;self.m.nav_version=11;self.m.navi_header=(MAP_ID,11,15)
    def test_prepare_isolated_and_settings(self):
        self.w.navigation={'cells':{'0,0':[1]*256}};c=self.f.room(self.w,'Room');c.pop('navigation_export');c.pop('navigation_door_links')
        other=add(self.w,'Other','Other',size=1,relief=0);other.navigation={'cells':{'0,0':[1]*256}};original=deepcopy(vars(other))
        candidate,rows,errors=prepare(other,True);self.assertFalse(errors);self.assertEqual(vars(other),original);self.assertTrue(candidate.navi_export);self.assertTrue(switch(candidate,0).navigation['spatial_grid']);self.assertTrue(switch(candidate,0).interiors[0]['navigation_door_links'])
        apply_settings(other,candidate);self.assertTrue(other.navigation['export']);self.assertTrue(switch(other,0).navigation['export']);self.assertEqual(switch(other,0).interiors[0]['navigation'],c['navigation'])
    def test_stale_and_missing(self):
        c=self.f.room(self.w,'Room');c['objects'][0]['x']+=100
        _,_,errors=prepare(self.w);self.assertTrue(any('stale' in e for e in errors));self.assertTrue(prepare(World(size=1))[2])
    def test_mixed_door_route_and_map(self):
        from test_door_network import door
        c=self.f.room(self.w,'Room');self.w.objects=[door(0,2000,2000)];self.w.navigation={'cells':{'0,0':[1]*256}};connect(self.w,self.m,(-1,0),(0,0),landing_b=dict(x=20,y=20,z=8,angle=0))
        candidate,rows,errors,r=rehearse(self.w,self.m,True);self.assertFalse(errors);self.assertTrue(r['summary']['navi_written']);self.assertEqual(len(r['transitions']),1);pair=r['transitions'][0];self.assertEqual(pair['status'],'Both linked');self.assertEqual(len(route(r,pair['a'],pair['b'])),1);self.assertEqual(route(r,pair['a'],pair['a']),[]);self.assertNotIn('export',self.w.navigation)
    def test_cross_world_and_unlinked(self):
        a=self.f.room(self.w,'A');w=add(self.w,'Other','Other',size=1);b=self.f.room(w,'B');p=dict(x=20,y=20,z=8,angle=0);cross(w,self.m,(0,0,0),(1,0,0),distance=64).update(landing_a=p,landing_b=p)
        _,_,e,r=rehearse(w,self.m);self.assertFalse(e);t=r['transitions'][0];self.assertEqual(len(route(r,t['a'],t['b'])),1)
        b['navigation_door_links']=False;path=self.f.fx.root/'Unlinked.esp';export(w,self.m,path);r=inspect(path.read_bytes());t=r['transitions'][0];self.assertEqual(t['status'],'One endpoint linked');self.assertIsNone(route(r,t['a'],t['b']))
    def test_excluded(self):
        c=self.f.room(self.w,'Room');self.w.navigation={'cells':{'0,0':[1]*256}};self.w.export_exclusions=['location:0'];_,_,e,r=rehearse(self.w,self.m,True);self.assertFalse(e);self.assertEqual(r['summary']['meshes'],1)
    def test_exterior_provenance(self):
        from ftt.navigation.navigation import scene_signature,provenance
        self.w.navigation={'cells':{'0,0':[1]*256},'sources':{'0,0':scene_signature(self.w)}}
        self.assertEqual(provenance(self.w),([],[]));self.w.heights[0][0]+=8
        self.assertEqual(provenance(self.w),(['0,0'],[]));self.assertTrue(any('stale' in e for e in prepare(self.w)[2]))
        self.w.navigation['sources']['0,0']=scene_signature(self.w);self.assertFalse(prepare(self.w)[2]);path=self.f.fx.root/'provenance.ftt';self.w.save(path);self.assertEqual(provenance(World.load(path)),([],[]))
    def test_actor_spawn_endpoints(self):
        from test_actor_placement import PlacementTests
        f=PlacementTests();f.setUp();self.addCleanup(f.doCleanups);w,ids=f.setup_world();f.place(w,ids)
        w.navigation={'cells':{'0,0':[1]*256}};_,_,errors,r=rehearse(w,f.m);self.assertFalse(errors)
        actors=[x for x in r['endpoints'].values() if x['kind']=='Actor / spawn'];self.assertEqual(len(actors),6);self.assertEqual(sum(x['region'] is not None for x in actors),3)
    def test_wrong_exterior_landing(self):
        from test_door_network import door
        from ftt.navigation.nav_doors import verify
        from core import P,fields
        c=self.f.room(self.w,'Room');self.w.objects=[door(0,2000,2000)];self.w.navigation={'cells':{'0,0':[1]*256},'export':True,'door_links':True};connect(self.w,self.m,(-1,0),(0,0),landing_b=dict(x=20,y=20,z=8,angle=0))
        path=self.f.fx.root/'Nav.esp';export(self.w,self.m,path);blob=path.read_bytes();rs=list(walk(blob));r=next(x for x in rs if x.typ=='REFR' and 'XNDP' in x.fields() and not any(k==1 for k,_ in x.path));xtel=r.fields()['XTEL'];bad=xtel[:4]+P('<3f',500,500,0)+xtel[16:];self.assertRaisesRegex(ValueError,'triangle does not contain',verify,blob.replace(xtel,bad,1))
    def test_ui(self):
        import time
        from app import App
        from ftt.navigation.navigation_project_ui import open_editor
        self.w.navigation={'cells':{'0,0':[1]*256}}
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.fx.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.m;a.sync();d=open_editor(a);self.assertIs(open_editor(a),d);d.run();until=time.monotonic()+15
        while d.busy and time.monotonic()<until:a.update();time.sleep(.025)
        self.assertFalse(d.busy);self.assertIsNotNone(d.result,d.text.get('1.0','end'))
        with patch('ftt.navigation.navigation_project_ui.messagebox.askyesno',return_value=True):d.apply()
        self.assertTrue(a.world.navigation['export']);a.undo_action();self.assertFalse(a.world.navigation.get('export'));d.close()

if __name__=='__main__':unittest.main()
