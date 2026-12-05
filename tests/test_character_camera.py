import math
import unittest
from copy import copy
from meshes import Mesh
from ftt.characters.character_camera import front_yaw, mesh_front, offset_value
from viewport import Camera


def head(yaw=180):
    # Central facial landmarks are in front of the cheek plane. The atlas
    # side islands and back of the head must not determine camera orientation.
    verts=[];uvs=[]
    for x,y,u in ((-3,3,.32),(0,5,.50),(3,3,.68)):
        for z,v in ((-1,.38),(0,.50),(1,.62),(2,.65)):
            verts.append((x,y,z));uvs.append((u,v))
    verts.extend([(-4,-4,0),(4,-4,0),(-4,0,5),(4,0,-5)])
    uvs.extend([(.1,.5),(.9,.5),(.5,.1),(.5,.9)])
    a=math.radians(yaw-180);c,s=math.cos(a),math.sin(a)
    # Positive rotation of +Y to -X increases camera yaw.
    return [(c*x-s*y+20,s*x+c*y-13,z+100) for x,y,z in verts],uvs


class CameraFacingTests(unittest.TestCase):
    def test_rotated_head_and_flipped_uv(self):
        for expected in (0,90,180,270,225):
            with self.subTest(expected=expected):
                v,uv=head(expected)
                self.assertAlmostEqual(front_yaw(v,uv),expected)
                self.assertAlmostEqual(front_yaw(v,[(u,1-y) for u,y in uv]),expected)
    def test_front_and_side_use_camera_projection(self):
        # User's reported case: the actual face points -X. With the old
        # yaw=180 preset the nose was screen-right; the old side was rear.
        v,uv=head(270);yaw=front_yaw(v,uv);c=Camera(yaw=yaw,pitch=0,extent=20,width=400,height=400,exaggeration=1)
        left,right,nose=v[1],v[9],v[5]
        self.assertLess(c.project(*nose)[2],c.project(*left)[2]);self.assertAlmostEqual(c.project(*nose)[0],(c.project(*left)[0]+c.project(*right)[0])/2)
        c.yaw=(yaw-90)%360;self.assertAlmostEqual(c.project(*left)[0],c.project(*right)[0])
    def test_ambiguous_and_missing_uv_fallback(self):
        v,uv=head();self.assertEqual(front_yaw(v,[],90),90);self.assertEqual(front_yaw(v,[(0,0)]*len(v),270),270)
        self.assertEqual(front_yaw([(x,0,z) for x,y,z in v],uv),180)
        self.assertEqual(offset_value('nan'),0);self.assertEqual(offset_value(-90),270)
    def test_current_pose_not_body_or_hair(self):
        v,uv=head(180);m=Mesh([(999,999,999)]*50+v,[],[(.5,.5)]*50+uv);m.preview_head_range=(50,len(v));self.assertEqual(mesh_front(m),180)
        posed=copy(m);posed.vertices=m.vertices[:50]+head(270)[0];self.assertEqual(mesh_front(posed),270);self.assertEqual(mesh_front(m),180)
