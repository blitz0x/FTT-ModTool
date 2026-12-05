import unittest,struct
from pathlib import Path
from core import walk,fields,record,group,node_count,World,P
from records import Index
from ftt.characters.character_workshop import Character
from meshes import MeshLibrary,parse_nif
from test_facegen_preview import coeff_parts,sidecars
import test_project_characters as fixtures
from ftt.characters.native_facegen import baseline,set_values,changed,effective,restore as restore_modes
from ftt.projects.project_characters import capture,restore,key,merge_into
from ftt.characters.character_preview import load_comparison

class NativeTests(unittest.TestCase):
    def setUp(self):
        f=fixtures.ProjectCharacterTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f
        path=f.m.path;raw=path.read_bytes();head=next(walk(raw));body=[];pos=24+len(head.raw)
        while pos<len(raw):
            typ,n=struct.unpack_from('<4sI',raw,pos)
            assert typ==b'GRUP'
            if raw[pos+8:pos+12]==b'NPC_':
                children=[]
                for rec in walk(raw,pos+24,pos+n):
                    parts=[(k,b) for k,b in fields(rec.data()) if k not in ('FGGS','FGGA','FGTS')]+coeff_parts()
                    children.append(record(rec.typ,rec.id,parts,rec.flags,rec.version))
                body.append(group(0,'NPC_',*children))
            else:body.append(raw[pos:pos+n])
            pos+=n
        body=b''.join(body);parts=[(k,P('<fII',1.34,node_count(body),0x1000) if k=='HEDR' else b) for k,b in fields(head.data())];path.write_bytes(record('TES4',0,parts,head.flags,head.version)+body)
        self.idx=Index([path]);self.c=Character(self.idx,self.idx.winners['falloutnv.esm',0x202],MeshLibrary(f.root));v=parse_nif(f.head).vertices;tri,egm=sidecars(v);(f.root/'meshes/head.tri').write_bytes(tri);(f.root/'meshes/head.egm').write_bytes(egm)
    def edit(self):
        vals={k:list(v) for k,v in baseline(self.c.parts).items()};vals['FGGS'][0]=2.;vals['FGGA'][0]=-.5;set_values(self.c,vals)
    def test_preview_export_isolation_and_roundtrip(self):
        self.edit();c=self.c;orig,edited,notes=load_comparison(c);a=next(p.mesh for p in orig if p.label=='Head');b=next(p.mesh for p in edited if p.label=='Head');self.assertNotEqual(a.vertices,b.vertices);self.assertEqual(a.faces,b.faces)
        self.assertTrue(any(n.startswith('Edited FaceGen: Head: experimental') for n in notes));name,blob,assets=c.build('NativeTest');self.assertEqual(assets,{});recs=list(walk(blob));self.assertEqual([r.typ for r in recs],['TES4','NPC_']);new=recs[1].fields();old=dict(c.parts);self.assertEqual(new['RNAM'],old['RNAM']);self.assertEqual(new['FGTS'],old['FGTS']);self.assertEqual({k:v for k,v in new.items() if k not in ('FGGS','FGGA')},{k:v for k,v in old.items() if k not in ('FGGS','FGGA')});self.assertEqual(struct.unpack_from('<f',new['FGGS'])[0],2.)
        d=capture(c);self.assertFalse(d['error'],d['error']);w=World(size=1,project_characters={key(c):d});w.validate();fresh=Character(self.idx,c.row,MeshLibrary(self.f.root));restore(fresh,d);self.assertEqual(effective(fresh),effective(c));self.assertEqual((self.f.root/'meshes/head.nif').read_bytes(),self.f.head)
        from core import Master,export_archive
        import zipfile
        out=self.f.root/'native_world.zip';report=export_archive(w,Master(self.f.m.path),out)
        with zipfile.ZipFile(out) as z:
            npc=next(r for r in walk(z.read(report['plugin'])) if r.typ=='NPC_');self.assertEqual(npc.fields()['FGGS'],new['FGGS']);self.assertEqual(npc.fields()['FGGA'],new['FGGA'])
        set_values(fresh,baseline(fresh.parts));self.assertFalse(changed(fresh))
    def test_incompatible_head_and_source_rejected(self):
        self.edit();d=capture(self.c);self.c.shape_values={'Face depth':50};self.assertIn('cannot be exported together',capture(self.c)['error']);self.c.shape_values={};(self.f.root/'meshes/head.egm').unlink();self.assertTrue(capture(self.c)['error']);bad={**d['native_facegen'],'base':'0'*64};self.assertRaises(ValueError,restore_modes,self.c,bad)
    def test_body_edit_compatible(self):
        self.edit();self.c.shape_values={'Waist':50};d=capture(self.c);self.assertFalse(d['error'],d['error']);self.assertTrue(any(p.endswith('.nif') for p in d['assets']))
    def test_dialog_apply_and_save(self):
        import time,tkinter as tk
        from tkinter import ttk
        from unittest.mock import patch
        from app import App
        from ftt.records.record_ui import RecordStudio
        from ftt.characters.character_workshop_ui import CharacterWorkshop
        from core import Master
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        try:
            a.world=World(size=1);a.game_master=Master(self.f.m.path);studio=RecordStudio(a,autoload=False);studio.index=self.idx;studio.root=self.f.root;win=CharacterWorkshop(studio,self.c.row);a.update()
            def wait():
                until=time.monotonic()+8
                while win.model_future and time.monotonic()<until:a.update();time.sleep(.02)
                self.assertIsNone(win.model_future)
            wait();win.open_face();a.update();d=win.open_native_facegen();self.assertIsNotNone(d);a.update()
            def descend(w):
                for child in w.winfo_children():yield child;yield from descend(child)
            def btn(text):return next(x for x in descend(d) if isinstance(x,ttk.Button) and x.cget('text')==text)
            btn('+0.25').invoke();btn('Apply & preview').invoke();wait();self.assertTrue(changed(win.character));self.assertFalse(win.project_btn.instate(['disabled']));self.assertTrue(win.save_project());__import__("test_character_save").wait_save(win);self.assertIn('native_facegen',a.world.project_characters[win.project_key]);win.destroy();studio.close()
        finally:a.destroy()
