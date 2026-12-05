import math,unittest
from dataclasses import replace
from meshes import Mesh
from ftt.characters.hair_fit import ScalpSurface,fit_hair,preferred_bind
from ftt.characters.character_preview import Piece,clear_hair_scalp


def sphere(n=40,rings=24):
    # Reference head with crown and lower neck bounds, skull center at 94.
    vs=[(0,0,100)]
    for j in range(1,rings):
        a=math.pi*j/rings
        vs.extend((5*math.sin(a)*math.cos(i*math.tau/n),4*math.sin(a)*math.sin(i*math.tau/n),94+6*math.cos(a)) for i in range(n))
    vs.append((0,0,88));end=len(vs)-1;fs=[]
    for i in range(n):fs.append((0,1+i,1+(i+1)%n))
    for j in range(rings-2):
        for i in range(n):
            a=1+j*n+i;b=1+j*n+(i+1)%n;fs.extend(((a,b,a+n),(b,b+n,a+n)))
    for i in range(n):fs.append((end,end-n+i,end-n+(i+1)%n))
    # Lower neck vertices make height match the assembled head range.
    vs.extend([(-2,-2,80),(2,-2,80),(0,2,80)]);fs.append(tuple(range(len(vs)-3,len(vs))))
    return Mesh(vs,fs)

class HairFitTests(unittest.TestCase):
    def test_rear_crown_and_lower_protection(self):
        head=sphere();verts=[(0,-2.4,94),(1,-2.5,94),(0,-2,96),(0,0,98.5),(1,0,98.5),(-1,0,98.5),(0,3.8,94),(1,3.5,94),(0,3.8,93),(0,-2,84),(1,-2,84),(-1,-2,84)]
        m=Mesh(verts,[(0,1,2),(3,4,5),(6,7,8),(9,10,11)],[(0,0)]*len(verts))
        notes=[];p=clear_hair_scalp(Piece('Hair',m),head,notes)
        self.assertLess(p.mesh.vertices[0][1],-3.95);self.assertGreater(p.mesh.vertices[3][2],100)
        self.assertEqual(p.mesh.vertices[6:],verts[6:]);self.assertEqual(m.vertices,verts)
        self.assertEqual(p.mesh.faces,m.faces);self.assertEqual(p.mesh.uvs,m.uvs);self.assertTrue(p.preview_placement)
        self.assertIs(clear_hair_scalp(p,head,[]),p);self.assertIs(p.unfitted_mesh,m)
    def test_duplicate_uv_seams_and_deep_guard(self):
        h=sphere();v=(0,-3,94);m=Mesh([v,(1,-3,94),(-1,-3,94),v,(0,0,94)],[(0,1,2),(3,1,4)])
        out,n,deep=fit_hair(m,h);self.assertEqual(out[0],out[3]);self.assertEqual(out[4],m.vertices[4]);self.assertGreater(n,0)
    def test_bind_selection(self):
        h=sphere();vs=[(x,-2.2,z) for z in (93,94,95) for x in (-1.5,-.5,.5,1.5)];m=Mesh(vs,[(0,1,4)],bind_vertices=[(x,y-1.5,z) for x,y,z in vs]);self.assertTrue(preferred_bind(m,h));self.assertFalse(preferred_bind(replace(m,bind_vertices=[(x,y-30,z) for x,y,z in vs]),h))

    def test_inward_conform_reduces_floating_side_shell(self):
        h=sphere();verts=[(0,-5.0,94),(1,-5.0,94),(-1,-5.0,94),(0,3.8,94)]
        m=Mesh(verts,[(0,1,2),(0,1,3)])
        out,n,_=fit_hair(m,h)
        self.assertGreater(n,0)
        self.assertGreater(out[0][1],m.vertices[0][1])
        self.assertGreater(out[1][1],m.vertices[1][1])
        self.assertEqual(out[3],m.vertices[3])
    def test_card_center_intersection(self):
        h=sphere();m=Mesh([(-2.5,-3.5,94),(2.5,-3.5,94),(0,-4.1,96)],[(0,1,2)])
        out,n,_=fit_hair(m,h);self.assertGreater(n,0);self.assertLess(out[0][1],m.vertices[0][1]);self.assertLess(out[1][1],m.vertices[1][1])

    def test_geometry_specific_attachment_translation(self):
        from ftt.characters.hair_fit import estimate_attachment_offset
        from ftt.characters.hair_preview_fit import transform
        h=sphere();shell=[v for v in h.vertices if v[2]>=91]
        def style(y,z,tail=False):
            vertices=[(x,yy+y,zz+z) for x,yy,zz in shell]
            if tail:vertices.extend([(0,-4,70),(0,-5,68),(1,-5,69)])
            return Mesh(vertices,[])
        a=style(1.6,1);b=style(-1.6,-1,True)
        fit_a=estimate_attachment_offset(a,h);fit_b=estimate_attachment_offset(b,h)
        self.assertLess(fit_a[1],-4);self.assertLess(fit_a[2],-1)
        self.assertGreater(fit_b[1],4);self.assertGreater(fit_b[2],1)
        self.assertEqual(estimate_attachment_offset(style(-1.6,-1),h),fit_b)
        self.assertEqual(estimate_attachment_offset(style(0,0),h),(0,0,0))
        self.assertEqual(estimate_attachment_offset(Mesh([(0,0,94)],[]),h),(0,0,0))
        result=transform(b.vertices,h,('Auto',100,100,100,*fit_b))
        for i in range(3):
            self.assertAlmostEqual(max(v[i] for v in result)-min(v[i] for v in result),b.bounds[i][1]-b.bounds[i][0])

    def test_fallback_estimated_before_vertex_conform(self):
        from ftt.characters.hair_preview_fit import default_for,transform
        h=sphere();v=[(x,y+1.6,z+1) for x,y,z in h.vertices[:-3]]
        raw=Mesh(v,h.faces[:-1]);piece=clear_hair_scalp(Piece('Hair',raw,head_local_fallback=True),h,[])
        fit=default_for(piece);self.assertEqual(fit[:4],('Raw',100,100,100))
        self.assertLess(fit[5],-4);self.assertLess(fit[6],-1)
        self.assertIs(piece.unfitted_mesh,raw)
        self.assertEqual(raw.vertices,v)
