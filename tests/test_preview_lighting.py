import unittest
from preview_lighting import DEFAULT,validated,lighting_shade
from meshes import Mesh
from viewport import Camera
from native_gl import Renderer
from mesh_view import projected_faces
from PIL import Image
from io import BytesIO

class PreviewLightingTests(unittest.TestCase):
    def test_settings_validation_and_directions(self):
        self.assertEqual(validated({'bad':1}),DEFAULT)
        self.assertEqual(validated([{},None,[]]),DEFAULT)
        front=('Directional','100%','Front');back=('Directional','100%','Back')
        self.assertGreater(lighting_shade((0,1,0),front),lighting_shade((0,1,0),back))
        self.assertEqual(lighting_shade((0,1,0),('Flat','150%','Front')),1.5)
        self.assertEqual(lighting_shade((0,-1,0),('Flat','150%','Back')),1.5)
    def test_software_brightness(self):
        m=Mesh([(-50,-50,0),(50,-50,0),(0,50,0)],[(0,1,2)])
        cam=Camera(width=100,height=100,extent=100,pitch=85,yaw=0,exaggeration=1)
        cam.preview_light=('Flat','50%','Front');low=projected_faces(m,m.vertices,cam)[0][2]
        cam.preview_light=('Flat','100%','Front');high=projected_faces(m,m.vertices,cam)[0][2]
        self.assertGreater(int(high[1:3],16),int(low[1:3],16))
    def test_opengl_exposure_and_no_leak(self):
        try:r=Renderer()
        except Exception as e:self.skipTest(str(e))
        self.addCleanup(r.close)
        m=Mesh([(-50,-50,0),(50,-50,0),(0,50,0)],[(0,1,2)],[(0,0),(1,0),(.5,1)],[(0,1,'test.dds')]);f=BytesIO();Image.new('RGBA',(4,4),(64,64,64,255)).save(f,format='DDS');m.textures['test.dds']=f.getvalue()
        cam=Camera(width=100,height=100,extent=100,pitch=85,yaw=0,exaggeration=1)
        def sample(settings):
            cam.preview_light=settings;r.begin(cam);r.draw(m);self.assertEqual(r.GetError(),0);return r.pixel(50,50,100)&255
        legacy=sample(None);half=sample(('Flat','50%','Front'));full=sample(('Flat','100%','Front'));bright=sample(('Flat','200%','Front'))
        self.assertGreater(full,half*1.8);self.assertGreater(bright,full*1.8);self.assertEqual(sample(None),legacy);self.assertEqual(sample(('Flat','100%','Front')),full)
        # Also confirm an untextured draw has the expected brightness at high exposure.
        r.textured=False;self.assertGreater(sample(('Flat','200%','Front')),sample(('Flat','50%','Front')))
        # A new normal viewport never inherits the character light.
        other=Camera(width=100,height=100,extent=100,pitch=85,yaw=0,exaggeration=1);r.textured=True;r.begin(other);r.draw(m);self.assertEqual(r.pixel(50,50,100)&255,legacy)
