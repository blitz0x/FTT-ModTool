import unittest
from core import World
from test_interior_nav_doors import room
from ftt.navigation.interior_nav_regions import inspect


def square(x=0,z=0,state=1):
    a=[x,0,z];b=[x+64,0,z];c=[x+64,64,z];d=[x,64,z]
    return [[a,b,c,state],[a,c,d,state]]

class RegionInspection(unittest.TestCase):
    def check(self,faces):
        return inspect(room(World(size=1),'Test',faces))
    def test_exact_and_step_regions(self):
        r=self.check(square()+square(64));self.assertEqual([g['count'] for g in r['groups']],[4]);self.assertFalse(r['seams'])
        r=self.check(square()+square(64,16));self.assertEqual([g['count'] for g in r['groups']],[2,2]);self.assertEqual(r['summary']['draft_regions'],1);self.assertEqual(len(r['seams']),1);self.assertEqual(r['seams'][0]['gap'],16)
    def test_horizontal_gap_and_stacked_floors(self):
        r=self.check(square()+square(96));self.assertEqual(len(r['groups']),2);self.assertFalse(r['seams']);self.assertEqual(r['gaps'][0]['distance'],32)
        r=self.check(square()+square(0,256));self.assertEqual(len(r['groups']),2);self.assertFalse(r['seams']);self.assertFalse(r['gaps'])
    def test_blocked_faces_keep_draft_indices(self):
        r=self.check(square(state=0)+square(64)+square(192));self.assertEqual(set(r['labels']),{2,3,4,5});self.assertEqual(r['groups'][0]['first'],2)
    def test_cancellation(self):
        c=room(World(size=1),'Test',square());self.assertRaises(InterruptedError,inspect,c,lambda:True)
    def test_stitch_and_preserve_original(self):
        from ftt.navigation.interior_nav_regions import stitch
        c=room(World(size=1),'Test',square()+square(64,16));old=c['navigation'];r=inspect(c)
        raw,after=stitch(c,r['seams'][0]);self.assertEqual(after['summary']['regions'],1);self.assertEqual(c['navigation'],old);self.assertNotEqual(raw,old);self.assertEqual(raw['states'],old['states'])
    def test_stitch_rejects_wrong_candidate_and_blocked(self):
        from ftt.navigation.interior_nav_regions import stitch
        c=room(World(size=1),'Test',square()+square(64,16));r=inspect(c);self.assertRaises(ValueError,stitch,c,dict(r['seams'][0],gap=3))
        faces=square()+square(64,16)+[[[64,0,0],[128,0,0],[64,64,0],0]]
        c=room(World(size=1),'Test',faces);r=inspect(c);self.assertRaisesRegex(ValueError,'blocked',stitch,c,r['seams'][0])
