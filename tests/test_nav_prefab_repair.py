import unittest
from copy import deepcopy
from meshes import Mesh
from ftt.navigation.interior_navigation import generate,pack_draft,signature,repair_layer_conflicts,DEFAULT_CLEARANCE
from ftt.navigation.interior_nav_export import build
from test_interior_navigation import floor,obj
from test_native_interior_doors import NativeInteriorDoorTests
from core import export,walk,U
from ftt.navigation.automatic_navigation import prepare

class PrefabRepair(unittest.TestCase):
    def test_actual_triangle_footprint(self):
        # An obstruction wholly in the upper half of one tile must not
        # turn the lower half red (old square test blocked both).
        wall=Mesh([(8,48,0),(8,60,0),(8,60,112),(8,48,112)],[(0,1,2),(0,2,3)])
        d=generate({'objects':[obj(0),obj(1,2)]},{1:floor(64,64),2:wall}.get,lambda i:'Floors' if i==1 else 'Furniture',clearance=DEFAULT_CLEARANCE)
        self.assertEqual([f[3] for f in d['faces']],[1,0])
    def test_dynamic_actor_and_linked_door(self):
        wall=Mesh([(12,0,0),(12,64,0),(12,64,112),(12,0,112)],[(0,1,2),(0,2,3)])
        for cat,linked,want in [('Actors & encounters',False,True),('Doors',True,True),('Doors',False,False)]:
            o=obj(1,2)
            if linked:o['original_home_link']={'cell':1,'object':'1'}
            d=generate({'objects':[obj(0),o]},{1:floor(64,64),2:wall}.get,lambda i:'Floors' if i==1 else cat)
            self.assertEqual(all(f[3] for f in d['faces']),want)
    def test_generated_duplicate_floor_samples(self):
        d=generate({'objects':[obj(0),obj(1,z=8),obj(2,z=256)]},lambda _:floor(64,64),lambda _:'Floors')
        self.assertEqual(len(d['faces']),4)
        self.assertEqual({p[2] for f in d['faces'] for p in f[:3]},{8,256})
    def test_repair_and_export_existing_nonmanifold(self):
        fx=NativeInteriorDoorTests();fx.setUp();self.addCleanup(fx.doCleanups);w=fx.w;w.auto_navigation=True;c=fx.room(w,'Prefab')
        faces=[[[0,0,0],[64,0,0],[64,64,0],1],[[0,0,0],[64,0,0],[64,64,8],1],[[64,0,0],[0,0,0],[0,-64,0],1]]
        # Move within the valid cell bounds.
        for f in faces:
            for p in f[:3]:p[0]+=128;p[1]+=128
        faces += [[[128,128,256],[192,128,256],[192,192,256],2],[[256,256,0],[320,256,0],[320,320,0],0]]
        raw=pack_draft(dict(step=64,source=signature(c),missing=[],faces=faces));c['navigation']=raw
        with self.assertRaisesRegex(ValueError,'Non-manifold'):build(c)
        before=deepcopy(vars(w));prepared,notes,warnings,count=prepare(w,fx.fx.m);self.assertEqual(count,1);self.assertIn('repaired 1',notes[0]);self.assertTrue(warnings);self.assertEqual(before,vars(w));self.assertEqual(build(prepared.interiors[0])[1]['triangles'],3)
        p=fx.fx.root/'repair.esp';export(w,fx.fx.m,p);nav=next(r for r in walk(p.read_bytes()) if r.typ=='NAVM');self.assertEqual(U('<6I',nav.fields()['DATA'])[2],3);self.assertEqual(before,vars(w))
    def test_unrelated_invalid_geometry_still_rejected(self):
        fx=NativeInteriorDoorTests();fx.setUp();self.addCleanup(fx.doCleanups);w=fx.w;w.auto_navigation=True;c=fx.room(w,'Bad')
        c['navigation']=pack_draft(dict(step=64,source=signature(c),missing=[],faces=[[[0,0,0],[64,0,0],[64,64,0],1],[[0,0,0],[64,0,0],[32,64,0],1]]))
        with self.assertRaisesRegex(ValueError,'same-direction'):prepare(w,fx.fx.m)
