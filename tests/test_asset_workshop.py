import unittest, zipfile
from unittest.mock import patch
from PIL import Image
from asset_workshop import ModelCopy,Variant,dds_bytes
from meshes import MeshLibrary,parse_nif,model_path
from records import Index
from core import walk,string
from test_gpu import textured_nif
import test_core

class WorkshopTests(unittest.TestCase):
    def setUp(self):
        self.f=test_core.Tests();self.f.setUp();self.addCleanup(self.f.tearDown);self.root=self.f.root
        (self.root/'meshes').mkdir();(self.root/'textures').mkdir();self.original=self.root/'meshes'/'rock.nif';self.original.write_bytes(textured_nif());self.src=self.root/'textures'/'rock.dds';Image.new('RGBA',(8,8),'red').save(self.src);self.replacement=self.root/'replacement.dds';Image.new('RGBA',(8,8),'blue').save(self.replacement)
        self.idx=Index([self.f.m.path]);self.row=self.idx.by_key['falloutnv.esm',0x101];self.lib=MeshLibrary(self.root)
    def test_copy_and_block_sizes(self):
        raw=self.original.read_bytes();model=ModelCopy(raw);self.assertEqual(model.build({}),raw);self.assertEqual(list(model.slots()),[((3,0),'textures\\rock.dds')]);new=model.build({(3,0):'textures/nvfmt_variants/much_longer/path.dds'});m=parse_nif(new);before=parse_nif(raw);self.assertEqual(m.vertices,before.vertices);self.assertEqual(m.faces,before.faces);self.assertEqual(m.uvs,before.uvs);self.assertEqual(m.parts[0][2],'textures/nvfmt_variants/much_longer/path.dds');self.assertEqual(model.tail,ModelCopy(new).tail)
    def test_preview_and_export(self):
        variant=Variant(self.idx,self.row,self.lib);replacement=dds_bytes(self.replacement);variant.replace((3,0),replacement);mesh=variant.preview();self.assertEqual(mesh.textures[mesh.parts[0][2]],replacement)
        p=self.root/'variant.zip';master=self.f.m.path.read_bytes();raw=self.original.read_bytes();src=self.src.read_bytes();name,masters=variant.export('NVFMT_BlueRock','BlueRock',p);self.assertEqual(tuple(masters),('falloutnv.esm',))
        with zipfile.ZipFile(p) as z:
            self.assertIsNone(z.testzip());rec=list(walk(z.read(name)))[1];self.assertEqual(rec.typ,'STAT');self.assertNotEqual(rec.id,self.row.id);self.assertEqual(string(rec.fields()['EDID']),'NVFMT_BlueRock');nifpath=model_path(string(rec.fields()['MODL']));copied=parse_nif(z.read(nifpath));self.assertEqual(z.read(copied.parts[0][2]),replacement);self.assertEqual(len(z.namelist()),3)
        self.assertEqual(self.f.m.path.read_bytes(),master);self.assertEqual(self.original.read_bytes(),raw);self.assertEqual(self.src.read_bytes(),src)
        second=self.root/'second.zip';variant.export('NVFMT_BlueRock2','BlueRock2',second)
        with zipfile.ZipFile(second) as z:self.assertNotIn(nifpath,z.namelist())
    def test_bad_inputs(self):
        with self.assertRaises(ValueError):ModelCopy(b'not a NIF')
        with self.assertRaises(ValueError):ModelCopy(self.original.read_bytes()).build({(3,0):'../bad.dds'})
        with self.assertRaises(ValueError):dds_bytes(self.original)
        v=Variant(self.idx,self.row,self.lib)
        with self.assertRaises(ValueError):v.export('bad id','BlueRock',self.root/'bad.zip')
        self.assertFalse((self.root/'bad.zip').exists())
    def test_ui(self):
        from app import App
        from ftt.records.record_ui import RecordStudio
        from asset_workshop_ui import AssetWorkshop
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        try:
            a.game_master=self.f.m;a.sync();studio=RecordStudio(a,autoload=False);studio.index=self.idx;studio.selected=self.row;win=studio.asset_workshop();a.update();self.assertIsInstance(win,AssetWorkshop);self.assertIsNotNone(win.preview.mesh);self.assertIsNotNone(win.photo);win.variant.replace((3,0),dds_bytes(self.replacement));win.refresh();a.update();self.assertIn('Replaced',win.tree.item('0','values')[1]);win.reset();self.assertFalse(win.variant.replacements);win.destroy();studio.close()
        finally:a.destroy()
