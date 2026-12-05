import unittest,io,struct
from PIL import Image
from meshes import Mesh,parse_nif
from native_gl import Renderer
from viewport import Camera
from test_gpu import textured_nif
from test_meshes import P

class MaterialTests(unittest.TestCase):
    def test_authored_slot(self):
        raw=textured_nif();old=b'textures\\rock.dds';new=b'textures\\rock_n.dds'
        # The last texture set is the final block before the root list.
        oldblock=P('II',1,len(old))+old
        newblock=P('II',2,len(old))+old+P('I',len(new))+new
        pos=raw.index(oldblock)
        # locate the unique size array by the suffix of the header
        sizes=struct.pack('<I',len(oldblock));end=raw.index(b'\n')+1
        # walk header to last size using Reader, rather than guessing byte offsets
        from meshes import Reader
        r=Reader(raw);r.skip(end);r.get('IBIII');[r.skip(r.get('B')) for _ in range(3)];[r.string() for _ in range(r.get('H'))];r.skip(4*2+3*4)
        self.assertEqual(r.get('I'),len(oldblock));offset=r.p-4
        raw=raw[:offset]+P('I',len(newblock))+raw[offset+4:pos]+newblock+raw[pos+len(oldblock):]
        self.assertEqual(parse_nif(raw,True).normal_paths,{0:'textures/rock_n.dds'})
        self.assertFalse(parse_nif(raw).normal_paths)
    def test_real_shader_pixels_and_reset(self):
        try:r=Renderer()
        except Exception as e:self.skipTest(str(e))
        self.addCleanup(r.close)
        def dds(c):
            b=io.BytesIO();Image.new('RGBA',(4,4),c).save(b,format='DDS');return b.getvalue()
        m=Mesh([(-50,-50,0),(50,-50,0),(0,50,0)],[(0,1,2)],[(0,0),(1,0),(.5,1)],[(0,1,'diff')]);m.textures={'diff':dds((120,65,35,255))}
        cam=Camera(width=100,height=100,extent=100,pitch=85,yaw=0,exaggeration=1)
        def sample(mode):
            cam.preview_light=mode;r.begin(cam);r.draw(m);self.assertEqual(r.GetError(),0);return r.pixel(50,50,100)
        before=sample(None);base=sample(('Game','100%','Above'));self.assertIsNone(r.character_shader_error);self.assertIsNotNone(r.character_shader)
        m.normal_paths={0:'n'};m.normal_textures={'n':dds((128,128,255,255))};gloss=sample(('Game','100%','Above'));self.assertNotEqual(gloss,base)
        m.normal_textures={'n':dds((255,128,128,0))};detail=sample(('Game','100%','Above'));self.assertNotEqual(detail,gloss)
        self.assertEqual(sample(None),before)

    def test_calibration_uniforms_reuse_geometry_and_textures(self):
        from preview_materials import MaterialSettings, validated, DEFAULT
        self.assertEqual(validated({'skin_tone':999,'warmth':float('nan')}).skin_tone,150)
        self.assertEqual(validated({'warmth':float('nan')}).warmth,DEFAULT.warmth)
        try:r=Renderer()
        except Exception as e:self.skipTest(str(e))
        self.addCleanup(r.close)
        def dds(c):
            b=io.BytesIO();Image.new('RGBA',(4,4),c).save(b,format='DDS');return b.getvalue()
        m=Mesh([(-50,-50,0),(50,-50,0),(0,50,0)],[(0,1,2)],[(0,0),(1,0),(.5,1)],[(0,1,'diff')]);m.textures={'diff':dds((140,85,40,255))}
        m.normal_paths={0:'n'};m.normal_textures={'n':dds((128,128,255,255))}
        cam=Camera(width=100,height=100,extent=100,pitch=85,yaw=0,exaggeration=1);cam.preview_light=('Game','100%','Above')
        def sample(settings):
            cam.preview_materials=settings;r.begin(cam);r.draw(m);self.assertEqual(r.GetError(),0);self.assertIsNone(r.character_shader_error);return r.pixel(50,50,100)
        base=sample(DEFAULT);uploads=r.texture_uploads;geom=r.geometry[(id(m),cam.preview_light)]
        self.assertEqual(sample(MaterialSettings(skin_tone=50,warmth=-50)),base) # no skin on this material
        m.material_skin_ranges={0}
        dark=sample(MaterialSettings(skin_tone=50));self.assertLess(dark&255,base&255)
        cool=sample(MaterialSettings(warmth=-50));self.assertLess(cool&255,base&255);self.assertGreater((cool>>16)&255,(base>>16)&255)
        gray=sample(MaterialSettings(saturation=0));self.assertEqual(gray&255,(gray>>8)&255)
        self.assertNotEqual(sample(MaterialSettings(specular=0)),base)
        self.assertEqual(sample(DEFAULT),base)
        self.assertEqual(r.texture_uploads,uploads);self.assertIs(r.geometry[(id(m),cam.preview_light)],geom)
        cam.preview_light=None;r.begin(cam);r.draw(m);legacy=r.pixel(50,50,100)
        cam.preview_materials=MaterialSettings(skin_tone=50,saturation=0);r.begin(cam);r.draw(m);self.assertEqual(r.pixel(50,50,100),legacy)
