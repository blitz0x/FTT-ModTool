import os,struct,time,unittest
from unittest.mock import patch
from core import World,Master,group,record,z,fid
from meshes import Mesh
from terrain_visual import material_meshes,TILE_UNITS,texture_preview
from viewport import Camera
from native_gl import Renderer
import test_core
from test_gpu import dds

class TerrainVisual(unittest.TestCase):
    def setUp(self):
        self.f=test_core.Tests();self.f.setUp();self.addCleanup(self.f.tearDown)
        path=self.f.m.path
        path.write_bytes(path.read_bytes()+group(0,'LTEX',record('LTEX',0x110,[('EDID',z('Dirt')),('TNAM',fid(0x120))]))+group(0,'TXST',record('TXST',0x120,[('EDID',z('DirtSet')),('TX00',z('Landscape\\Dirt.dds'))])))
        self.master=Master(path)
    def test_resolve_ltex(self):
        self.assertEqual(self.master.landscape_paths,{0x110:'textures/landscape/dirt.dds'});self.assertNotIn(0x120,self.master.entries)
    def test_uv_and_alpha_and_cache(self):
        w=World(size=1,relief=0);w.paint={'0':{'272':64,'273':128}}
        m=Mesh([(0,0,0),(128,0,0),(0,128,0)],[(0,1,2)])
        a=material_meshes(m,w,256,{272:('dirt',dds())},{})
        self.assertEqual(len(a),3);self.assertAlmostEqual(a[1].alphas[0],64/127);self.assertAlmostEqual(a[2].alphas[0],128/255);self.assertEqual(a[0].uvs[1],(128/TILE_UNITS,0));self.assertEqual(a[1].alphas[1],0);self.assertIs(a,material_meshes(m,w,256,{272:('dirt',a[1].textures['dirt'])},{}))
    def test_gl_blends_diffuse_and_pick(self):
        try:r=Renderer()
        except Exception as e:self.skipTest(str(e))
        self.addCleanup(r.close)
        w=World(size=1,relief=0);w.paint={str(i):{'272':128} for i in (0,1,w.n,w.n+1)}
        m=Mesh([(0,0,0),(128,0,0),(128,128,0),(0,128,0)],[(0,1,2),(0,2,3)])
        green=dds()[:128]+struct.pack('<HHI',0x07e0,0x07e0,0)
        layers=material_meshes(m,w,256,{256:('red',dds()),272:('green',green)},{})
        c=Camera(x=64,y=64,z=0,width=120,height=120,extent=160,pitch=85,yaw=0,exaggeration=1)
        r.begin(c)
        for layer in layers:r.draw(layer,terrain=True)
        p=r.pixel(60,60,120);red=p&255;g=(p>>8)&255
        self.assertGreater(red,70);self.assertGreater(g,70);self.assertLess(abs(red-g),8);self.assertEqual(p>>16,0)
        r.begin(c,pick=True);r.draw(m,pick=7);self.assertEqual(r.pixel(60,60,120),7);self.assertEqual(r.GetError(),0)
    def test_async_load_and_toggle(self):
        from app import App
        folder=self.f.root/'textures'/'landscape';folder.mkdir(parents=True);(folder/'dirt.dds').write_bytes(dds())
        with patch.dict(os.environ,{'NVF_SOFTWARE':'0'}):a=App(self.f.root/'prefs.json')
        self.addCleanup(a.destroy)
        if not a.renderer:self.skipTest(a.renderer_error)
        a.game_master=self.master;a.world=World(size=1,relief=0,texture=0x110);a.select_workflow('World Builder');a.sync();a.update()
        until=time.monotonic()+5
        while '1/1' not in a.land_status.get() and time.monotonic()<until:a.update();time.sleep(.03)
        self.assertIn('1/1',a.land_status.get());a.land_textured.set(False);a.switch_landscape();self.assertIn('material colors',a.land_status.get());self.assertIsNotNone(a.view.gpu_scene)

    def test_measured_texture_repeat_and_cell_seams(self):
        w=World(size=2,relief=0)
        self.assertEqual(TILE_UNITS,256)
        m=Mesh([(3968,0,0),(4096,0,0),(4224,0,0)],[(0,1,2)])
        a=material_meshes(m,w,256,{256:('red',dds())},{})[0]
        self.assertEqual(a.uvs,[(15.5,0),(16,0),(16.5,0)])
    def test_unlit_texture_preview_and_filter(self):
        try:r=Renderer()
        except Exception as e:self.skipTest(str(e))
        self.addCleanup(r.close)
        r.textured=False
        data=texture_preview(r,'red',dds(),size=64)
        self.assertTrue(data.startswith(b'P6\n64 64\n255\n'))
        self.assertGreater(r.pixel(32,32,64)&255,249)
        self.assertEqual(r.pixel(32,32,64)>>8,0)
        self.assertFalse(r.textured)
        self.assertGreaterEqual(r.land_anisotropy,1);self.assertLessEqual(r.land_anisotropy,16)
        self.assertEqual(r.GetError(),0)
