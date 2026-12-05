import unittest,copy
from ftt.navigation.interior_navigation import move_vertex,split_triangle,regions,pack_draft,unpack_draft,validate
from test_interior_navigation import gen,obj

class InteriorGeometry(unittest.TestCase):
    def test_shared_vertex_and_independent_layers(self):
        d=gen([obj(0),obj(1,z=256)]);before=copy.deepcopy(d)
        r=move_vertex(d,(64,64,0),(69,61,-8))
        self.assertEqual(d,before);self.assertGreater(sum((69,61,-8) in map(tuple,f[:3]) for f in r['faces']),1)
        self.assertEqual([f for f in r['faces'] if f[0][2]==256],[f for f in d['faces'] if f[0][2]==256]);self.assertEqual(sorted(regions(r)[1]),[8,8]);self.assertEqual(unpack_draft(pack_draft(r)),r)
    def test_bad_movement_is_atomic(self):
        d=gen([obj(0)]);before=copy.deepcopy(d)
        for new in ((128,128,0),(-1,64,0),(64,64,float('nan')),(9000,0,0)):
            with self.assertRaises(ValueError):move_vertex(d,(64,64,0),new)
        self.assertEqual(d,before);self.assertIs(move_vertex(d,(64,64,0),(64,64,0)),d)
    def test_step_seam(self):
        d=gen([obj(0),obj(1,x=128,z=16)])
        self.assertEqual(regions(d)[1],[16]);self.assertRaisesRegex(ValueError,'step-connected',move_vertex,d,(128,64,0),(120,64,0));r=move_vertex(d,(128,64,0),(128,64,3));self.assertEqual(regions(r)[1],[16])
    def test_split_preserves_edges_and_states(self):
        d=gen([obj(0),obj(1,z=256)]);d['faces'][0][3]=2
        r=split_triangle(d,0);self.assertEqual(len(r['faces']),18);self.assertEqual([f[3] for f in r['faces'][:3]],[2,2,2]);self.assertEqual(sorted(regions(r)[1]),[8,10]);self.assertEqual(r['faces'][3:],d['faces'][1:]);validate(r)
        d['faces'][0][3]=0;r=split_triangle(d,0);self.assertEqual([f[3] for f in r['faces'][:3]],[0,0,0]);self.assertRaises(ValueError,split_triangle,d,-1)
    def test_overlap_rejected_but_stacked_allowed(self):
        d=dict(step=64,source='0'*64,missing=[],faces=[[[0,0,0],[10,0,0],[0,10,0],1],[[12,0,0],[22,0,0],[12,10,0],1]])
        self.assertRaisesRegex(ValueError,'overlapping',move_vertex,d,(10,0,0),(20,0,0));d['faces'][1]=[[12,0,50],[22,0,50],[12,10,50],1];validate(move_vertex(d,(10,0,0),(20,0,0)))
