import io, tempfile, time, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from PIL import Image
import numpy as np
import asset_materials as am
from ftt.materials.material_brush import Brush, Preview, sample, read, CHANNELS
from ftt.materials.pbr_materials import encode, stem, inspect_dds
from ftt.materials.texture_import import encode_dds
from test_asset_materials import PATH, color

def material():
    return {'diffuse':'textures/library/example.dds','albedo':am.encoded(color((40,180,80,255))), 'maps':{k:am.encoded(encode(Image.new('RGBA',(32,32),v),k)) for k,v in [('orm',(255,30,240,255)),('normal',(200,128,233,255)),('height',(210,210,210,255))]},'scalars':{'reflectance':.9}}

class MaterialBrushTests(unittest.TestCase):
    def test_paint_bake_project_payload_and_unpainted_regions(self):
        import test_core
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        source=color((200,30,20,255));entry=am.blank(PATH);m=material();b=Brush(entry,source);b.select(m)
        mask=Image.new('L',(32,32));mask.paste(255,(0,0,16,32));e=b.bake(mask)
        self.assertEqual(entry,am.blank(PATH));self.assertEqual(e['diffuse'],PATH);self.assertEqual(e['scalars'],__import__('ftt.materials.pbr_materials', fromlist=["*"]).NEW_SCALARS);self.assertEqual(set(e['maps']),{'orm','normal','height'})
        a=read(am.decoded(e['albedo']));self.assertGreater(a.getpixel((4,4))[1],150);self.assertGreater(a.getpixel((25,4))[0],180)
        o=read(am.decoded(e['maps']['orm']));self.assertGreater(o.getpixel((4,4))[2],200);self.assertLess(o.getpixel((25,4))[2],20)
        from core import World,export_archive
        w=World(size=1,pbr_materials={stem(PATH):e});p=f.root/'brush.ftt';w.save(p);self.assertEqual(World.load(p).pbr_materials,w.pbr_materials)
        z=f.root/'brush.zip';export_archive(w,f.m,z)
        with zipfile.ZipFile(z) as a:
            self.assertIn(PATH,a.namelist());self.assertIn(stem(PATH)+'_orm.dds',a.namelist());self.assertFalse(any('library/example' in n for n in a.namelist()))
    def test_selective_channels_and_empty(self):
        b=Brush(am.blank(PATH),color((200,30,20,255)));b.select(material());b.settings(['Roughness'],2,90)
        e=b.bake(Image.new('L',(32,32),255));self.assertNotIn('albedo',e);self.assertEqual(set(e['maps']),{'orm'});o=read(am.decoded(e['maps']['orm'])).getpixel((5,5));self.assertGreater(o[0],240);self.assertLess(o[1],50);self.assertLess(o[2],12)
        with self.assertRaises(ValueError):b.bake(Image.new('L',(32,32),0))
        b.settings(['Normal'],1,0);e=b.bake(Image.new('L',(32,32),255));self.assertEqual(set(e['maps']),{'normal','orm'})
    def test_switch_preserves_unbaked_channels_and_encodes_once(self):
        b=Brush(am.blank(PATH),color((200,30,20,255)));b.select(material())
        mask=Image.new('L',(32,32));mask.paste(255,(0,0,16,32));second=material();second['albedo']=am.encoded(color((20,40,220,255)))
        with patch('ftt.materials.material_brush.encode_dds',side_effect=AssertionError('early bake')):
            b2=b.next_pass(mask,second)
        b2.settings(['Base Color'],1,0);right=Image.new('L',(32,32));right.paste(255,(16,0,32,32));e=b2.bake(right)
        im=read(am.decoded(e['albedo']));self.assertGreater(im.getpixel((4,4))[1],150);self.assertGreater(im.getpixel((25,4))[2],180)
        self.assertEqual(set(e['maps']),{'orm','normal','height'});self.assertEqual(b.entry,am.blank(PATH))
        self.assertEqual(b2.bake(Image.new('L',(32,32)))['maps'],e['maps'])
        self.assertGreater(read(am.decoded(b2.bake(Image.new('L',(32,32)))['albedo'])).getpixel((4,4))[1],150)
    def test_rotation_and_tiling(self):
        im=Image.new('RGBA',(4,4),(200,128,233,255));n=sample(im,(4,4),(0,0,4,4),1,90,'normal').getpixel((1,1));self.assertGreater(n[1],190);self.assertLess(abs(n[0]-128),3)
        im.paste((0,0,0,255),(0,0,2,4));o=np.asarray(sample(im,(16,16),(0,0,16,16),2,0,'albedo'));np.testing.assert_array_equal(o[:,:8],o[:,8:])
    def test_preview_gpu_and_mask(self):
        from native_gl import Renderer,LiveTexture
        from meshes import parse_nif
        from test_gpu import textured_nif
        from viewport import Camera
        try:r=Renderer()
        except Exception as exc:self.skipTest(str(exc))
        self.addCleanup(r.close);raw=color((200,30,20,255));mesh=parse_nif(textured_nif());mesh.textures[PATH]=raw
        b=Brush(am.blank(PATH),raw);b.select(material());p=Preview(mesh,PATH,b);mask=LiveTexture(Image.new('RGBA',(32,32),(0,0,0,255)));p.configure(PATH,mask)
        cam=Camera(width=180,height=180,extent=200,exaggeration=1,pitch=85,yaw=0);r.begin(cam);r.draw(mesh);first=r.image(180,180);self.assertIsNone(mesh.asset_pbr_error);uploads=r.texture_uploads
        mask.image.paste((255,255,255,255),(0,0,32,32));p.update(mask.image,(0,0,32,32));r.begin(cam);r.draw(mesh);self.assertNotEqual(first,r.image(180,180));self.assertEqual(uploads,r.texture_uploads)
    def test_editor_material_brush(self):
        from test_asset_workshop import WorkshopTests
        from app import App
        from ftt.records.record_ui import RecordStudio
        from pbr_library import Library
        f=WorkshopTests();f.setUp();self.addCleanup(f.doCleanups);f.src.write_bytes(color((200,30,20,255)))
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        try:
            lib=Library(Path(a.preferences_path).parent/'MaterialLibrary');lib.save('Example',material());second=material();second['albedo']=am.encoded(color((20,40,220,255)));lib.save('Second',second);a.game_master=f.f.m;a.sync();s=RecordStudio(a,autoload=False);s.index=f.idx;s.selected=f.row;w=s.asset_workshop();a.update();p=w.open_material_brush();self.assertIsNotNone(p);a.update()
            for name,angles in [('Front',(0,0)),('Back',(180,0)),('Left',(270,0)),('Right',(90,0)),('Top',(0,90)),('Bottom',(0,-90)),('Perspective',(325,38))]:
                p.view_buttons[name].invoke();self.assertEqual((p.view.camera.yaw,p.view.camera.pitch),angles);self.assertIsNone(p.projection)
            self.assertFalse(a.world.pbr_materials);p.view.camera.pitch=85;p.invalidate_projection();a.update();event=SimpleNamespace(x=p.canvas.winfo_width()//2,y=p.canvas.winfo_height()//2);p.press(event);p.release();a.update();self.assertTrue(p.doc.image.getchannel('R').getbbox());self.assertFalse(a.world.pbr_materials);p.material_choice.current(1);p.choose_material();self.assertEqual(p.material_index,1);self.assertFalse(p.doc.image.getchannel('R').getbbox());self.assertTrue(p.brush.committed_roles);self.assertFalse(a.world.pbr_materials)
            p.undo();a.update();self.assertEqual(p.material_index,0);self.assertTrue(p.doc.image.getchannel('R').getbbox());p.material_choice.current(1);p.choose_material();self.assertEqual(p.material_index,1)
            # Exercise the asynchronous UI capture/encode route without requiring a Windows GPU.
            p.mask_view.set(True);p.rebind();yaw=p.view.camera.yaw;rev=p.doc.revision;gif=f.root/'spin.gif'
            class TestCapture:
                count=4
                def __init__(self,*args):pass
                def frame(self,i):return Image.new('RGB',(64,64),(i*60,100,200))
            from ftt.materials.paint_turntable_ui import SpinPreview
            with patch('ftt.materials.paint_turntable_ui.Turntable',TestCapture),patch('ftt.materials.paint_turntable_ui.filedialog.asksaveasfilename',return_value=str(gif)),patch('ftt.materials.paint_turntable.Turntable',TestCapture):
                preview=SpinPreview(p);a.update();self.assertIs(p.job,preview.lock);self.assertFalse(p.binding.mask_view);self.assertTrue(preview.playing)
                preview.toggle();self.assertFalse(preview.playing);preview.step();self.assertIsNotNone(preview.photo)
                preview.axis.set('X');preview.reverse.set(True);preview.seconds.set('2');preview.restart();self.assertEqual(preview.options(),(512,48,'X',True,40));preview.close();a.update()
                self.assertIsNone(p.job);self.assertTrue(p.binding.mask_view);self.assertEqual(p.doc.revision,rev)
                preview=SpinPreview(p);preview.axis.set('Y');preview.count.set('24');preview.seconds.set('6');preview.restart();preview.export();self.assertEqual(p.spin_duration,250);deadline=time.monotonic()+10
                while p.job and time.monotonic()<deadline:a.update();time.sleep(.02)
            self.assertIsNone(p.job);self.assertTrue(p.binding.mask_view);self.assertEqual(p.view.camera.yaw,yaw);self.assertEqual(p.doc.revision,rev);self.assertFalse(a.world.pbr_materials)
            with Image.open(gif) as im:self.assertEqual(im.n_frames,4);self.assertEqual(im.info['duration'],250)
            p.mask_view.set(False);p.rebind();p.apply();deadline=time.monotonic()+15
            while p.job and time.monotonic()<deadline:a.update();time.sleep(.02)
            self.assertIn(stem(PATH),a.world.pbr_materials);self.assertFalse(p.doc.image.getchannel('R').getbbox());self.assertEqual(set(a.world.pbr_materials[stem(PATH)]['maps']),{'normal','orm','height'})
            first=a.world.pbr_materials[stem(PATH)];p.material_choice.current(1);p.choose_material();self.assertEqual(p.material_index,1)
            for c,var in p.channel_vars.items():var.set(c=='Base Color')
            p.update_settings();p.press(event);p.release();a.update();self.assertTrue(p.doc.image.getchannel('R').getbbox());p.undo();a.update();self.assertFalse(p.doc.image.getchannel('R').getbbox());p.redo();a.update();self.assertTrue(p.doc.image.getchannel('R').getbbox());p.apply();deadline=time.monotonic()+15
            while p.job and time.monotonic()<deadline:a.update();time.sleep(.02)
            second=a.world.pbr_materials[stem(PATH)];self.assertEqual(first['maps'],second['maps']);self.assertNotEqual(first['albedo'],second['albedo']);self.assertEqual(len(lib.list()[0]),2);p.destroy();w.destroy();s.close();a.update()
        finally:a.destroy()
