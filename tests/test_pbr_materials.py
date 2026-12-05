import base64,io,tempfile,unittest,zipfile
from pathlib import Path
from PIL import Image
from ftt.materials.pbr_materials import *
from core import World,export_archive,export
from multiworld import add,switch
from storage_stats import measure
from test_core import Tests
from edit_history import FieldHistory

class PBRTests(unittest.TestCase):
    def setUp(self):
        self.raw=pack_orm(256,[None]*3,[1,.5,0]);self.key=stem('Textures\\Clutter\\Can.DDS');self.entry={'diffuse':'Textures\\Clutter\\Can.DDS','maps':{'orm':base64.b64encode(self.raw).decode()},'scalars':{'roughness_scale':1.25}}
    def test_channels_and_identity(self):
        self.assertEqual(self.key,'textures/pbr/clutter/can');self.assertEqual(stem('textures/clutter/can.tga'),self.key)
        self.assertEqual(inspect_dds(self.raw,'orm'),(256,256,'BC1'))
        with Image.open(io.BytesIO(self.raw)) as im:
            r,g,b=im.convert('RGB').getpixel((0,0));self.assertGreater(r,245);self.assertLess(abs(g-128),6);self.assertLess(b,8)
        for path in ('textures/../foo.dds','textures/pbr/a.dds','textures/interface/a.dds','C:/textures/a.dds','textures/aux.dds'):
            with self.assertRaises(ValueError):stem(path)
        for raw in (self.raw[:-1],self.raw+b'\0'):
            with self.assertRaises(ValueError):inspect_dds(raw,'orm')
        self.assertRaises(ValueError,validate_entry,self.key,{**self.entry,'maps':{}})
    def test_project_and_history(self):
        w=World(size=1);h=FieldHistory.capture(w,0,(),('pbr_materials',));w.pbr_materials={self.key:self.entry};w.validate();self.assertTrue(h.changed(w));redo=h.swap(w);self.assertFalse(w.pbr_materials);redo.swap(w)
        w=add(w,'New','NewWorld',1);self.assertEqual(w.pbr_materials,{self.key:self.entry});w=switch(w,0);self.assertEqual(w.pbr_materials,{self.key:self.entry})
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'p.ftt';w.save(p);self.assertEqual(World.load(p).__dict__,w.__dict__);self.assertEqual(dict(measure(p).categories)['PBR materials'],len(self.raw))
    def test_archive_and_collision(self):
        f=Tests();f.setUp();self.addCleanup(f.tearDown);w=World(size=1,pbr_materials={self.key:self.entry});p=f.root/'p.zip';report=export_archive(w,f.m,p);self.assertEqual(report['pbr_materials'],1)
        with zipfile.ZipFile(p) as z:
            self.assertEqual(z.read(self.key+'_orm.dds'),self.raw);self.assertEqual(z.read(self.key+'.toml'),b'roughness_scale = 1.25\n')
        with self.assertRaisesRegex(ValueError,'PBR projects'):export(w,f.m,f.root/'test.esm')
        with self.assertRaisesRegex(ValueError,'conflict'):merge_assets(w,{self.key+'_orm.dds':b'other'})
        from mo2_resources import asset_name,install,verify_assets
        import json
        stage=f.root/'stage';stage.mkdir();folder=f.root/'mod';plugin='test.esm';(stage/plugin).write_bytes(b'plugin');assets={};merge_assets(w,assets);install(folder,plugin,stage/plugin,assets,{},stage,w.edid);owner=json.loads((folder/'.nvfmt-owner.json').read_text());self.assertEqual(verify_assets(folder,owner),set(assets))
        stage=f.root/'stage2';stage.mkdir();(stage/plugin).write_bytes(b'plugin');install(folder,plugin,stage/plugin,{},owner,stage,w.edid);self.assertFalse((folder/(self.key+'.toml')).exists())
    def test_ui(self):
        from app import App
        from unittest.mock import patch
        from pbr_materials_ui import open_studio
        with tempfile.TemporaryDirectory() as d,patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):
            a=App(Path(d)/'settings.json');self.addCleanup(a.destroy);a.update();studio=open_studio(a);a.update();studio.diffuse.set(self.entry['diffuse']);studio.maps={'orm':self.raw};studio.generate.set(False);studio.save();self.assertIn(self.key,a.world.pbr_materials);self.assertEqual(studio.tree.get_children(),(self.key,));studio.remove();self.assertFalse(a.world.pbr_materials)
