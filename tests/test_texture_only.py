import unittest,struct
from core import walk,World,Master,export_archive
from ftt.projects.project_characters import capture,restore,key
from ftt.characters.character_workshop import Character
from meshes import MeshLibrary
from ftt.characters.native_facegen import set_values,effective
from test_facegen_color import egt
import test_native_facegen as fixtures
from ftt.characters.facegen_color import neutral_egt
from ftt.characters.character_preview import load_comparison

class TextureOnlyTests(unittest.TestCase):
    def setUp(self):
        f=fixtures.NativeTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f;self.c=f.c
        (f.f.root/'meshes/head.egt').write_bytes(egt())
    def test_isolated_export_and_roundtrip(self):
        c=self.c;f=self.f;set_values(c,{'FGTS':[2.]+[0.]*49});c.texture_only=True
        head=next(r for r in c.resources if r.label.startswith('Head texture'));c.replace_private(head,f.f.raw)
        _,blob,assets=c.build('TintTest');recs=list(walk(blob));npc=next(r for r in recs if r.typ=='NPC_');race=next(r for r in recs if r.typ=='RACE')
        self.assertEqual(npc.fields()['FGTS'],bytes(200));self.assertEqual(npc.fields()['FGGS'],dict(c.parts)['FGGS']);self.assertEqual(npc.fields()['FGGA'],dict(c.parts)['FGGA']);self.assertEqual(struct.unpack('<I',npc.fields()['RNAM'])[0],race.id)
        self.assertEqual(next(v for p,v in assets.items() if p.endswith('.egt')),neutral_egt(egt()));self.assertEqual(next(v for p,v in assets.items() if p.endswith('.nif')),f.f.head);self.assertEqual(next(v for p,v in assets.items() if p.endswith('.dds')),f.f.raw)
        self.assertEqual((f.f.root/'meshes/head.egt').read_bytes(),egt());self.assertEqual(effective(c)['FGTS'][0],2.)
        d=capture(c);self.assertFalse(d['error'],d['error']);w=World(size=1,project_characters={key(c):d});w.validate();fresh=Character(f.idx,c.row,MeshLibrary(f.f.root));restore(fresh,d);self.assertTrue(fresh.texture_only);self.assertEqual(effective(fresh)['FGTS'][0],2.)
        out=f.f.root/'tint_world.zip';export_archive(w,Master(f.f.m.path),out)
        fresh.texture_only=False;_,blob,assets=fresh.build('RestoredTint');npc=next(r for r in walk(blob) if r.typ=='NPC_');self.assertEqual(struct.unpack_from('<f',npc.fields()['FGTS'])[0],2.);self.assertFalse(any(p.endswith('.egt') for p in assets))
    def test_preview_and_bad_egt(self):
        c=self.c;set_values(c,{'FGTS':[2.]+[0.]*49});c.facegen_color_preview=True;c.texture_only=True
        a,b,notes=load_comparison(c);self.assertIsNone(next(p for p in b if p.label=='Head').color_delta);self.assertTrue(any('custom texture mode' in n for n in notes))
        (self.f.f.root/'meshes/head.egt').write_bytes(b'bad');self.assertIn('Unsupported EGT',capture(c)['error'])
    def test_ui_and_save(self):
        from app import App
        from ftt.records.record_ui import RecordStudio
        from ftt.characters.character_workshop_ui import CharacterWorkshop
        from unittest.mock import patch
        import time
        f=self.f
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.f.root/'settings.json')
        try:
            a.world=World(size=1);a.game_master=Master(f.f.m.path);studio=RecordStudio(a,autoload=False);studio.index=f.idx;studio.root=f.f.root;win=CharacterWorkshop(studio,self.c.row)
            def wait():
                until=time.monotonic()+8
                while win.model_future and time.monotonic()<until:a.update();time.sleep(.02)
                self.assertIsNone(win.model_future)
            wait();win.open_face();a.update();win.texture_only_btn.invoke();wait();self.assertTrue(win.character.texture_only);self.assertTrue(win.save_project());__import__("test_character_save").wait_save(win);self.assertTrue(a.world.project_characters[win.project_key]['texture_only']);win.destroy();win=CharacterWorkshop(studio,self.c.row);wait();self.assertTrue(win.texture_only_var.get());win.texture_only_btn.invoke();wait();self.assertFalse(win.character.texture_only);self.assertTrue(win.save_project());__import__("test_character_save").wait_save(win);self.assertNotIn(win.project_key,a.world.project_characters);win.destroy();studio.close()
        finally:a.destroy()
