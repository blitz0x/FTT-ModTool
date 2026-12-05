import io,struct,unittest
from PIL import Image
from ftt.characters.facegen_color import decode_modes,apply_delta
from ftt.characters.native_facegen import color_baseline,set_values,effective,geometry_changed,restore,changed
from test_facegen_preview import coeff_parts
from ftt.characters.character_preview import load_comparison,combine
from core import walk
import test_native_facegen as native_fixtures
import test_character_preview as preview_fixtures


def egt():
    pixels=6
    return b'FREGT003'+struct.pack('<5I',2,3,50,0,7)+bytes(36)+(struct.pack('<f',.5)+bytes([40]*pixels+[236]*pixels+[0]*pixels))+(struct.pack('<f',0)+bytes(3*pixels))*49

class ColorTests(unittest.TestCase):
    def test_planar_signed_and_alpha(self):
        delta,basis=decode_modes(egt(),[2]+[0]*49);self.assertEqual(basis,7);self.assertEqual(delta[0].size,(3,2));self.assertEqual(delta[0].getpixel((0,0)),40);self.assertEqual(delta[1].getpixel((0,0)),-20)
        b=io.BytesIO();Image.new('RGBA',(12,8),(100,100,100,77)).save(b,format='DDS');raw=b.getvalue();result=apply_delta(raw,delta)
        self.assertEqual(Image.open(io.BytesIO(result)).getpixel((4,4)),(140,80,100,77));self.assertEqual(Image.open(io.BytesIO(raw)).getpixel((4,4)),(100,100,100,77))
        for bad in (egt()[:-1],b'not EGT',egt()[:64]+struct.pack('<f',float('nan'))+egt()[68:]):
            with self.assertRaises(ValueError):decode_modes(bad,[2]+[0]*49)
    def test_color_only_export_restore_and_geometry_independent(self):
        f=native_fixtures.NativeTests();f.setUp();self.addCleanup(f.doCleanups);c=f.c
        # No EGM needed for record-only color edits.
        (f.f.root/'meshes/head.egm').unlink()
        set_values(c,{'FGTS':[2]+[0]*49});self.assertFalse(geometry_changed(c));self.assertTrue(changed(c))
        _,blob,assets=c.build('ColorTest');new=list(walk(blob))[1].fields();old=dict(c.parts);self.assertEqual(assets,{});self.assertEqual({k:v for k,v in new.items() if k!='FGTS'},{k:v for k,v in old.items() if k!='FGTS'});self.assertEqual(struct.unpack_from('<f',new['FGTS'])[0],2)
        from ftt.projects.project_characters import capture,restore as restore_project,key
        from ftt.characters.character_workshop import Character
        from meshes import MeshLibrary
        from core import World
        d=capture(c);self.assertFalse(d['error'],d['error']);World(size=1,project_characters={key(c):d}).validate();fresh=Character(f.idx,c.row,MeshLibrary(f.f.root));restore_project(fresh,d);self.assertEqual(effective(fresh),effective(c))
        from core import Master,export_archive
        import zipfile
        out=f.f.root/'color_world.zip';report=export_archive(World(size=1,project_characters={key(c):d}),Master(f.f.m.path),out)
        with zipfile.ZipFile(out) as archive:
            npc=next(r for r in walk(archive.read(report['plugin'])) if r.typ=='NPC_');self.assertEqual(npc.fields()['FGTS'],new['FGTS'])
        fresh.parts=[(k,struct.pack('<50f',1.,*([0]*49)) if k=='FGTS' else v) for k,v in fresh.parts]
        with self.assertRaises(ValueError):restore(fresh,d['native_facegen'])
        from ftt.characters.native_facegen import baseline
        vals={k:list(v) for k,v in baseline(c.parts).items()};vals['FGGS'][0]=3;set_values(c,vals);self.assertTrue(geometry_changed(c));self.assertEqual(effective(c)['FGTS'][0],2)
        set_values(c,color_baseline(c.parts));self.assertTrue(geometry_changed(c));self.assertEqual(effective(c)['FGTS'][0],0)
    def test_comparison_never_applies_unverified_egt(self):
        from unittest.mock import patch
        f=preview_fixtures.CharacterPreviewTests();f.setUp();self.addCleanup(f.doCleanups);c=f.c;c.parts+=coeff_parts(0,0)
        head=f.root/'textures/head.dds';Image.new('RGBA',(8,8),(100,100,100,77)).save(head,format='DDS');raw=head.read_bytes();(f.root/'meshes/head.egt').write_bytes(egt())
        set_values(c,{'FGTS':[2]+[0]*49})
        for geom in (True,False):
            c.facegen_preview=geom;c.facegen_color_preview=True
            with patch('ftt.characters.facegen_color.decode_modes',side_effect=AssertionError('unsafe tint decode')),patch('ftt.characters.facegen_color.apply_delta',side_effect=AssertionError('unsafe tint application')):
                a,b,notes=load_comparison(c)
                self.assertFalse(any(p.color_delta is not None for p in a+b))
                for pieces,working in ((a,False),(b,True)):
                    p=next(p for p in pieces if p.label=='Head');self.assertIn(raw,combine(c,[p],working)[0].textures.values())
        self.assertEqual(head.read_bytes(),raw)
    def test_color_dialog_apply_save(self):
        import time
        from tkinter import ttk
        from unittest.mock import patch
        from app import App
        from core import Master,World
        from ftt.records.record_ui import RecordStudio
        from ftt.characters.character_workshop_ui import CharacterWorkshop
        f=native_fixtures.NativeTests();f.setUp();self.addCleanup(f.doCleanups)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.f.root/'settings.json')
        try:
            a.world=World(size=1);a.game_master=Master(f.f.m.path);studio=RecordStudio(a,autoload=False);studio.index=f.idx;studio.root=f.f.root;win=CharacterWorkshop(studio,f.c.row)
            def wait():
                until=time.monotonic()+8
                while win.model_future and time.monotonic()<until:a.update();time.sleep(.02)
                self.assertIsNone(win.model_future)
            wait();self.assertFalse(win.character.facegen_color_preview);self.assertFalse(hasattr(win,'color_toggle'));self.assertFalse(hasattr(win,'color_preview_toggle'));win.open_face();a.update();d=win.open_native_facegen(True);self.assertIsNotNone(d);a.update();self.assertIsNone(a.grab_current())
            def descend(w):
                for child in w.winfo_children():yield child;yield from descend(child)
            def btn(text):return next(x for x in descend(d) if isinstance(x,ttk.Button) and x.cget('text')==text)
            tree=next(x for x in descend(d) if isinstance(x,ttk.Treeview));self.assertEqual(len(tree.get_children()),50)
            btn('+0.25').invoke();btn('Apply').invoke();wait();self.assertEqual(effective(win.character)['FGTS'][0],.25);self.assertFalse(geometry_changed(win.character));self.assertFalse(win.character.facegen_color_preview);self.assertTrue(win.save_project());__import__("test_character_save").wait_save(win);self.assertIn('FGTS',a.world.project_characters[win.project_key]['native_facegen']['modes']);win.destroy();studio.close()
        finally:a.destroy()
