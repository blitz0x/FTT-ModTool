import unittest,struct,tempfile,json,os
from pathlib import Path
from ftt.navigation.native_nav_map import center,candidate,inspect_plugin,from_sample
from core import P,World,export,walk,U
import test_core

class MapCandidateTests(unittest.TestCase):
    def test_payload(self):
        a,b=candidate(0x201,0x202,(-2,5),[(0,0,0),(3,3,3),(6,6,6)],[(0,9,1),(0,7,0),(0,9,2)],[(8,0,0),(6,1,0)])
        self.assertEqual(a,P('<IIIhh3fI',0,0x201,0x202,5,-2,3,3,3,0))
        self.assertEqual(b,P('<8I',0x201,2,7,9,0,2,8,6))
    def test_invalid(self):
        for v in ([],[(0,0,float('nan'))]):self.assertRaises(ValueError,center,v)
        self.assertRaises(ValueError,candidate,1,2,(65536,0),[(0,0,0)],[],[])
    def test_export_and_selective(self):
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        w=World(size=2,relief=0);w.navigation={'export':True,'spatial_grid':True,'cells':{'0,0':[1]*256,'1,0':[1]*256}}
        path=f.root/'Test.esp';export(w,f.m,path);before=path.read_bytes();r=inspect_plugin(path)
        self.assertEqual(r['summary'],dict(meshes=2,candidates=2,skipped=0,with_grid=2));self.assertEqual(r['existing_navi'],[]);self.assertEqual(path.read_bytes(),before)
        self.assertEqual({tuple(m['grid_xy']) for m in r['maps']},{(0,0),(1,0)})
        ids={int(m['mesh'],16) for m in r['maps']}
        for m in r['maps']:
            b=bytes.fromhex(m['nvci']);self.assertEqual(U('<I',b,4)[0],1);self.assertEqual({U('<I',b)[0],U('<I',b,8)[0]},ids)
        self.assertRaises(InterruptedError,inspect_plugin,path,lambda:True)
        w.export_exclusions=['location:0'];export(w,f.m,path);self.assertEqual(inspect_plugin(path)['summary']['meshes'],0)
    def test_cross_world_door_candidates(self):
        import test_native_interior_doors as fixture
        from multiworld import add,connect
        from ftt.navigation.native_nav_evidence import candidate_connections
        f=fixture.NativeInteriorDoorTests();f.setUp();self.addCleanup(f.doCleanups)
        f.room(f.w,'A');w=add(f.w,'Other','OtherWorld',size=1);f.room(w,'B')
        p=dict(x=20,y=20,z=8,angle=0);connect(w,f.fx.m,(0,0,0),(1,0,0),distance=64).update(landing_a=p,landing_b=p)
        path=f.fx.root/'Door.esp';export(w,f.fx.m,path);r=inspect_plugin(path);self.assertEqual(r['summary']['candidates'],2)
        rs={x.id:x for x in walk(path.read_bytes())}
        for m in r['maps']:
            ids=candidate_connections(bytes.fromhex(m['nvci']))['arrays'][2];self.assertEqual(len(ids),1);self.assertEqual(rs[int(ids[0],16)].typ,'REFR')
            self.assertEqual(U('<I',rs[int(ids[0],16)].fields()['XNDP'])[0],int(m['mesh'],16))
        w.export_exclusions=['location:0:0'];export(w,f.fx.m,path);r=inspect_plugin(path);self.assertEqual(r['summary']['candidates'],1);self.assertEqual(candidate_connections(bytes.fromhex(r['maps'][0]['nvci']))['arrays'][2],[])
    def test_multi_master_identity(self):
        import test_multiworld_masters as fixture
        from ftt.navigation.interior_navigation import generate,pack_draft
        from test_interior_navigation import floor
        f=fixture.ProjectMasterTests();f.setUp();self.addCleanup(f.doCleanups)
        w=f.project();w.auto_navigation=False;c=w.interiors[0];c['navigation']=pack_draft(generate(c,lambda _:floor(),lambda _:'Floors',clearance=0));c['navigation_export']=True
        path=f.root/'Multi.esp';export(w,f.m,path);r=inspect_plugin(path);self.assertEqual(r['summary']['candidates'],1);m=r['maps'][0];self.assertEqual(int(m['mesh'],16)>>24,len(r['masters']));self.assertEqual(m['cell'],m['location']);self.assertEqual(m['grid_xy'],[0,0])
    def test_actual_evidence_optional(self):
        p=os.environ.get('FTT_NAV_EVIDENCE')
        if not p:self.skipTest('Set FTT_NAV_EVIDENCE to a local matched evidence JSON')
        rows=[from_sample(s) for s in json.loads(Path(p).read_text())['samples']]
        maps=[m for r in rows for m in r['map_comparisons']];connections=[m for r in rows for m in r['connection_comparisons']]
        self.assertEqual(sum(m['exact'] for m in maps),7);self.assertEqual(sum(m['center_exact'] for m in maps),8);self.assertTrue(all(m['location_grid_exact'] for m in maps));self.assertTrue(all(m['exact'] for m in connections))
