import os, struct, time, unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from meshes import Mesh, MeshLibrary, parse_nif, BSA, IDENTITY
from viewport import Camera
from native_gl import Renderer
from gpu_view import thumbnail
from test_meshes import P
from core import World
import test_core

def dds():
    h=bytearray(128);h[:4]=b'DDS ';struct.pack_into('<I',h,4,124);struct.pack_into('<II',h,12,4,4);h[84:88]=b'DXT1'
    return bytes(h)+struct.pack('<HHI',0xf800,0xf800,0)

def textured_nif():
    def av(props):return P('iiiI3f9ffI',-1,0,-1,14,0,0,0,*IDENTITY,1,len(props))+b''.join(P('i',x) for x in props)+P('i',-1)
    shape=av([2])+P('ii',1,-1)
    data=P('iHBBB',0,3,0,0,1)+P('9f',-100,-100,0,100,-100,0,0,100,0)+P('HB4fB',1,0,0,0,0,100,0)+P('6f',0,0,1,0,.5,1)+P('HiH',0,-1,1)+P('IB3HH',3,1,0,1,2,0)
    prop=P('iiiHIII fIi',-1,0,-1,1,0,0,0,1.,3,3)
    path=b'textures\\rock.dds';texset=P('II',1,len(path))+path
    types=['NiTriShape','NiTriShapeData','BSShaderPPLightingProperty','BSShaderTextureSet'];blocks=[shape,data,prop,texset]
    return b'Gamebryo File Format, Version 20.2.0.7\n'+P('IBIII',0x14020007,1,11,len(blocks),34)+b'\0\0\0'+P('H',len(types))+b''.join(P('I',len(t))+t.encode() for t in types)+P('4H4I',0,1,2,3,*map(len,blocks))+P('III',0,0,0)+b''.join(blocks)+P('Ii',1,0)

class Materials(unittest.TestCase):
    def test_material_reference_and_uv(self):
        m=parse_nif(textured_nif());self.assertEqual(m.parts,[(0,1,'textures/rock.dds')]);self.assertEqual(m.uvs,[(0,0),(1,0),(.5,1)])
    def test_texture_archive_and_loose_override(self):
        with TemporaryDirectory() as t:
            root=Path(t);(root/'meshes').mkdir();(root/'meshes'/'rock.nif').write_bytes(textured_nif());folder=b'textures\0';name=b'rock.dds\0';raw=dds();pos=36+16+1+len(folder)+16+len(name)
            bsa=root/'Fallout - Textures.bsa';bsa.write_bytes(P('4s8I',b'BSA\0',104,36,3,1,1,len(folder),len(name),1)+P('QII',0,1,52+len(name))+P('B',len(folder))+folder+P('QII',0,len(raw),pos)+name+raw)
            m=MeshLibrary(root).load('rock.nif');self.assertEqual(m.textures['textures/rock.dds'],raw)
            (root/'Textures').mkdir();(root/'Textures'/'Rock.dds').write_bytes(b'override');self.assertEqual(MeshLibrary(root).load('rock.nif').textures['textures/rock.dds'],b'override')

class OpenGLTests(unittest.TestCase):
    def setUp(self):
        try:self.r=Renderer()
        except Exception as e:self.skipTest(str(e))
        self.addCleanup(self.r.close);self.cam=Camera(width=160,height=120,extent=200,exaggeration=1,pitch=85,yaw=0)
        self.m=parse_nif(textured_nif());self.m.textures['textures/rock.dds']=dds()
    def test_textured_render_and_thumbnail(self):
        r=self.r;r.begin(self.cam);r.draw(self.m);p=r.pixel(80,60,120);self.assertGreater(p&255,120);self.assertEqual(p>>8,0);self.assertTrue(thumbnail(r,self.m).startswith(b'P6\n144 112\n255\n'))
    def test_depth_and_pick(self):
        r=self.r;r.begin(self.cam,pick=True);r.draw(self.m,(0,0,50,0,1),pick=3);r.draw(self.m,(0,0,0,0,1),pick=2);self.assertEqual(r.pixel(80,60,120),3)
    def test_untextured_toggle(self):
        r=self.r;r.textured=False;r.begin(self.cam);r.draw(self.m);p=r.pixel(80,60,120);self.assertEqual(p&255,(p>>8)&255)

class GalleryGUI(unittest.TestCase):
    def test_gpu_view_gallery_and_selection(self):
        from app import App
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown);(f.root/'meshes').mkdir();(f.root/'meshes'/'rock.nif').write_bytes(textured_nif());(f.root/'textures').mkdir();(f.root/'textures'/'rock.dds').write_bytes(dds())
        with patch.dict(os.environ,{'NVF_SOFTWARE':'0'}):app=App(f.root/'settings.json')
        self.addCleanup(app.destroy)
        from workflows import WORLD
        app.select_workflow(WORLD);app.update()
        if not app.renderer:self.skipTest(app.renderer_error)
        errors=[];app.report_callback_exception=lambda *e:errors.append(e);app.game_master=f.m;app.world=World(size=1,relief=0);app.sync();app.update();app.query.set('TestRock');app.open_gallery()
        until=time.monotonic()+5
        while not app.gallery.photos and time.monotonic()<until:app.update();time.sleep(.02)
        self.assertTrue(app.gallery.photos);a=app.asset_results[0];app.gallery.select(a);self.assertEqual(app.current_asset().id,a.id)
        app.world.objects.append(dict(slot=0,base=a.id,x=2048,y=2048,angle=0,scale=1,offset=40));app.selected=0;app.focus_object();app.redraw();self.assertIsNotNone(app.view.gpu_scene);self.assertTrue(app.view.direct or app.canvas.find_withtag('gpu_scene'))
        x,y,_=app.view.camera.project(2048,2048,app.world.height(2048,2048)+40);self.assertEqual(app.view.object_at(x,y),0)
        app.tool.set('Move');until=time.monotonic()+2
        while set(app.view.handles)!={'X','Y','Z'} and time.monotonic()<until:app.update();time.sleep(.01)
        self.assertEqual(set(app.view.handles),{'X','Y','Z'});app.use_gl.set(False);app.switch_renderer();self.assertIsNone(app.view.renderer);self.assertEqual(errors,[])
