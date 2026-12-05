import unittest
from dataclasses import replace
from threading import Event
from meshes import Mesh
from ftt.characters.outfit_auto_fit import prepare,solve
from ftt.characters.outfit_inspection import inspect
from ftt.characters.outfit_correction import validated,deform
from sculpt import Field

PATH='meshes/test.nif'

def fixture(crossing=True,embedded=False):
    # Local garment patch straddles a skin plane on the outside of a torso.
    verts=[(4.95 if crossing else 5.4,0,10),(5.25,1,10),(5.25,0,11),(-5,-2,0),(-5,2,0),(-5,0,40),(5.1,-.2,10.1),(5.1,.8,10.1),(5.1,0,10.9)]
    m=Mesh(verts,[(0,1,2),(3,4,5),(6,7,8)])
    m.outfit_inspection_ranges=[('Inventory outfit: Test','garment',0,2),('Inventory outfit: Test' if embedded else 'Upper body','skin',2,1)]
    m.outfit_reference_vertices=list(verts);m.outfit_correction_ranges=[(PATH,0,9 if embedded else 6)]
    return m

class AutoFitTests(unittest.TestCase):
    def test_improvement_and_exact_field_parity(self):
        m=fixture();data=prepare(m,PATH);r=solve(data,256)
        self.assertEqual(r.before,1);self.assertEqual(r.after,0);self.assertTrue(r.dabs,r.reason)
        self.assertTrue(validated({PATH:r.dabs}));field=Field(r.dabs,'Body',data.center[0]);v=deform(field,m.vertices[:6],m.vertices[:6])+m.vertices[6:]
        self.assertEqual(inspect(replace(data.mesh,vertices=tuple(v))).crossed,0)
        self.assertEqual(m.vertices,fixture().vertices);self.assertEqual(v[6:],m.vertices[6:]);self.assertEqual(v[3:6],m.vertices[3:6])
    def test_skip_clean_or_embedded_skin_or_limit(self):
        for mesh,budget in ((fixture(False),256),(fixture(True,True),256),(fixture(),0)):
            with self.subTest(mesh=mesh,budget=budget):self.assertFalse(solve(prepare(mesh,PATH),budget).dabs)
    def test_cancel_and_invalid_path(self):
        e=Event();e.set()
        with self.assertRaisesRegex(ValueError,'canceled'):solve(prepare(fixture(),PATH),256,e)
        with self.assertRaisesRegex(ValueError,'identifiable'):prepare(fixture(),'meshes/other.nif')
    def test_no_skin_no_change(self):
        m=fixture();m.outfit_inspection_ranges=m.outfit_inspection_ranges[:1];r=solve(prepare(m,PATH),256);self.assertFalse(r.dabs);self.assertIn('incomplete',r.reason)
