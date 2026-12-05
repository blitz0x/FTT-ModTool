import io, unittest, tempfile, zipfile, time
from pathlib import Path
from PIL import Image
import numpy as np
from unittest.mock import patch
import asset_materials as am
from ftt.materials.pbr_materials import stem,pack_orm,inspect_dds,validate_entry
from ftt.materials.texture_import import encode_dds
from meshes import parse_nif
from test_gpu import textured_nif
from core import World,export_archive
from test_face_paint import fixture
from ftt.characters.face_paint import Projection,PaintDocument

PATH='textures/rock.dds'
def color(rgb):return encode_dds(Image.new('RGBA',(32,32),rgb))
def channel(raw,role):
    with Image.open(io.BytesIO(raw)) as im:return im.convert('RGB').getchannel(role).getpixel((12,12))

class AssetTests(unittest.TestCase):
    def test_color_only_project_payload(self):
        import test_core
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        raw=color((200,20,40,255));e=am.paint_result(am.blank(PATH),'Base Color',raw);w=World(size=1,pbr_materials={stem(PATH):e});w.validate();p=f.root/'asset.ftt';w.save(p);self.assertEqual(World.load(p).pbr_materials,w.pbr_materials)
        from storage_stats import measure
        self.assertEqual(dict(measure(p).categories)['PBR materials'],len(raw))
        z=f.root/'asset.zip';export_archive(w,f.m,z)
        with zipfile.ZipFile(z) as a:self.assertEqual(a.read(PATH),raw);self.assertFalse(any(n.startswith('textures/pbr/') for n in a.namelist()))
    def test_channel_paint_and_assignment(self):
        raw=color((205,35,20,255));e=am.paint_result(am.blank(PATH),'Base Color',raw)
        material={'diffuse':'textures/mat.dds','maps':{'orm':am.encoded(pack_orm(256,[None]*3,[1,.4,.8]))},'scalars':{},'albedo':am.encoded(color((20,50,80,255)))}
        a=am.assign(e,material,PATH,False);self.assertEqual(a['albedo'],e['albedo']);self.assertEqual(am.assign(e,material,PATH,True)['albedo'],material['albedo'])
        inp=am.paint_input(a,raw,'Roughness');self.assertGreater(channel(inp,'R'),85);self.assertLess(channel(inp,'R'),120)
        before=am.decoded(a['maps']['orm']);gray=encode_dds(Image.new('RGBA',(256,256),(12,12,12,255)));b=am.paint_result(a,'Roughness',gray);after=am.decoded(b['maps']['orm']);self.assertEqual(inspect_dds(after,'orm')[:2],(256,256));self.assertLess(channel(after,'G'),30)
        for c in 'RB':self.assertLess(abs(channel(before,c)-channel(after,c)),12)
        h=am.paint_result(b,'Height',gray);self.assertEqual(h['maps']['orm'],b['maps']['orm']);self.assertEqual(inspect_dds(am.decoded(h['maps']['height']),'height')[:2],(256,256));self.assertNotIn('height',b['maps'])
    def test_tiled_projection(self):
        m,c=fixture();m.uvs=[(u*2+1,v*2-1) for u,v in m.uvs];raw=color((40,40,40,255));m,ids=am.paint_geometry(m,'head',raw);p=Projection(m,c,ids);uv=p.hit_uv(160,160);self.assertTrue(all(0<=v<1 for v in uv));d=PaintDocument(Image.new('RGBA',(256,256),(40,40,40,255)));self.assertTrue(d.dab(p.coverage(160,160,24,.8,d.image.size),(220,40,40),1));d.finish();self.assertGreater(np.asarray(d.image)[:,:,0].max(),200)
    def test_actual_mesh_shader_and_state(self):
        from native_gl import Renderer
        from viewport import Camera
        try:r=Renderer()
        except Exception as exc:self.skipTest(str(exc))
        self.addCleanup(r.close);m=parse_nif(textured_nif());raw=color((170,110,60,255));m.textures[PATH]=raw;c=Camera(width=180,height=180,extent=200,exaggeration=1,pitch=85,yaw=0)
        r.begin(c);r.draw(m);plain=r.image(c.width,c.height)
        entry=am.paint_result(am.blank(PATH),'Base Color',raw);entry['maps']={'orm':am.encoded(pack_orm(256,[None]*3,[1,.1,1]))};am.overlay(m,{stem(PATH):entry});r.begin(c);r.draw(m);metal=r.image(c.width,c.height);self.assertIsNone(m.asset_pbr_error);self.assertNotEqual(plain,metal);uploads=r.texture_uploads;r.begin(c);r.draw(m);self.assertEqual(r.texture_uploads,uploads)
        m.asset_pbr={};r.begin(c);r.draw(m);self.assertEqual(r.image(c.width,c.height),plain)
    def test_editor_project_paint_and_reopen(self):
        from test_asset_workshop import WorkshopTests
        from app import App
        from ftt.records.record_ui import RecordStudio
        from types import SimpleNamespace
        f=WorkshopTests();f.setUp();self.addCleanup(f.doCleanups);f.src.write_bytes(encode_dds(Image.new('RGBA',(128,128),(210,30,20,255))))
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        try:
            a.game_master=f.f.m;a.sync();s=RecordStudio(a,autoload=False);s.index=f.idx;s.selected=f.row;w=s.asset_workshop();a.update();self.assertEqual(w.title(),'Asset Studio');p=w.paint(True);self.assertIsNotNone(p);a.update();self.assertEqual(p.title(),'Texture Paint Studio');self.assertEqual(p.shading.get(),'Material Preview');p.view.camera.pitch=85;p.invalidate_projection();a.update();event=SimpleNamespace(x=p.canvas.winfo_width()//2,y=p.canvas.winfo_height()//2);p.press(event);p.release();a.update();self.assertFalse(p.apply_btn.instate(['disabled']));p.apply();deadline=time.monotonic()+12
            while p.job and time.monotonic()<deadline:a.update();time.sleep(.02)
            self.assertIn(stem(PATH),a.world.pbr_materials);self.assertEqual(a.world.pbr_materials[stem(PATH)]['asset_source'],[f.row.source,f.row.id]);a.workflows.home_explorer.refresh();self.assertTrue(a.workflows.home_explorer.tree.exists('material:'+stem(PATH)));self.assertNotEqual(am.decoded(a.world.pbr_materials[stem(PATH)]['albedo']),f.src.read_bytes());self.assertEqual(w.project_source,a.world.pbr_materials);p.destroy();from world_asset_edit import open_saved_texture
            with patch.object(a.record_index_service,'request') as request:
                from concurrent.futures import Future
                future=Future();future.set_result(f.idx);request.return_value=future;reopened=open_saved_texture(a,a.world.pbr_materials[stem(PATH)]);self.assertIsNotNone(reopened);self.assertEqual(reopened.selected_target(),PATH);reopened.destroy()
            w.paint_role.set('Roughness');p=w.paint(True);self.assertIsNotNone(p);a.update();self.assertEqual(p.mesh.asset_pbr_live[0][0],2);p.shading.set('Paint Channel');p.change_shading();self.assertFalse(p.mesh.asset_pbr_live);p.shading.set('Material Preview');p.change_shading();self.assertEqual(p.mesh.asset_pbr_live[0][0],2);p.set_brush_value(0);self.assertEqual(p.color,'#000000');p.opacity.set(100);p.view.camera.pitch=85;p.invalidate_projection();a.update();p.press(SimpleNamespace(x=p.canvas.winfo_width()//2,y=p.canvas.winfo_height()//2));p.release();a.update();p.apply();deadline=time.monotonic()+12
            while p.job and time.monotonic()<deadline:a.update();time.sleep(.02)
            entry=a.world.pbr_materials[stem(PATH)];self.assertIn('orm',entry['maps']);self.assertEqual(inspect_dds(am.decoded(entry['maps']['orm']),'orm')[:2],(128,128));self.assertEqual(entry['albedo'],am.encoded(w.current_texture(w.selected())));p.destroy();w.destroy();s.close();a.update()
        finally:a.destroy()

    def test_live_composited_paint_shader(self):
        from native_gl import Renderer,LiveTexture
        from viewport import Camera
        try:r=Renderer()
        except Exception as exc:self.skipTest(str(exc))
        self.addCleanup(r.close)
        raw=color((170,110,60,255));entry=am.blank(PATH)
        entry['maps']={'orm':am.encoded(pack_orm(256,[None]*3,[1,.45,0]))}
        for role in ('Base Color','Ambient Occlusion','Roughness','Metallic','Height'):
            with self.subTest(role=role):
                m=parse_nif(textured_nif());source=raw
                if role=='Height':
                    pixels=np.zeros((64,64,4),dtype=np.uint8);pixels[:,:,:3]=np.where(np.indices((64,64))[1][:,:,None]%8<4,220,30);pixels[:,:,3]=255;source=encode_dds(Image.fromarray(pixels));entry['scalars']={'parallax_depth':.08}
                m.textures[PATH]=source;am.overlay(m,{stem(PATH):entry})
                inp=am.paint_input(entry,source,role);m,ids=am.paint_geometry(m,PATH,inp);binding=am.PaintPreview(m,PATH,entry,source,role)
                key='live/'+role;m.parts=[(a,n,key if p==PATH else p) for a,n,p in m.parts];m.textures[key]=inp
                live=LiveTexture(Image.new('RGBA',(32,32),(0,0,0,255)));binding.bind(key,live,True)
                c=Camera(width=180,height=180,extent=200,exaggeration=1,pitch=65,yaw=15)
                r.begin(c);r.draw(m);first=r.image(c.width,c.height);self.assertIsNone(m.asset_pbr_error);self.assertIsNone(live.dirty)
                uploads=r.texture_uploads
                live.update(Image.new('RGBA',(32,32),(255,255,255,255)))
                r.begin(c);r.draw(m);second=r.image(c.width,c.height);self.assertIsNone(live.dirty);self.assertEqual(r.texture_uploads,uploads)
                self.assertNotEqual(first,second)
                binding.bind(key,live,False);r.begin(c);r.draw(m);self.assertNotIn(0,m.asset_pbr);self.assertEqual(m.live_textures[key],live)
                binding.bind(key,live,True);r.begin(c);r.draw(m);self.assertEqual(r.image(c.width,c.height),second)
                r.forget_live_texture(key);r.forget_mesh(m)

    def test_paint_preview_preserves_other_slots(self):
        from native_gl import LiveTexture
        from types import SimpleNamespace
        raw=color((170,110,60,255));other='textures/other.dds';original=({},{'reflectance':.7})
        mesh=SimpleNamespace(parts=[(0,1,PATH),(1,1,other)],asset_pbr={1:original},textures={PATH:raw,other:raw})
        entry=am.blank(PATH);preview=am.PaintPreview(mesh,PATH,entry,raw,'Metallic');live=LiveTexture(Image.new('RGBA',(16,16)))
        preview.bind('paint',live,True);self.assertEqual(mesh.asset_pbr[1],original);self.assertEqual(mesh.asset_pbr_live[0],(3,'paint',live));self.assertEqual(mesh.textures['paint'],raw);self.assertNotIn('paint',mesh.live_textures)
        preview.bind('paint',live,False);self.assertEqual(mesh.asset_pbr,{1:original});self.assertEqual(mesh.asset_pbr_live,{});self.assertEqual(mesh.live_textures['paint'],live);self.assertEqual(entry,am.blank(PATH))
