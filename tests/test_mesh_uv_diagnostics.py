import struct,unittest
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from PIL import Image
from meshes import Mesh,geom
from ftt.materials import mesh_uv_diagnostics as d
from ftt.materials.pbr_materials import stem,merge_assets,NEW_SCALARS

class UVDiagnosticsTests(unittest.TestCase):
    def mesh(self):
        return Mesh([(0,0,0),(1,0,0),(0,1,0),(1,1,0)],[(0,1,2),(1,3,2)],[(0,0),(1,0),(0,1),(1,1)],[(0,2,'textures/test.dds')])
    def test_stored_frame_and_uv_order(self):
        p=lambda f,*v:struct.pack('<'+f,*v)
        raw=p('iHBBB',0,3,0,0,1)+p('9f',0,0,0,1,0,0,0,1,0)+p('HB',4097,1)+p('9f',*(0,0,1)*3)+p('9f',*(0,1,0)*3)+p('9f',*(1,0,0)*3)+bytes(16)+p('B6f',0,-.2,0,1.2,0,0,1)+bytes(6)+p('HIB3H',1,3,1,0,1,2)
        frames={};v,f,uv=geom(raw,'NiTriShapeData',frames=frames);self.assertAlmostEqual(uv[0][0],-.2);self.assertAlmostEqual(uv[1][0],1.2);self.assertEqual(frames['tangents'][0],(0.,1.,0.));self.assertEqual(frames['bitangents'][0],(1.,0.,0.))
        m=Mesh(v,f,uv,[(0,1,None)],source_normals=frames['normals'],source_tangents=frames['tangents'],source_bitangents=frames['bitangents']);np.testing.assert_allclose(d.stored_frames(m),np.tile([1,0,0,-1],(3,1)))
        m.source_tangents=[(0,-1,0)]*3;np.testing.assert_allclose(d.stored_frames(m),np.tile([1,0,0,1],(3,1)))
        m.source_normals=[(0,1,0)]*3;np.testing.assert_allclose(d.preview_normals(m),np.tile([0,1,0],(3,1)))
    def test_overlap_repeated_and_checker(self):
        m=self.mesh();report,mask=d.analyze(m,[0,1],64);self.assertEqual(report['overlap_pixels'],0)
        m.faces.append((2,1,0));report,mask=d.analyze(m,[0,1,2],64);self.assertGreater(report['overlap_pixels'],1500);self.assertEqual(report['mirrored'],1)
        m.uvs=[(x+1,y) for x,y in m.uvs];report,_=d.analyze(m,[0,1,2],64);self.assertEqual(report['repeated'],3)
        im=d.checker((64,64));self.assertEqual(im.getpixel((0,10)),(230,56,38));self.assertEqual(im.getpixel((10,0)),(38,179,230))
    def test_padding_protects_other_islands(self):
        active=Image.new('L',(32,32));active.putpixel((10,10),255);occupied=Image.new('L',(32,32));occupied.putpixel((10,10),255);occupied.putpixel((11,10),255)
        pad=d.padding_mask(active,occupied,4);self.assertEqual(pad.getpixel((11,10)),0);self.assertEqual(pad.getpixel((10,10)),0);self.assertEqual(pad.getpixel((9,10)),255);self.assertEqual(pad.getpixel((2,2)),0)
    def test_native_probe_export(self):
        path='textures/test.dds';world=SimpleNamespace(global_textures={path:'old'},pbr_materials={});entry=d.install_probe(world,path,'chrome');self.assertNotIn(path,world.global_textures);files={};merge_assets(world,files);self.assertIn(path,files);self.assertIn(stem(path)+'_orm.dds',files);self.assertIn(b'metal_gain = 12.0',files[stem(path)+'.toml']);self.assertEqual(NEW_SCALARS['metal_gain'],12)
    def test_gpu_diagnostic_modes(self):
        from native_gl import Renderer
        from viewport import Camera
        from meshes import parse_nif
        from test_gpu import textured_nif
        from test_asset_materials import PATH,color
        try:r=Renderer()
        except Exception as exc:self.skipTest(str(exc))
        self.addCleanup(r.close);m=parse_nif(textured_nif());m.textures[PATH]=color((170,100,60,255));m.source_normals=[(0,0,1)]*len(m.vertices);m.source_bitangents=[(1,0,0)]*len(m.vertices);m.source_tangents=[(0,1,0)]*len(m.vertices);cam=Camera(width=180,height=180,extent=200,exaggeration=1,pitch=85,yaw=0)
        images=[]
        for mode in (0,8,9,10,11):
            m.reflection_preview={'diagnostic':mode};r.begin(cam);r.draw(m);self.assertIsNone(m.asset_pbr_error);images.append(r.image(180,180))
        self.assertEqual(len(set(images)),5)
    def test_native_tangent_switch(self):
        from test_nvforever_playtest import DirectTests
        f=DirectTests();f.setUp();self.addCleanup(f.doCleanups);f.b.publish(f.w,f.m)
        with patch('nvforever_playtest.subprocess.Popen') as spawn,patch('nvforever_playtest.idle'):
            for value in (True,False):
                f.b.launch(f.w,f.m,'engine',stored_tangents=value);self.assertEqual(spawn.call_args.kwargs['env']['NVF_STORED_TANGENTS'],str(int(value)))
    def test_probe_uses_real_resource_path(self):
        from ftt.materials.material_brush_ui import MaterialPaintStudio
        studio=SimpleNamespace(finish_stroke=lambda:None,job=None,paint_jobs=[],texture_key='face_paint/123',resource=SimpleNamespace(path='textures/truck.dds'),owner=SimpleNamespace(studio=SimpleNamespace(app=object())))
        with patch('nvforever_playtest_ui.open_playtest') as open_probe:
            MaterialPaintStudio.native_uv_probe(studio,'checker');self.assertEqual(open_probe.call_args.kwargs['uv_probe'],('textures/truck.dds','checker'))
