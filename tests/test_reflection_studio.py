import io, tempfile, unittest, zipfile, time
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import numpy as np
from PIL import Image
import asset_materials as am
from ftt.materials import reflection_tools as rt
from ftt.materials.pbr_materials import encode, stem, merge_assets, inspect_dds
from ftt.materials.material_brush import Brush, Preview, read
from ftt.materials.polygon_selection import PolygonSelection
from test_asset_materials import PATH, color
from test_material_brush import material

class ReflectionTests(unittest.TestCase):
    def test_reflection_presets_do_not_change_unselected_channels(self):
        source=color((180,40,25,255));entry=am.blank(PATH);entry['maps']={'orm':am.encoded(encode(Image.new('RGB',(32,32),(112,130,80)),'orm')),'height':material()['maps']['height'],'normal':material()['maps']['normal']}
        b=Brush(entry,source);original=np.asarray(b.base['orm']).copy()
        area=PolygonSelection([(.0,.0),(.5,.0),(.5,1.),(.0,1.)]);mask=area.mask(b.size)
        for name,(rough,metal,channels) in rt.PRESETS.items():
            brush=rt.preset(name);b.select(brush);b.settings(channels,1,0)
            out=b.composite_pass(mask);self.assertEqual(set(out),{'orm'})
            pixels=np.asarray(out['orm']);np.testing.assert_array_equal(pixels[:,:,0],original[:,:,0]);np.testing.assert_array_equal(pixels[np.asarray(mask)==0],original[np.asarray(mask)==0])
            if 'Roughness' not in channels:np.testing.assert_array_equal(pixels[:,:,1],original[:,:,1])
            if 'Metallic' not in channels:np.testing.assert_array_equal(pixels[:,:,2],original[:,:,2])
            if 'Roughness' in channels:self.assertAlmostEqual(int(pixels[4,4,1]),rough*255,delta=5)
            if 'Metallic' in channels:self.assertAlmostEqual(int(pixels[4,4,2]),metal*255,delta=5)
        b.select(rt.preset('Polished metal'));b.settings(('Roughness','Metallic'),1,0)
        e=b.bake(mask,'Polished metal');self.assertNotIn('albedo',e);self.assertEqual(entry['maps']['normal'],e['maps']['normal']);self.assertEqual(entry['maps']['height'],e['maps']['height']);self.assertEqual(Brush.restore(e['paint_layers']).layers,e['paint_layers']['layers'])
    def test_pack_member_priority_and_scalars(self):
        from texture_packs import import_pack,catalog
        from meshes import MeshLibrary
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);lib=root/'packs';data=root/'Data';data.mkdir();key=stem(PATH)
            # Simulate split PBR/Parallax packs; no dataset content redistributed.
            orm=encode(Image.new('RGB',(16,16),(255,100,200)),'orm');height=encode(Image.new('RGB',(16,16),(123,123,123)),'height')
            p=root/'PBR.zip';q=root/'Parallax.zip'
            with zipfile.ZipFile(p,'w') as z:z.writestr(key+'_orm.dds',orm);z.writestr(key+'.toml','metal_gain=7\nreflectance=.35'.replace('=.',' = 0.'))
            with zipfile.ZipFile(q,'w') as z:z.writestr(key+'_p.dds',height);z.writestr(key+'.toml','metal_gain=7\nreflectance=0.35\nparallax_depth=0.012\n')
            ids=[import_pack(p,lib),import_pack(q,lib)];l=MeshLibrary(data,texture_sources=catalog(ids,lib));e=rt.pack_entry(l,PATH)
            self.assertEqual(e['maps'],{'orm':am.encoded(orm),'height':am.encoded(height)});self.assertEqual(e['scalars'],{'metal_gain':7,'reflectance':.35,'parallax_depth':.012})
            self.assertIn(PATH.removeprefix('textures/').removesuffix('.dds'),rt.pack_diffuses(l.texture_sources))
            changed=rt.apply_scalars(e,{**rt.scalar_values(e),'metal_gain':2});self.assertEqual(changed['maps'],e['maps']);self.assertEqual(rt.pack_entry(l,PATH,changed)['scalars']['metal_gain'],2)
            self.assertEqual(l.read_asset(key+'_orm.dds'),orm);self.assertIn('metal_gain=7',l.read_asset(key+'.toml').decode())
            files={};merge_assets(SimpleNamespace(pbr_materials={key:changed}),files);self.assertEqual(files[key+'_orm.dds'],orm);self.assertIn(b'metal_gain = 2.0',files[key+'.toml']);self.assertNotIn(PATH,files)
    def test_reflection_shader_and_comparison(self):
        from native_gl import Renderer,LiveTexture
        from meshes import parse_nif
        from test_gpu import textured_nif
        from viewport import Camera
        try:r=Renderer()
        except Exception as exc:self.skipTest(str(exc))
        self.addCleanup(r.close);raw=color((170,100,60,255));mesh=parse_nif(textured_nif());mesh.textures[PATH]=raw
        b=Brush(am.blank(PATH),raw);b.select(rt.preset('Polished metal'));b.settings(('Metallic','Roughness'),1,0);p=Preview(mesh,PATH,b);mask=LiveTexture(Image.new('RGBA',(32,32),(255,255,255,255)));p.configure(PATH,mask)
        cam=Camera(width=180,height=180,extent=200,exaggeration=1,pitch=85,yaw=0)
        def render(view,light=1):
            mesh.reflection_preview={'diagnostic':view,'lighting':light};r.begin(cam);r.draw(mesh);self.assertIsNone(mesh.asset_pbr_error);return r.image(180,180)
        self.assertNotEqual(render(3),render(4));self.assertNotEqual(render(0,1),render(0,5));self.assertNotEqual(render(1),render(2))
        self.assertNotEqual(render(7),render(0));
        mesh.reflection_preview={'diagnostic':2,'lighting':1,'point_position':(0,0,150),'point_extent':200,'point_power':1.5};r.begin(cam);r.draw(mesh);first=r.image(180,180);self.assertIsNone(mesh.asset_pbr_error);mesh.reflection_preview['point_position']=(150,0,150);r.begin(cam);r.draw(mesh);self.assertNotEqual(first,r.image(180,180));
        before=render(4);p.before_pass=True;p.configure(PATH,mask);self.assertNotEqual(render(4),before);p.before_pass=False;p.configure(PATH,mask);self.assertEqual(render(4),before)
    def test_ui_builtin_mask_scalar_save_and_reopen(self):
        from test_asset_workshop import WorkshopTests
        from app import App
        from ftt.records.record_ui import RecordStudio
        f=WorkshopTests();f.setUp();self.addCleanup(f.doCleanups);f.src.write_bytes(color((200,30,20,255)))
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        try:
            a.game_master=f.f.m;a.sync();s=RecordStudio(a,autoload=False);s.index=f.idx;s.selected=f.row;w=s.asset_workshop();a.update();p=w.open_material_brush();self.assertIsNotNone(p);a.update()
            # Layout stays usable at a small window size; hide tools without moving camera or losing the footer.
            p.geometry('1000x650');a.update();self.assertTrue(p.apply_btn.winfo_viewable());self.assertGreater(p.canvas.winfo_height(),350);self.assertGreater(p.uv_canvas.winfo_height(),350)
            self.assertLessEqual(p.apply_btn.winfo_rooty()+p.apply_btn.winfo_height(),p.winfo_rooty()+p.winfo_height());w0=p.canvas.winfo_width()+p.uv_canvas.winfo_width();p.toggle_paint_tools();a.update();self.assertGreater(p.canvas.winfo_width()+p.uv_canvas.winfo_width(),w0);self.assertTrue(p.apply_btn.winfo_viewable());p.toggle_paint_tools();a.update()
            p.toggle_paint_fullscreen();self.assertTrue(p.paint_fullscreen);p.exit_paint_fullscreen();self.assertFalse(p.paint_fullscreen);a.update()
            for i in range(len(p.paint_tabs.tabs())):
                p.paint_tabs.select(i);a.update();self.assertTrue(p.paint_tabs.nametowidget(p.paint_tabs.tabs()[i]).winfo_viewable());self.assertTrue(p.apply_btn.winfo_viewable())
            # No personal library: built-ins still usable.
            p.reflection_preset.set('Polished metal');p.choose_reflection_preset();self.assertEqual(p.brush.channels,{'Roughness','Metallic'})
            p.polygon_points=[(.1,.1),(.6,.1),(.6,.6),(.1,.6)];p.finish_polygon();a.update();original=p.polygon
            p.reflection_environment.set('Night');p.reflection_view.set('Metallic');p.update_reflection_view();self.assertIs(p.polygon,original);self.assertEqual(p.mesh.reflection_preview['lighting'],5);self.assertEqual(p.mesh.reflection_preview['diagnostic'],4);self.assertGreater(p.mesh.reflection_preview['point_power'],0)
            p.opacity.set(100);p.fill_selected();a.update();self.assertTrue(p.doc.image.getchannel('R').getbbox())
            p.reflection_fields['metal_gain'].set(3.5);p.update_reflection_scalars();p.apply()
            deadline=time.monotonic()+10
            while p.job and time.monotonic()<deadline:a.update();time.sleep(.02)
            first=a.world.pbr_materials[stem(PATH)];self.assertEqual(first['scalars']['metal_gain'],3.5);self.assertEqual(set(first['maps']),{'orm'});self.assertNotIn('albedo',first)
            p.reflection_fields['reflectance'].set(.2);p.update_reflection_scalars();p.apply();deadline=time.monotonic()+10
            while p.job and time.monotonic()<deadline:a.update();time.sleep(.02)
            second=a.world.pbr_materials[stem(PATH)];self.assertEqual(second['scalars']['reflectance'],.2);self.assertEqual(first['maps'],second['maps']);self.assertEqual(first['paint_layers'],second['paint_layers']);p.destroy();a.update();p=w.open_material_brush();a.update();self.assertEqual(p.reflection_fields['metal_gain'].get(),3.5);self.assertEqual(p.reflection_fields['reflectance'].get(),.2);p.destroy();w.destroy();s.close();a.update()
        finally:a.destroy()
