import unittest
from neck_diagnostics import measure, case, loops


def tube(z0,z1):
    v=[(x,y,z) for z in (z0,z1) for x,y in ((-2,-2),(2,-2),(2,2),(-2,2))]
    f=[]
    for i in range(4):
        j=(i+1)%4;f.extend([(i,j,j+4),(i,j+4,i+4)])
    return {'vertices':v,'faces':f}


class NeckTests(unittest.TestCase):
    def test_aligned_and_deformed(self):
        head=tube(10,20);body=tube(0,10)
        body['deformed_vertices']=[(x,y,z+2 if z==10 else z) for x,y,z in body['vertices']]
        d=measure(head,body)
        self.assertEqual(d['status'],'measured_candidate');self.assertEqual(d['reference']['head_to_body']['max'],0)
        self.assertEqual(d['deformed']['head_to_body']['max'],2);self.assertEqual(d['body_max_motion'],2)
        self.assertEqual(d['head_max_motion'],0)
    def test_weld_split(self):
        h=tube(10,20);v=[];f=[]
        for face in h['faces']:
            f.append(tuple(range(len(v),len(v)+3)));v.extend(h['vertices'][i] for i in face)
        self.assertEqual(sorted(map(len,loops(v,f))),[4,4])
    def test_capped_or_missing(self):
        h=tube(10,20);h['faces'] += [(0,1,2),(0,2,3)]
        self.assertEqual(measure(h,tube(0,10))['status'],'unmeasurable')
        self.assertEqual(case([])['status'],'unmeasurable')
    def test_ambiguous_outfit(self):
        b=tube(0,10);other=tube(0,10.4);other['vertices']=[(x+0.1,y,z) for x,y,z in other['vertices']];b['faces'] += [tuple(i+8 for i in f) for f in other['faces']];b['vertices']+=other['vertices']
        self.assertEqual(measure(tube(10,20),b)['status'],'unmeasurable')
    def test_bad_coordinates(self):
        h=tube(10,20);h['deformed_vertices']=[]
        self.assertEqual(measure(h,tube(0,10))['status'],'unmeasurable')

    def test_sloping_rim_guard(self):
        from ftt.characters.body_studio import neck_protection, neck_weight
        from meshes import Mesh
        head=tube(10,20)
        head['vertices']=[(x,y,z+(.8 if y>0 else 0)) for x,y,z in head['vertices']]
        body=tube(0,10)
        body['vertices']=[(x,y,z+(.8 if y>0 else 0)) for x,y,z in body['vertices']]
        self.assertEqual(measure(head,body)['status'],'measured_candidate')
        guard=neck_protection(Mesh(head['vertices'],head['faces']))
        self.assertIsNotNone(guard)
        for p in head['vertices'][:4]:
            self.assertEqual(neck_weight(p,guard),0.)
            self.assertEqual(neck_weight((p[0],p[1],p[2]+.2),guard),0.)
        self.assertEqual(neck_weight((0,0,0),guard),1.)
