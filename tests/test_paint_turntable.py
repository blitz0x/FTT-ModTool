import tempfile, unittest
from types import SimpleNamespace
from pathlib import Path
from PIL import Image
from viewport import Camera
from ftt.materials.paint_turntable import Turntable,save_gif
from ftt.materials.material_brush import Brush,Preview
from test_material_brush import material
from test_asset_materials import PATH,color
import asset_materials as am

class TurntableTests(unittest.TestCase):
    def test_animated_gif_and_current_material(self):
        from native_gl import Renderer,LiveTexture
        from meshes import parse_nif
        from test_gpu import textured_nif
        try:r=Renderer()
        except Exception as exc:self.skipTest(str(exc))
        self.addCleanup(r.close)
        raw=color((200,30,20,255));mesh=parse_nif(textured_nif());mesh.textures[PATH]=raw
        b=Brush(am.blank(PATH),raw);b.select(material());p=Preview(mesh,PATH,b);mask=LiveTexture(Image.new('RGBA',(32,32),(255,255,255,255)));p.configure(PATH,mask)
        cam=Camera(width=180,height=180,extent=200,exaggeration=1,pitch=38,yaw=23)
        v=SimpleNamespace(mesh=mesh,renderer=r,camera=cam,background_mode='Default',preview_light=None,preview_materials=None)
        t=Turntable(v,128,12);frames=[t.frame(i) for i in range(t.count)]
        self.assertNotEqual(frames[0].tobytes(),frames[2].tobytes());self.assertEqual(cam.yaw,23);self.assertEqual(cam.width,180)
        for axis in ('X','Y','Z'):
            spin=Turntable(v,128,12,axis);reverse=Turntable(v,128,12,axis,True)
            first=spin.frame(0);quarter=spin.frame(3);last=spin.frame(12)
            self.assertNotEqual(first.tobytes(),quarter.tobytes(),axis)
            self.assertEqual(first.tobytes(),last.tobytes(),axis)
            self.assertEqual(reverse.frame(3).tobytes(),spin.frame(9).tobytes(),axis)
            self.assertFalse(hasattr(cam,'spin_basis'))
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'spin.gif';save_gif(path,frames)
            with Image.open(path) as im:
                self.assertEqual(im.size,(128,128));self.assertGreater(im.n_frames,1);self.assertEqual(im.info['loop'],0);self.assertEqual(im.info['duration'],80)
    def test_requires_renderer(self):
        with self.assertRaises(ValueError):Turntable(SimpleNamespace(mesh=object(),renderer=None))

    def test_axis_basis_and_direction(self):
        from ftt.materials.paint_turntable import camera_basis,rotated,view_angles,frame_delay
        import math
        cam=Camera(yaw=0,pitch=0,exaggeration=1)
        basis=camera_basis(cam)
        self.assertEqual(basis,((1.,0.,0.),(-0.,0.,1.),(0.,-1.,0.)))
        for axis in ('X','Y','Z'):
            for theta in (math.pi/2,math.pi,math.tau,-math.pi/2):
                r,u,v=[rotated(b,axis,theta) for b in basis]
                for a,b in ((r,u),(u,v),(v,r)):self.assertAlmostEqual(sum(x*y for x,y in zip(a,b)),0)
                for a in (r,u,v):self.assertAlmostEqual(sum(x*x for x in a),1)
                if theta==math.tau:
                    for a,b in zip((r,u,v),basis):
                        for x,y in zip(a,b):self.assertAlmostEqual(x,y)
        self.assertEqual(view_angles('Front'),(0.,0.));self.assertEqual(view_angles('Back'),(180.,0.));self.assertEqual(view_angles('Top'),(0.,90.));self.assertEqual(view_angles('Bottom'),(0.,-90.));self.assertEqual(view_angles('Right',180),(270.,0.));self.assertEqual(frame_delay(3.84,48),80)
