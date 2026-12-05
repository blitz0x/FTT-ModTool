import unittest
from core import World,export,walk,fields,P,U,node_count,record,group,Master
from ftt.navigation.native_nav_publish import verify,MAP_ID
from ftt.navigation.native_nav_map import inspect_blob
import test_core

class NativePublishTests(unittest.TestCase):
    def setUp(self):
        self.fx=test_core.Tests();self.fx.setUp();self.addCleanup(self.fx.tearDown)
        self.m=self.fx.m;self.m.nav_version=11;self.m.navi_header=(MAP_ID,11,15)
        self.w=World(size=2,relief=0);self.w.navigation={'export':True,'spatial_grid':True,'cells':{'0,0':[1]*256,'1,0':[1]*256}};self.p=self.fx.root/'Test.esp'
    def test_disabled_then_enabled(self):
        export(self.w,self.m,self.p);self.assertFalse(verify(self.p.read_bytes()))
        self.w.navi_export=True;r=export(self.w,self.m,self.p);blob=self.p.read_bytes();self.assertTrue(verify(blob));self.assertTrue(r['navigation_preflight']['navi_written']);self.assertEqual(r['navigation_map_entries'],2)
        recs=list(walk(blob));navi=next(r for r in recs if r.typ=='NAVI');self.assertEqual(navi.id,MAP_ID);self.assertEqual([k for k,b in fields(navi.data())],['NVER','NVMI','NVMI','NVCI','NVCI']);self.assertEqual(U('<I',recs[0].fields()['HEDR'],4)[0],node_count(blob)-1)
        # Do not mutate the previous output if validation fails.
        self.w.navigation['spatial_grid']=False
        with self.assertRaisesRegex(ValueError,'NVGD'):export(self.w,self.m,self.p)
        self.assertEqual(blob,self.p.read_bytes())
    def test_multiworld_selection_and_reopen(self):
        from multiworld import add,switch
        self.w.navi_export=True;w=add(self.w,'Other','OtherWorld',size=1,relief=0);w.navigation={'export':True,'spatial_grid':True,'cells':{'0,0':[1]*256}}
        self.assertTrue(switch(w,0).navi_export);p=self.fx.root/'Project.ftt';w.save(p);w=World.load(p);r=export(w,self.m,self.p);self.assertEqual(r['navigation_map_entries'],3);self.assertTrue(verify(self.p.read_bytes()))
        w.export_exclusions=['location:0'];r=export(w,self.m,self.p);self.assertEqual(r['navigation_map_entries'],1);self.assertTrue(verify(self.p.read_bytes()))
        w.export_exclusions=['location:0','location:1'];export(w,self.m,self.p);self.assertFalse(verify(self.p.read_bytes()))
    def test_master_header_detected(self):
        p=self.m.path;p.write_bytes(p.read_bytes()+group(0,'NAVI',record('NAVI',MAP_ID,[('NVER',P('<I',11))])));self.assertEqual(Master(p).navi_header,(MAP_ID,11,15))
    def test_corrupted_map(self):
        self.w.navi_export=True;export(self.w,self.m,self.p);blob=self.p.read_bytes();navi=next(r for r in walk(blob) if r.typ=='NAVI');row=next(b for k,b in fields(navi.data()) if k=='NVMI');broken=blob.replace(row,row[:4]+P('<I',0xdeadbeef)+row[8:],1)
        with self.assertRaisesRegex(ValueError,'does not match'):verify(broken)
    def test_cross_world_doors_and_master(self):
        import test_native_interior_doors as fixture
        from multiworld import add,connect
        f=fixture.NativeInteriorDoorTests();f.setUp();self.addCleanup(f.doCleanups);f.fx.m.nav_version=11;f.fx.m.navi_header=(MAP_ID,11,15)
        f.room(f.w,'A');w=add(f.w,'Other','OtherWorld',size=1);f.room(w,'B');w.navi_export=True
        p=dict(x=20,y=20,z=8,angle=0);connect(w,f.fx.m,(0,0,0),(1,0,0),distance=64).update(landing_a=p,landing_b=p)
        path=f.fx.root/'Door.esp';r=export(w,f.fx.m,path);self.assertEqual(r['navigation_map_entries'],2);self.assertTrue(verify(path.read_bytes()))
        w.export_exclusions=['location:0:0'];export(w,f.fx.m,path);self.assertTrue(verify(path.read_bytes()))
    def test_archive_and_runtime_case(self):
        import zipfile
        from core import export_archive
        from runtime_verification import cases
        self.w.navi_export=True
        path=self.fx.root/'Mod.zip';r=export_archive(self.w,self.m,path)
        with zipfile.ZipFile(path) as z:self.assertTrue(verify(z.read(r['plugin'])))
        self.assertIn('navi-merge',{r['id'] for r in cases(self.w,self.w)})
    def test_dlc_identity(self):
        import test_multiworld_masters as fixture
        from ftt.navigation.interior_navigation import generate,pack_draft
        from test_interior_navigation import floor
        f=fixture.ProjectMasterTests();f.setUp();self.addCleanup(f.doCleanups);f.m.nav_version=11;f.m.navi_header=(MAP_ID,11,15)
        w=f.project();c=w.interiors[0];c['navigation']=pack_draft(generate(c,lambda _:floor(),lambda _:'Floors',clearance=0));c['navigation_export']=True;w.navi_export=True
        path=f.root/'Multi.esp';export(w,f.m,path);blob=path.read_bytes();self.assertTrue(verify(blob));data=inspect_blob(blob);self.assertEqual(int(data['maps'][0]['mesh'],16)>>24,len(data['masters']))
