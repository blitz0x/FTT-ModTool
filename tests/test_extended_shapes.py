import math, unittest
from ftt.characters.body_studio import ShapeFrame, SLIDERS, FACE_SLIDERS, SHAPE_LIMIT, preset

class ExtendedShapeTests(unittest.TestCase):
    def test_each_slider_extreme_and_legacy(self):
        body=[(x,y,z) for z in (0,16.5,35.5,49,51.5,58,61.5,73.5,74.5,81.5,86) for x in (-14,-10,-6,6,10,14) for y in (-6,6)]
        head=[(x,y,86+14*t) for t in (0,.1,.14,.2,.22,.26,.28,.32,.35,.39,.4,.43,.47,.48,.51,.53,.55,.57,.60,.65,.69,.72,.78,1) for x in (-5,-3,-2.15,-1.5,-.8,.8,1.5,2.15,3,5) for y in (-3,3)]
        for frame,vertices,sliders in [(ShapeFrame(body,head_vertices=head),body,SLIDERS),(ShapeFrame(head,True),head,FACE_SLIDERS)]:
            for name in sliders:
                for sign in (-1,1):
                    with self.subTest(slider=name,sign=sign):
                        a=frame.deform(vertices,{name:sign*100});b=frame.deform(vertices,{name:sign*SHAPE_LIMIT})
                        self.assertTrue(any(math.dist(v,w)>1e-5 for v,w in zip(vertices,a)))
                        for v,w,u in zip(vertices,a,b):
                            for x,y,z in zip(v,w,u):self.assertAlmostEqual(z-x,2*(y-x))
                        self.assertEqual(frame.deform(vertices,{name:sign*500}),b)
    def test_preset_extended_and_reject_invalid(self):
        for name in SLIDERS|FACE_SLIDERS:
            for v in (-200,200):self.assertEqual(preset({name:v},{},[])['sliders'][name],v)
            for v in (-201,201,float('nan'),float('inf')):
                with self.assertRaises(ValueError):preset({name:v},{},[])
