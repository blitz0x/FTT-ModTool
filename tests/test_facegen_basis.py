import json, math, os, struct, unittest
from collections import defaultdict
from types import SimpleNamespace
from unittest.mock import patch
from ftt.characters.facegen_preview import (Morph,bounds,coefficients,race_geometry,preview_geometry_coefficients,indexed_topology_matches,uv_topology_mapping)
from test_facegen_preview import coeff_parts,sidecars

class FaceGenBasisTests(unittest.TestCase):
    def test_sex_specific_race_and_npc_offsets(self):
        male=coeff_parts(2,.4);female=coeff_parts(-3,.7)
        parts=[('MNAM',b''),('MODL',b'a'),('FNAM',b''),('MODL',b'b'),('MNAM',b''),*male,('FNAM',b''),*female]
        npc=coefficients(coeff_parts(1,.5))
        self.assertEqual(race_geometry(parts,False)['FGGS'][0],2)
        self.assertEqual(race_geometry(parts,True)['FGGS'][0],-3)
        c=SimpleNamespace(race=object(),female=True,index=SimpleNamespace(read=lambda _:SimpleNamespace(data=lambda:None)))
        with patch('core.fields',return_value=parts):
            combined,source,_=preview_geometry_coefficients(c,npc)
            self.assertEqual(combined['FGGS'][0],-2);self.assertAlmostEqual(combined['FGGA'][0],1.2);self.assertIn('female',source)
            self.assertEqual(npc['FGGS'][0],1);self.assertEqual(npc['FGTS'],combined['FGTS'])
        with patch('core.fields',return_value=[('FNAM',b''),('FGGS',b'bad')]):
            combined,source,_=preview_geometry_coefficients(c,npc);self.assertIs(combined,npc);self.assertIn('invalid',source)
    def test_tri_base_does_not_add_to_nif_neutral(self):
        v=[(-2.,0.,0.),(1.,0.,0.),(0.,2.,1.),(.2,-.4,4.)];f=[(0,1,2),(0,2,3),(1,3,2),(0,3,1)]
        tri,egm=sidecars(v);tri=bytearray(tri);struct.pack_into('<I',tri,12,len(f));tri.extend(b''.join(struct.pack('<3I',*x) for x in f))
        verts=[(x,y,z+100) for x,y,z in v];verts[1]=(1.03,.02,100.)
        legacy=Morph(bytes(tri),egm,coefficients(coeff_parts()));new=Morph(bytes(tri),egm,coefficients(coeff_parts()),tri_base=True)
        a=legacy.map_geometry(verts,f,[]);b=new.map_geometry(verts,f,[])
        self.assertIn('TRI statistical base',new.methods);self.assertNotEqual(a,b)
        # Identical statistical deformation, but the new base removes the local NIF-only shape difference.
        self.assertLess(b[1][0]-b[0][0],a[1][0]-a[0][0]-.01)
    @unittest.skipUnless(os.environ.get('NVF_FACEGEN_DIAGNOSTIC'),'optional user-provided geometry diagnostic')
    def test_real_geometry_report(self):
        with open(os.environ['NVF_FACEGEN_DIAGNOSTIC']) as f:j=json.load(f)
        s=j['shapes'][0];t=j['tri'];v=s['vertices'];m=Morph.__new__(Morph);m.vertices=t['vertices'];m.polys=t['polys'];m.corners=t['corners'];m.deltas=j['egm']['combined_deltas'];span=max(hi-lo for lo,hi in bounds(m.vertices));m.tolerance=span*1e-4;m.max_delta=span*.45;m.bins=defaultdict(list);m.surface_error=None
        for i,p in enumerate(m.vertices):m.bins[m.cell(p)].append(i)
        self.assertTrue(indexed_topology_matches(len(v),s['faces'],t['polys']))
        self.assertEqual(uv_topology_mapping(m.corners,s['uvs'],s['faces'],m.polys,False),list(range(len(v))))
        results=[]
        for mode in (False,True):
            m.tri_base=mode;m.mapped=0;m.methods=set();out=m.map_geometry(v,s['faces'],s['uvs']);self.assertEqual(m.mapped,len(v));self.assertTrue(all(math.isfinite(x) for p in out for x in p));self.assertLess(max(math.dist(a,b) for a,b in zip(v,out)),span*.1);results.append(out)
        self.assertNotEqual(*results)

    @unittest.skipUnless(os.environ.get('NVF_FACEGEN_DIAGNOSTIC'),'optional user-provided geometry diagnostic')
    def test_real_eyelid_rims(self):
        from meshes import Mesh
        from ftt.characters.character_preview import eye_rim,eye_socket,fit_eye_to_rim
        from test_eye_assembly import RimFitTests
        with open(os.environ['NVF_FACEGEN_DIAGNOSTIC']) as f:j=json.load(f)
        s=j['shapes'][0];head=Mesh(s['vertices'],s['faces'],s['uvs'])
        for side in (-1,1):
            rim=eye_rim(head,side);self.assertEqual(len(rim),14)
            x,y,z=eye_socket(head,side);eye=RimFitTests().eye((x,y-.9,z));out,delta=fit_eye_to_rim(eye.vertices,eye.faces,head,side)
            self.assertIsNotNone(delta);self.assertGreater(delta[1],0);self.assertEqual(len(out),len(eye.vertices))
