import struct, math, zlib, unittest, time
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from meshes import BSA, MeshLibrary, parse_nif, IDENTITY
from mesh_view import world_vertices, axis_delta
from app import App
from core import World, export, walk
import test_core

P=lambda f,*v:struct.pack('<'+f,*v)
def fixture_nif(strips=False):
    # Synthetic Fallout 3/New Vegas 20.2.0.7 stream 34 with two node transforms.
    def av(t,scale=1,rotation=IDENTITY):return P('iiiI3f9ffIi',-1,0,-1,14,*t,*rotation,scale,0,-1)
    node=av((10,20,30),2)+P('IiI',1,1,0)
    shape=av((3,4,5),1,(0,1,0,-1,0,0,0,0,1))+P('ii',2,-1)
    data=P('iHBBB',0,4,0,0,1)+P('12f',0,0,0,100,0,0,0,100,0,0,0,100)+P('HB4fBHiH',0,0,0,0,0,100,0,0,-1,2)
    data+=P('HHB4H',1,4,1,0,1,2,3) if strips else P('IB6HH',6,1,0,1,2,0,2,3,0)
    types=['BSFadeNode','NiTriStrips' if strips else 'NiTriShape','NiTriStripsData' if strips else 'NiTriShapeData'];blocks=[node,shape,data]
    return b'Gamebryo File Format, Version 20.2.0.7\n'+P('IBIII',0x14020007,1,11,3,34)+b'\0\0\0'+P('H',3)+b''.join(P('I',len(t))+t.encode() for t in types)+P('3H3I',0,1,2,*map(len,blocks))+P('III',0,0,0)+b''.join(blocks)+P('Ii',1,0)
def fixture_bsa(path,raw,compressed=False,embedded=False,invert=False):
    folder=b'meshes\0';name=b'rock.nif\0';flags=3|(4 if compressed else 0)|(0x100 if embedded else 0);payload=raw
    if compressed^invert:payload=P('I',len(raw))+zlib.compress(raw)
    if embedded:
        n=b'meshes\\rock.nif';payload=P('B',len(n))+n+payload
    pos=36+16+1+len(folder)+16+len(name)
    path.write_bytes(P('4s8I',b'BSA\0',104,36,flags,1,1,len(folder),len(name),1)+P('QII',0,1,52+len(name))+P('B',len(folder))+folder+P('QII',0,len(payload)|(0x40000000 if invert else 0),pos)+name+payload)

