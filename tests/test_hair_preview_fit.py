import unittest
from types import SimpleNamespace
from meshes import Mesh
from ftt.characters.character_preview import Piece,combine
from ftt.characters.hair_preview_fit import DEFAULT,validated,transform,settings_for,default_for
from test_hair_fit import sphere

class PreviewFitTests(unittest.TestCase):
    def test_scales_about_skull_and_offsets(self):
        head=sphere();v=[(5,0,94),(0,-4,94),(0,0,100)]
        self.assertIs(transform(v,head,DEFAULT),v)
        out=transform(v,head,('Raw',80,75,50,5,10,-5))
        self.assertAlmostEqual(out[0][0],5)
        self.assertAlmostEqual(out[1][1],-1)
        self.assertAlmostEqual(out[2][2],96)
        self.assertEqual(v[2],(0,0,100))
    def test_validation(self):
        self.assertEqual(validated(['Auto','nan',100,100,0,0,0]),DEFAULT)
        self.assertEqual(validated(['Raw',1,400,90,-80,80,0]),('Raw',50,150,90,-30,30,0))
    def test_comparison_raw_and_isolation(self):
        h=sphere();raw=Mesh([(5,-1,94),(5,1,94),(4,0,98)],[(0,1,2)])
        fitted=Mesh([(6,-1,94),(6,1,94),(4,0,99)],raw.faces)
        hair=Piece('Hair',fitted,model_resource=SimpleNamespace(path='meshes/hair.nif'),scalp_checked=True,unfitted_mesh=raw)
        head=Piece('Head',h);c=SimpleNamespace(hair_preview_fits={'meshes/hair.nif':('Raw',80,80,80,0,0,0)},shared_replacements={})
        combined=combine(c,[head,hair])[0]
        self.assertEqual(combined.vertices[:len(h.vertices)],h.vertices)
        self.assertEqual(combined.vertices[len(h.vertices):],transform(raw.vertices,h,c.hair_preview_fits['meshes/hair.nif']))
        self.assertEqual(combine(c,[head,hair],preview_hair_fit=False)[0].vertices[len(h.vertices):],fitted.vertices)
        self.assertEqual(fitted.vertices[0],(6,-1,94));self.assertEqual(raw.vertices[0],(5,-1,94))
        c.hair_preview_fits={'meshes/other.nif':('Raw',80,80,80,0,0,0)}
        self.assertEqual(combine(c,[head,hair])[0].vertices[len(h.vertices):],fitted.vertices)

    def test_local_attachment_calibration_and_saved_override(self):
        from ftt.characters.character_preview import placed_attachment
        from ftt.characters.hair_studio_ui import inspection_mesh
        h=sphere();head=Piece('Head',h)
        raw=Mesh([(-2,0,0),(2,0,0),(0,-3,8)],[(0,1,2)])
        hair=placed_attachment(Piece('Hair',raw,model_resource=type('Resource',(),{'path':'meshes/hairbun.nif'})()),h,[])
        self.assertTrue(hair.head_local_fallback)
        self.assertEqual(default_for(hair),('Raw',100,100,100,0,0,0))
        # Each style gets its own measured default; no global empirical offset.
        hair.auto_hair_offset=(0,-8,-3)
        auto=default_for(hair)
        self.assertEqual(auto,('Raw',100,100,100,0,-8,-3))
        self.assertEqual(default_for(head),DEFAULT)
        hair.scalp_checked=True
        c=SimpleNamespace(hair_preview_fits={},shared_replacements={},private_meshes={},shared_meshes={},shape_values={})
        combined=combine(c,[head,hair])[0]
        expected=transform(hair.mesh.vertices,h,auto)
        self.assertEqual(combined.vertices[len(h.vertices):],expected)
        self.assertEqual(inspection_mesh(c,[head,hair],'Hair only')[0].vertices,expected)
        self.assertEqual(combine(c,[head,hair],preview_hair_fit=False)[0].vertices[len(h.vertices):],hair.mesh.vertices)
        c.hair_preview_fits={'meshes/hairbun.nif':auto}
        self.assertEqual(combine(c,[head,hair])[0].vertices[len(h.vertices):],expected)
        c.hair_preview_fits={'meshes/hairbun.nif':DEFAULT}
        self.assertEqual(combine(c,[head,hair])[0].vertices[len(h.vertices):],hair.mesh.vertices)
        self.assertEqual(raw.vertices,[(-2,0,0),(2,0,0),(0,-3,8)])

    def test_different_styles_have_independent_defaults_and_manual_overrides(self):
        from dataclasses import replace
        h=sphere();head=Piece('Head',h)
        raw=Mesh([(0,-4,94),(1,-4,95),(0,-3,97)],[(0,1,2)])
        a=Piece('Hair',raw,model_resource=type('Resource',(),{'path':'meshes/a.nif'})(),head_local_fallback=True,scalp_checked=True,auto_hair_offset=(0,3,-1))
        b=replace(a,model_resource=type('Resource',(),{'path':'meshes/b.nif'})(),auto_hair_offset=(0,-8,-4))
        c=SimpleNamespace(hair_preview_fits={'meshes/b.nif':('Auto',100,100,100,0,-13,-5)},shared_replacements={},private_meshes={},shared_meshes={},shape_values={})
        original=combine(c,[head,a])[0].vertices[len(h.vertices):]
        edited=combine(c,[head,b],True)[0].vertices[len(h.vertices):]
        self.assertEqual(original,transform(raw.vertices,h,default_for(a)))
        self.assertEqual(edited,transform(raw.vertices,h,c.hair_preview_fits['meshes/b.nif']))
        self.assertNotEqual(original,edited)
        c.hair_preview_fits.clear()
        self.assertEqual(combine(c,[head,b],True)[0].vertices[len(h.vertices):],transform(raw.vertices,h,default_for(b)))
        self.assertEqual(combine(c,[head,a])[0].vertices[len(h.vertices):],original)
