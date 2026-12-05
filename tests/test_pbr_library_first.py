import unittest, tempfile, base64, io
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from ftt.materials.pbr_materials import stem, encode, NEW_SCALARS, merge_assets, inspect_dds
from ftt.materials.texture_import import encode_dds
from ftt.materials.pbr_project_ui import adjust, calibrate
from pbr_library import project_copy
from core import World

class LibraryFirst(unittest.TestCase):
    def test_height_bc4_full_mips(self):
        im=Image.new('RGB',(32,16),(129,129,129));raw=encode(im,'height');self.assertEqual(inspect_dds(raw,'height'),(32,16,'BC4'))
        with Image.open(io.BytesIO(raw)) as decoded:self.assertEqual(decoded.convert('RGB').getpixel((5,5)),(129,129,129))

    def test_height_only_library_and_project(self):
        from app import App
        from pbr_materials_ui import open_studio
        with tempfile.TemporaryDirectory() as d,patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):
            a=App(Path(d)/'settings.json')
            try:
                s=open_studio(a);s.auto_orbit.set(False);s.toggle_spin();self.assertEqual(s.material_tabs.select(),str(s.creator_tab));self.assertEqual(s.library_lists.select(),str(s.library_list));self.assertTrue(s.generate.get());s.material_name.set('Terrain relief');s.output_kind.set('Height only');s.resolution.set('256');s.save_library();self.assertEqual(len(s.library.list()[0]),1);self.assertEqual(a.world.pbr_materials,{})
                _,entry=s.library.get(s.library_key);self.assertEqual(set(entry['maps']),{'height'});path='textures/landscape/test.dds';e=project_copy(entry,path,False);w=World(size=1,pbr_materials={stem(path):e});files={};merge_assets(w,files);self.assertEqual(set(files),{stem(path)+'_p.dds',stem(path)+'.toml'});self.assertFalse('albedo' in e)
                s.diffuse.set(path);s.save();self.assertEqual(set(a.world.pbr_materials[stem(path)]['maps']),{'height'})
            finally:a.destroy()
    def test_adjustment_and_weathered_preservation(self):
        path='textures/vehicle/test.dds';raw=encode_dds(Image.new('RGB',(32,32),(130,70,30)));orm=encode(Image.new('RGB',(32,32),(125,50,200)),'orm');normal=encode(Image.new('RGB',(32,32),(128,128,255)),'normal');height=encode(Image.new('RGB',(32,32),(128,128,128)),'height');entry={'diffuse':path,'maps':{k:base64.b64encode(v).decode() for k,v in dict(orm=orm,normal=normal,height=height).items()},'scalars':{},'albedo':base64.b64encode(raw).decode(),'asset_source':['falloutnv.esm',123]}
        e=adjust(entry,{**NEW_SCALARS,'metal_gain':2});self.assertEqual(e['maps'],entry['maps']);self.assertEqual(entry['scalars'],{});self.assertEqual(e['asset_source'],entry['asset_source']);self.assertEqual(e['albedo'],entry['albedo'])
        with self.assertRaises(ValueError):adjust(entry,{'metal_gain':100})
        c=calibrate(entry,raw,256);self.assertEqual(c['maps']['normal'],entry['maps']['normal']);self.assertEqual(c['maps']['height'],entry['maps']['height']);self.assertEqual(c['albedo'],entry['albedo']);self.assertEqual(c['scalars']['parallax_depth'],0)
        with Image.open(io.BytesIO(base64.b64decode(c['maps']['orm']))) as im:self.assertLess(abs(im.convert('RGB').getpixel((20,20))[0]-125),12)
    def test_asset_adjustment_dialog(self):
        from test_asset_workshop import WorkshopTests
        from app import App
        from ftt.records.record_ui import RecordStudio
        f=WorkshopTests();f.setUp();self.addCleanup(f.doCleanups)
        f.src.write_bytes(encode_dds(Image.new('RGBA',(128,128),(210,30,20,255))))
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        try:
            a.game_master=f.f.m;a.sync();s=RecordStudio(a,autoload=False);s.index=f.idx;s.selected=f.row;w=s.asset_workshop();a.update();d=w.edit_material();self.assertIsNotNone(d);self.assertEqual(d.title(),'Project material');self.assertTrue(d.apply_btn.instate(['disabled']));self.assertFalse(a.world.pbr_materials)
            with patch('ftt.materials.pbr_project_ui.messagebox.askyesno',return_value=True):d.weathered()
            self.assertFalse(d.apply_btn.instate(['disabled']));self.assertFalse(a.world.pbr_materials);d.apply();key=stem(w.selected_target());entry=a.world.pbr_materials[key];self.assertEqual(entry['scalars']['metal_gain'],1.);self.assertIs(w.project_source,a.world.pbr_materials)
            d=w.edit_material();d.vars['reflectance'].set(.2);d.destroy();self.assertEqual(a.world.pbr_materials[key],entry)
            d=w.edit_material();d.vars['reflectance'].set(.2);d.apply();self.assertEqual(a.world.pbr_materials[key]['scalars']['reflectance'],.2);self.assertEqual(a.world.pbr_materials[key]['maps'],entry['maps']);self.assertFalse(getattr(a,'pbr_window',None))
        finally:a.destroy()
