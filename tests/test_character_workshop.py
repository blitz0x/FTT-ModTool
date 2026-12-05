import io,struct,tempfile,unittest,zipfile
from pathlib import Path
from PIL import Image
from core import record,group,node_count,z,P,walk,fields
from records import Index
from ftt.characters.character_workshop import Character
from meshes import MeshLibrary
from ftt.materials.texture_import import import_texture,validate_dds,dimensions

class CharacterTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.path=self.root/'FalloutNV.esm'
        race=record('RACE',0x100,[('EDID',z('Race')),('NAM0',b''),('MNAM',b''),('INDX',P('<I',0)),('ICON',z('characters/male.dds')),('FNAM',b''),('INDX',P('<I',0)),('ICON',z('characters/female.dds')),('NAM1',b''),('MNAM',b''),('INDX',P('<I',3)),('ICON',z('characters/body.dds'))]);eye=record('EYES',0x101,[('EDID',z('Eyes')),('FULL',z('Eyes')),('ICON',z('characters/eyes.dds')),('DATA',b'\1')]);hair=record('HAIR',0x102,[('EDID',z('Hair')),('FULL',z('Hair')),('MODL',z('characters/hair.nif')),('ICON',z('characters/hair.dds')),('DATA',b'\1')]);npc=record('NPC_',0x103,[('EDID',z('NPC')),('FULL',z('Character')),('ACBS',bytes(24)),('RNAM',P('<I',0x100)),('HNAM',P('<I',0x102)),('ENAM',P('<I',0x101)),('FGGS',b'opaque'),('SCRI',P('<I',0x123))]);body=group(0,'RACE',race)+group(0,'EYES',eye)+group(0,'HAIR',hair)+group(0,'NPC_',npc);self.path.write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,node_count(body),0x1000))],1)+body);self.idx=Index([self.path]);self.row=self.idx.winners['falloutnv.esm',0x103];self.c=Character(self.idx,self.row,MeshLibrary(self.root));self.png=self.root/'image.png';Image.new('RGBA',(64,32),'blue').save(self.png);self.raw=import_texture(self.png)
    def test_resolution_and_mips(self):
        self.assertEqual(dimensions(self.raw),(64,32));self.assertEqual(self.raw[84:88],b'DXT5');self.assertEqual(struct.unpack_from('<I',self.raw,28)[0],7);self.assertEqual(validate_dds(self.raw),self.raw)
        with self.assertRaises(ValueError):validate_dds(self.raw[:-1])
    def test_4k_and_8k_preserve(self):
        for size in (4096,8192):
            # valid legacy BC1 with uniform blocks; full top-level size
            b=io.BytesIO();Image.new('RGBA',(4,4),'red').save(b,format='DDS',pixel_format='DXT1');head=bytearray(b.getvalue()[:128]);struct.pack_into('<II',head,12,size,size);struct.pack_into('<I',head,20,size*size//2);raw=bytes(head)+b.getvalue()[128:]*(size*size//16);p=self.root/'hi.dds';p.write_bytes(raw);self.assertEqual(import_texture(p),raw);self.assertEqual(dimensions(raw),(size,size))
    def test_resources_and_export(self):
        paths=[r.path for r in self.c.resources];self.assertIn('textures/characters/male.dds',paths);self.assertNotIn('textures/characters/female.dds',paths);self.assertIn('textures/characters/body.dds',paths)
        for r in self.c.resources:
            if r.editable:self.c.replace(r,self.raw)
        original=self.path.read_bytes();p=self.root/'variant.zip';name=self.c.export('Variant',p)
        with zipfile.ZipFile(p) as a:
            records=list(walk(a.read(name)));npc=next(r for r in records if r.typ=='NPC_');d=npc.fields();old=self.idx.read(self.row).fields();self.assertEqual(npc.id,self.row.id);self.assertEqual({k:v for k,v in d.items() if k not in ('HNAM','ENAM')},{k:v for k,v in old.items() if k not in ('HNAM','ENAM')});self.assertEqual({r.id for r in records if r.typ in ('HAIR','EYES')},{struct.unpack('<I',d[k])[0] for k in ('HNAM','ENAM')});self.assertEqual(len(a.namelist()),3);self.assertTrue(all(a.read(k)==self.raw for k in a.namelist() if k.endswith('.dds')))
            self.assertFalse(any(r.typ=='RACE' for r in records));self.assertEqual(self.path.read_bytes(),original)
        with self.assertRaises(ValueError):self.c.replace(next(r for r in self.c.resources if not r.editable),self.raw)
    def test_shared_separate(self):
        r=next(r for r in self.c.resources if self.c.shared_allowed(r));self.c.replace_shared(r,self.raw);p=self.root/'shared.zip';self.c.export_shared(p)
        with zipfile.ZipFile(p) as z:self.assertEqual(z.namelist(),[r.path]);self.assertEqual(z.read(r.path),self.raw)
        self.assertFalse(self.c.replacements)
        with self.assertRaises(ValueError):self.c.build('OnlyShared')
    def test_high_resolution_preview(self):
        from picker_visual import image_bytes
        b=io.BytesIO();Image.new('RGBA',(4096,4096),'green').save(b,format='DDS',pixel_format='DXT1');raw=b.getvalue();self.assertTrue(image_bytes(raw,240).startswith(b'P6\n240 240\n255\n'))
        r=next(r for r in self.c.resources if r.editable);self.c.replace(r,raw);_,_,assets=self.c.build('HighRes');self.assertIn(raw,assets.values())
    def test_ui(self):
        from unittest.mock import patch
        from app import App
        from ftt.records.record_ui import RecordStudio
        from ftt.characters.character_workshop_ui import CharacterWorkshop
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        try:
            from types import SimpleNamespace
            a.game_master=SimpleNamespace(path=self.path);studio=RecordStudio(a,autoload=False);studio.index=self.idx;studio.root=self.root;studio.selected=self.row;win=studio.asset_workshop();a.update();self.assertIsInstance(win,CharacterWorkshop);self.assertTrue(win.tree.get_children());win.destroy();studio.close()
        finally:a.destroy()