class MeshTests(unittest.TestCase):
    def test_shapes_and_transforms(self):
        for strips in (False,True):
            m=parse_nif(fixture_nif(strips));self.assertEqual(len(m.faces),2);self.assertEqual(m.vertices[0],(16,28,40));self.assertEqual(m.vertices[1],(16,228,40));self.assertEqual(m.vertices[2],(-184,28,40))
    def test_character_only_helper_filter(self):
        from meshes import character_gore_name
        from meshes import character_gore_texture, Reader
        for name in ('GoreCap01','Neck Cap','DismembermentCap','Gore','Severed Arm','Torso Stump'):
            self.assertTrue(character_gore_name(name),name)
        for name in ('HairCap','UpperBody','Base Skin','Cap','Head Cap'):
            self.assertFalse(character_gore_name(name),name)
        self.assertTrue(character_gore_texture('textures/armor/torso_gorecap.dds'))
        self.assertTrue(character_gore_texture('textures/body/blood_neck.dds'))
        self.assertFalse(character_gore_texture('textures/characters/haircap.dds'))
        # Use a named gore child plus an ordinary root shape sharing geometry.
        raw=fixture_nif();r=Reader(raw);r.skip(raw.index(b'\n')+1);r.get('IBIII');[r.skip(r.get('B')) for _ in range(3)];types=[r.string() for _ in range(r.get('H'))];ids=[r.get('H') for _ in range(3)];sizes=[r.get('I') for _ in range(3)];r.skip(12);blocks=[r.take(n) for n in sizes]
        shape=bytearray(blocks[1]);struct.pack_into('<i',shape,0,0);normal=bytearray(blocks[1]);blocks=[blocks[0],bytes(shape),blocks[2],bytes(normal)];name=b'GoreCap01';data=b'Gamebryo File Format, Version 20.2.0.7\n'+P('IBIII',0x14020007,1,11,4,34)+b'\0\0\0'+P('H',3)+b''.join(P('I',len(t))+t for t in types)+P('4H4I',0,1,2,1,*map(len,blocks))+P('III',1,len(name),len(name))+name+P('I',0)+b''.join(blocks)+P('I2i',2,0,3)
        full=parse_nif(data);clean=parse_nif(data,character_preview=True);self.assertEqual(len(full.faces),4);self.assertEqual(len(clean.faces),2);self.assertIn('GoreCap01',clean.preview_notes[0]);self.assertEqual(len(parse_nif(data).faces),4)

        # Texture-name gore detection is validated separately above because the
        # tiny synthetic fixture here does not model the full game property layout.
    def test_invalid_files(self):
        for data in (b'invalid',fixture_nif()[:-12]):
            with self.assertRaises(ValueError):parse_nif(data)
    def test_archive_variants_and_loose_override(self):
        with TemporaryDirectory() as t:
            root=Path(t);path=root/'Fallout - Meshes.bsa';raw=fixture_nif()
            for compressed in (False,True):
                for embedded in (False,True):
                    for invert in (False,True):
                        fixture_bsa(path,raw,compressed,embedded,invert);self.assertEqual(BSA(path).read('meshes/rock.nif'),raw);self.assertEqual(len(MeshLibrary(root).load('ROCK.NIF').faces),2)
            (root/'Meshes').mkdir();(root/'Meshes'/'Rock.NIF').write_bytes(fixture_nif(True));self.assertEqual(MeshLibrary(root).load('rock.nif').faces,[(0,1,2),(2,1,3)])
    def test_world_transform(self):
        m=parse_nif(fixture_nif());o=dict(x=100,y=200,angle=90,scale=2);p=world_vertices(m,o,512)[0];self.assertAlmostEqual(p[0],156);self.assertAlmostEqual(p[1],168);self.assertAlmostEqual(p[2],592);self.assertEqual(axis_delta((2,0),10,5),5)
    def test_gui_mesh_and_gizmo(self):
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown);fixture_bsa(f.root/'Fallout - Meshes.bsa',fixture_nif(),True,True)
        app=App(f.root/'settings.json');self.addCleanup(app.destroy);errors=[];app.report_callback_exception=lambda *e:errors.append(e);app.game_master=f.m;self.assertTrue(app.new_named_project('Mesh test',f.root));self.assertTrue(app.locations.create_exterior('Mesh test exterior','MeshTestExterior',1,42,0));app.update();self.assertTrue(app.canvas.winfo_ismapped());app.query.set('TestRock');app.assets.selection_set(0);app.asset_selected()
        until=time.monotonic()+4
        while app.preview.mesh is None and time.monotonic()<until:app.update();time.sleep(.02)
        self.assertIsNotNone(app.preview.mesh);self.assertTrue(app.preview_canvas.find_all())
        app.world.objects.append(dict(slot=0,base=0x101,x=2048,y=2048,angle=0,scale=1,offset=0));app.selected=0;app.refresh_objects();app.focus_object();app.tool.set('Move');app.redraw();self.assertTrue(any(i==1 for _,_,i in app.view.gpu_scene) if app.view.gpu_scene is not None else len(app.canvas.find_withtag('obj:0'))>1)
        def event(x,y):return SimpleNamespace(x=x,y=y)
        for key in ('X','Y','Z'):
            a,b,v,_=app.view.handles[key];old=dict(app.world.objects[0]);app.click(event(*b));self.assertEqual(app.transform_drag[0],key);app.drag(event(b[0]+v[0]*10,b[1]+v[1]*10));app.end_stroke();o=app.world.objects[0];k={'X':'x','Y':'y','Z':'offset'}[key];self.assertAlmostEqual(o[k]-old[k],10,places=4)
        app.tool.set('Rotate');o=app.world.objects[0];p=app.view.camera.project(o['x'],o['y'],app.world.height(o['x'],o['y'])+o['offset']);app.click(event(p[0]+30,p[1]));app.drag(event(p[0]+60,p[1]));app.end_stroke();self.assertAlmostEqual(o['angle'],21)
        app.tool.set('Scale');app.click(event(p[0]+30,p[1]));app.drag(event(p[0]+60,p[1]));app.end_stroke();self.assertGreater(o['scale'],1)
        out=f.root/'new.esp';export(app.world,f.m,out);r=next(r for r in walk(out.read_bytes()) if r.typ=='REFR' and r.fields()['NAME']==P('I',0x101));self.assertAlmostEqual(struct.unpack('<6f',r.fields()['DATA'])[2],522);self.assertAlmostEqual(struct.unpack('<6f',r.fields()['DATA'])[5],math.radians(21),places=5);self.assertEqual(errors,[])
