import struct, unittest
from pathlib import Path
from ftt.characters.facegen_preview import coefficients, Morph, tri_vertices, egm_deltas
from ftt.characters.character_preview import load_pieces, load_comparison, combine
from meshes import parse_nif
import test_project_characters as fixtures


def coeff_parts(s=1.,a=.5):
    return [('FGGS',struct.pack('<50f',s,*([0]*49))),('FGGA',struct.pack('<30f',a,*([0]*29))),('FGTS',bytes(200))]


def sidecars(vertices):
    n=len(vertices)
    tri=b'FRTRI003'+struct.pack('<10I',n,0,0,0,0,0,0,0,0,0)+bytes(16)+b''.join(struct.pack('<3f',*v) for v in vertices)
    zero=struct.pack('<f',0)+bytes(6*n)
    def mode(delta):return struct.pack('<f',.01)+struct.pack('<3h',*delta)*n
    egm=b'FREGM002'+struct.pack('<4I',n,50,30,1)+bytes(40)+mode((0,20,0))+zero*49+mode((10,0,0))+zero*29
    return tri,egm


class FaceGenTests(unittest.TestCase):
    def test_coefficients_and_morph(self):
        v=[(-1.,0.,0.),(1.,0.,0.),(0.,1.,2.)];tri,egm=sidecars(v);c=coefficients(coeff_parts());m=Morph(tri,egm,c)
        # Reordered and duplicated NIF vertices still map to the real TRI coordinates.
        got=m([v[2],v[0],v[0]]);self.assertEqual(m.mapped,3)
        for p,q in zip(got,[v[2],v[0],v[0]]):
            self.assertAlmostEqual(p[0],q[0]+.05);self.assertAlmostEqual(p[1],q[1]+.2);self.assertAlmostEqual(p[2],q[2])
        with self.assertRaisesRegex(ValueError,'do not match'):m([(100,100,100)])
        with self.assertRaises(ValueError):Morph(tri,egm[:-1],c)
        with self.assertRaises(ValueError):Morph(tri,egm,coefficients(coeff_parts(100)))(v)
        for parts in (coeff_parts()+[('FGGS',bytes(200))], [('FGGS',b'bad')],coeff_parts(float('nan'))):
            with self.assertRaises(ValueError):coefficients(parts)

    def test_transformed_reordered_seam_vertices_and_topology(self):
        v=[(-2.,0.,0.),(1.,0.,0.),(0.,2.,1.),(.2,-.4,4.)]
        f=[(0,1,2),(0,2,3),(1,3,2),(0,3,1)]
        tri,egm=sidecars(v);tri=bytearray(tri);struct.pack_into('<I',tri,12,len(f));tri.extend(b''.join(struct.pack('<3I',*x) for x in f))
        m=Morph(bytes(tri),egm,coefficients(coeff_parts()))
        # Translate and change coordinate axes and scale, reorder and duplicate a seam vertex.
        ids=[3,0,2,1,0];verts=[(20+2*v[i][2],30-2*v[i][0],100+2*v[i][1]) for i in ids];faces=[(1,3,2),(4,2,0),(3,0,2),(1,0,3)]
        got=m.map_geometry(verts,faces,[])
        self.assertTrue(any('coordinate/topology' in x for x in m.methods));self.assertEqual(m.mapped,5)
        for p,q in zip(got,verts):
            for a,b in zip(p,(q[0],q[1]-.1,q[2]+.4)):self.assertAlmostEqual(a,b,places=5)
        with self.assertRaisesRegex(ValueError,'no verified'):
            m.map_geometry(verts[:-1]+[(12,35,99)],faces,[])
        with self.assertRaisesRegex(ValueError,'no verified'):
            m.map_geometry(verts,[(1,4,2)],[])

    def test_uv_mapping_with_arbitrary_rotation(self):
        import math
        v=[(-2.,0.,0.),(1.,0.,0.),(0.,2.,1.),(.2,-.4,4.)];f=[(0,1,2),(0,2,3),(1,3,2),(0,3,1)]
        uv=[(.12,.21),(.72,.25),(.42,.62),(.31,.91)]
        tri,egm=sidecars(v);tri=bytearray(tri);struct.pack_into('<I',tri,12,len(f));struct.pack_into('<I',tri,32,1);tri.extend(b''.join(struct.pack('<3I',*x) for x in f));tri.extend(b''.join(struct.pack('<2f',*x) for x in uv))
        m=Morph(bytes(tri),egm,coefficients(coeff_parts()));a=.37;c=math.cos(a);s=math.sin(a)
        def rot(p):x,y,z=p;return (c*x-s*y,s*x+c*y,z)
        verts=[tuple(x+y for x,y in zip(rot(p),(2,5,100))) for p in v];got=m.map_geometry(verts,f,[(u,1-v) for u,v in uv]);self.assertTrue(any('UV/topology' in x for x in m.methods))
        d=rot((.05,.2,0))
        for p,q in zip(got,verts):
            self.assertLess(math.dist(p,tuple(a+b for a,b in zip(q,d))),1e-5)

    def test_indexed_topology_with_neutral_shape_difference(self):
        v=[(-2.,0.,0.),(1.,0.,0.),(0.,2.,1.),(.2,-.4,4.)]
        f=[(0,1,2),(0,2,3),(1,3,2),(0,3,1)]
        tri,egm=sidecars(v);tri=bytearray(tri);struct.pack_into('<I',tri,12,len(f));tri.extend(b''.join(struct.pack('<3I',*x) for x in f))
        m=Morph(bytes(tri),egm,coefficients(coeff_parts()))
        verts=[(x,y,z+100) for x,y,z in v];verts[1]=(1.03,.02,100.)
        got=m.map_geometry(verts,f,[])
        self.assertTrue(any('indexed topology' in x for x in m.methods))
        self.assertGreater(got[1][1],verts[1][1]+.19)
        with self.assertRaisesRegex(ValueError,'no verified'):m.map_geometry([(-2,0,100),(5,9,101),(0,2,101),(.2,-.4,104)],f,[])

    def test_uv_ambiguity_resolved_by_incident_triangles(self):
        from ftt.characters.facegen_preview import uv_topology_mapping
        uv=[(.1,.1),(.1,.1),(.2,.2),(.3,.3),(.4,.4),(.5,.5)]
        f=[(0,2,3),(1,4,5),(0,3,4)]
        ids=[1,0,2,3,4,5,0];faces=[(1,2,3),(0,4,5),(6,3,4)]
        self.assertEqual(uv_topology_mapping(list(enumerate(uv)),[uv[i] for i in ids],faces,f,False),ids)
        self.assertIsNone(uv_topology_mapping(list(enumerate(uv)),[uv[i] for i in ids],[(1,0,2),*faces[1:]],f,False))

    def test_mismatched_head_does_not_morph_eyes(self):
        from test_character_preview import CharacterPreviewTests
        f=CharacterPreviewTests();f.setUp();self.addCleanup(f.doCleanups);c=f.c
        c.parts+=coeff_parts();v=parse_nif((f.root/'meshes/eye.nif').read_bytes()).vertices;tri,egm=sidecars(v)
        (f.root/'meshes/eye.tri').write_bytes(tri);(f.root/'meshes/eye.egm').write_bytes(egm)
        a,notes=load_pieces(c);b,_=load_pieces(c,facegen=False)
        self.assertTrue(any('attachment geometry morphs skipped' in n for n in notes))
        self.assertEqual(next(p.mesh.vertices for p in a if p.label=='Left eye'),next(p.mesh.vertices for p in b if p.label=='Left eye'))

    def test_actual_assembly_and_reference_switch(self):
        f=fixtures.ProjectCharacterTests();f.setUp();self.addCleanup(f.doCleanups)
        c=f.c; c.parts=[(k,b) for k,b in c.parts if k not in ('FGGS','FGGA','FGTS')]+coeff_parts()
        v=parse_nif(f.head).vertices;tri,egm=sidecars(v)
        (f.root/'meshes/head.tri').write_bytes(tri);(f.root/'meshes/head.egm').write_bytes(egm)
        orig,edited,notes=load_comparison(c);head=next(p.mesh for p in orig if p.label=='Head')
        self.assertTrue(any('Head: experimental FaceGen applied' in n for n in notes),notes)
        for p,q in zip(head.vertices,v):self.assertAlmostEqual(p[1],q[1]+.2)
        self.assertEqual(head.faces,parse_nif(f.head).faces)
        self.assertEqual(combine(c,orig)[0].vertices,combine(c,edited,True)[0].vertices)
        c.facegen_preview=False;ref,_=load_pieces(c);self.assertEqual(next(p.mesh.vertices for p in ref if p.label=='Head'),v)
        c.facegen_preview=True;(f.root/'meshes/head.egm').write_bytes(egm[:-1]);ref,notes=load_pieces(c)
        self.assertEqual(next(p.mesh.vertices for p in ref if p.label=='Head'),v);self.assertTrue(any('FaceGen reference fallback' in n for n in notes))
        self.assertEqual((f.root/'meshes/head.nif').read_bytes(),f.head)

    def test_diagnostic_captures_reproducible_inputs(self):
        import json
        from ftt.characters.facegen_preview import diagnostic_data
        f=fixtures.ProjectCharacterTests();f.setUp();self.addCleanup(f.doCleanups);c=f.c
        c.parts=[(k,b) for k,b in c.parts if k not in ('FGGS','FGGA','FGTS')]+coeff_parts()
        v=parse_nif(f.head).vertices;tri,egm=sidecars(v)
        (f.root/'meshes/head.tri').write_bytes(tri);(f.root/'meshes/head.egm').write_bytes(egm)
        d=diagnostic_data(c);self.assertEqual(d['errors'],[]);self.assertEqual(d['tri']['vertices'],v)
        self.assertTrue(d['shapes']);self.assertEqual(len(d['egm']['combined_deltas']),len(v));self.assertEqual(set(d['assets']),{'nif','tri','egm'})
        self.assertNotIn(str(f.root),json.dumps(d))

    def test_shape_export_not_double_morphed(self):
        from shape_nif import baked_character
        f=fixtures.ProjectCharacterTests();f.setUp();self.addCleanup(f.doCleanups);c=f.c
        c.parts=[(k,b) for k,b in c.parts if k not in ('FGGS','FGGA','FGTS')]+coeff_parts();v=parse_nif(f.head).vertices;tri,egm=sidecars(v)
        (f.root/'meshes/head.tri').write_bytes(tri);(f.root/'meshes/head.egm').write_bytes(egm)
        c.shape_values={'Face depth':100};c.facegen_preview=True;a=baked_character(c);c.facegen_preview=False;b=baked_character(c)
        self.assertTrue(a.private_meshes);self.assertEqual({r:raw for r,(raw,_) in a.private_meshes.items()},{r:raw for r,(raw,_) in b.private_meshes.items()});self.assertEqual(c.private_meshes,{})
