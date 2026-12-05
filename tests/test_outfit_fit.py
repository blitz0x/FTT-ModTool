import unittest, struct
from pathlib import Path
from core import fields, walk, record, group, node_count, P, z, World
from records import Index
from meshes import MeshLibrary, parse_nif
from ftt.characters.character_workshop import Character
from ftt.characters.character_preview import outfits,load_pieces,combine
import test_project_characters
from ftt.projects.project_characters import capture, key, merge_into, dec

class OutfitFitTests(unittest.TestCase):
    def setUp(self):
        f=test_project_characters.ProjectCharacterTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f
        self.path=f.m.path;raw=self.path.read_bytes();head=next(walk(raw));body=raw[24+len(head.raw):]
        # Add a winning armor and NPC inventory to the fixture, retaining all existing records.
        from multiworld_export import parse,merge,encode,Group
        nodes=parse(raw);npc=f.idx.read(f.c.row);parts=list(fields(npc.data()))+[('CNTO',P('<Ii',0x205,2)),('COED',P('<IIf',0,0,.75)),('CNTO',P('<Ii',0x206,1))]
        # Replace the fixture NPC group child directly.
        for n in nodes:
            if isinstance(n,Group) and n.label==b'NPC_':
                n.children=[record('NPC_',0x202,parts,npc.flags,npc.version) if next(walk(c)).id==0x202 else c for c in n.children]
        armor=[('EDID',z('LeatherTest')),('FULL',z('Leather Armor')),('BMDT',P('<I',4)+bytes(4)),('MODL',z('male.nif')),('MOD3',z('outfit.nif')),('DATA',P('<IIf',100,150,9.0)),('DNAM',bytes(12))]
        helmet=[('EDID',z('Helmet')),('BMDT',P('<I',1)+bytes(4)),('MOD3',z('helmet.nif'))]
        merge(nodes,[Group(0,b'ARMO',[record('ARMO',0x205,armor),record('ARMO',0x206,helmet)])]);body=b''.join(encode(n) for n in nodes[1:]);self.path.write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,node_count(body),0x1000))],1)+body)
        self.idx=Index([self.path]);self.c=Character(self.idx,self.idx.winners['falloutnv.esm',0x202],MeshLibrary(f.root));self.armor=armor;self.original=f.body;(f.root/'meshes/outfit.nif').write_bytes(self.original)
        self.c.shape_values={'Hips':80,'Waist':-50}
    def test_fitted_copy_and_preview_parity(self):
        _,blob,assets=self.c.build('Fitted');recs=list(walk(blob));a=next(r for r in recs if r.typ=='ARMO');npc=next(r for r in recs if r.typ=='NPC_');items=[b for k,b in fields(npc.data()) if k=='CNTO'];self.assertEqual(items,[P('<Ii',a.id,2),P('<Ii',0x206,1)]);self.assertEqual(npc.fields()['COED'],P('<IIf',0,0,.75));self.assertNotEqual(a.id,0x205)
        for k,b in self.armor:
            if k not in ('EDID','MOD3'):self.assertEqual(a.fields()[k],b)
        path=next(p for p in assets if 'outfit_' in p and p.endswith('.nif'));new=parse_nif(assets[path]);old=parse_nif(self.original);self.assertNotEqual(new.vertices,old.vertices);self.assertEqual(new.faces,old.faces);self.assertEqual(new.uvs,old.uvs);self.assertIn(b'unchanged-skin-data',assets[path]);self.assertEqual((self.f.root/'meshes/outfit.nif').read_bytes(),self.original)
        o=next(o for o in outfits(self.c) if o.flags&4);pieces,_=load_pieces(self.c,o);preview,_,_=combine(self.c,pieces,True)
        for a,b in zip(new.vertices,preview.vertices):
            for x,y in zip(a,b):self.assertAlmostEqual(x,y,places=4)
    def test_merge_relocates_inventory(self):
        d=capture(self.c);self.assertFalse(d['error'],d['error']);w=World(size=1,project_characters={key(self.c):d});base=record('TES4',0,[('HEDR',P('<fII',1.34,0,0x800)),('MAST',z('FalloutNV.esm')),('DATA',P('<Q',0))]);out,assets=merge_into(base,w);recs=list(walk(out));a=next(r for r in recs if r.typ=='ARMO');npc=next(r for r in recs if r.typ=='NPC_');self.assertEqual(next(b for k,b in fields(npc.data()) if k=='CNTO'),P('<Ii',a.id,2));self.assertGreaterEqual(a.id&0xffffff,0xf00000);self.assertTrue(any('outfit_' in p for p in assets))
    def test_missing_outfit_blocks_saved_export(self):
        (self.f.root/'meshes/outfit.nif').unlink();d=capture(self.c);self.assertIn('Unable to load fitted outfit',d['error']);self.assertEqual(d['sliders'],self.c.shape_values)
    def test_face_only_leaves_outfits(self):
        self.c.shape_values={'Cheek width':60};_,blob,_=self.c.build('FaceOnly');self.assertFalse(any(r.typ=='ARMO' for r in walk(blob)))

    def test_stable_armor_id_and_direct_publish(self):
        import zipfile
        from core import Master,export_archive
        from mo2 import Connection
        _,first,_=self.c.build('FitA');id1=next(r.id for r in walk(first) if r.typ=='ARMO')
        self.c.replace(next(r for r in self.c.resources if r.editable),self.f.raw)
        _,second,_=self.c.build('FitB');self.assertEqual(id1,next(r.id for r in walk(second) if r.typ=='ARMO'))
        d=capture(self.c);self.assertFalse(d['error'],d['error']);w=World(size=1,project_characters={key(self.c):d});root=self.f.root;mods=root/'mods';mods.mkdir();profile=root/'Profile';profile.mkdir();exe=root/'ModOrganizer.exe';exe.touch();(profile/'modlist.txt').touch();(profile/'plugins.txt').write_text('FalloutNV.esm\n');c=Connection(str(exe),str(mods),str(profile));m=Master(self.path);report,folder,plugin=c.publish(w,m);archive=root/'mod.zip';export_archive(w,m,archive)
        with zipfile.ZipFile(archive) as a:
            self.assertTrue(any('outfit_' in p for p in a.namelist()))
            for name in a.namelist():self.assertEqual((folder/name).read_bytes(),a.read(name))
        self.c.shape_values={};self.c.individual_body=False;w.project_characters[key(self.c)]=capture(self.c);c.publish(w,m);self.assertFalse(any('outfit_' in p.name for p in folder.rglob('*.nif')))

    def test_correction_only_export_preview_and_restore(self):
        import math
        from ftt.projects.project_characters import restore,validate
        from ftt.characters.outfit_correction import validated
        self.c.shape_values={};o=next(o for o in outfits(self.c) if o.flags&4)
        strokes=[['Body','Grab',[-10,-5,61.5],15,[3,0,0],.8,False]]
        self.c.outfit_corrections=validated({o.path:strokes})
        pieces,_=load_pieces(self.c,o,facegen=False);old,_,_=combine(self.c,pieces,False);new,_,_=combine(self.c,pieces,True)
        n=len(parse_nif(self.original).vertices);self.assertNotEqual(old.vertices[:n],new.vertices[:n]);self.assertEqual(old.vertices[n:],new.vertices[n:])
        draft=capture(self.c);self.assertFalse(draft['error'],draft['error']);records=list(walk(dec(draft['bundle'])));self.assertFalse(any(r.typ=='RACE' for r in records));self.assertEqual(sum(r.typ=='ARMO' for r in records),1)
        npc=next(r for r in records if r.typ=='NPC_');self.assertEqual(npc.fields()['RNAM'],P('<I',0x200));raw=next(dec(b) for p,b in draft['assets'].items() if p.endswith('.nif'));mesh=parse_nif(raw);self.assertTrue(all(math.dist(a,b)<.0001 for a,b in zip(mesh.vertices,new.vertices[:n])));self.assertEqual(mesh.faces,parse_nif(self.original).faces);self.assertEqual(mesh.uvs,parse_nif(self.original).uvs);self.assertIn(b'unchanged-skin-data',raw);self.assertEqual((self.f.root/'meshes/outfit.nif').read_bytes(),self.original)
        world=World(size=1,project_characters={key(self.c):draft});validate(world);path=self.f.root/'outfit_project.json';world.save(path);world=World.load(path);fresh=Character(self.idx,self.c.row,MeshLibrary(self.f.root));restore(fresh,world.project_characters[key(self.c)]);self.assertEqual(fresh.outfit_corrections,self.c.outfit_corrections)
        self.c.shape_values={'Hips':80,'Waist':-50};_,_,assets=self.c.build('CorrectionAndShape');mesh=parse_nif(next(v for p,v in assets.items() if 'outfit_' in p and p.endswith('.nif')));preview,_,_=combine(self.c,pieces,True);self.assertTrue(all(math.dist(a,b)<.0001 for a,b in zip(mesh.vertices,preview.vertices[:n])))
    def test_invalid_or_unavailable_correction(self):
        from ftt.characters.outfit_correction import validated
        stroke=['Body','Grab',[-10,-5,61.5],15,[3,0,0],.8,False]
        with self.assertRaises(ValueError):validated({'../bad.nif':[stroke]})
        with self.assertRaises(ValueError):validated({'meshes/outfit.nif':[['Face',*stroke[1:]]]})
        self.c.shape_values={};self.c.outfit_corrections=validated({'meshes/missing.nif':[stroke]});d=capture(self.c);self.assertIn('no longer carried',d['error']);self.assertEqual(d['outfit_corrections'],self.c.outfit_corrections)
    def test_gui_correction_brush_and_save(self):
        import time
        from types import SimpleNamespace
        from unittest.mock import patch
        from app import App
        from ftt.records.record_ui import RecordStudio
        from sculpt import hit
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings79.json')
        try:
            a.world=World(size=1);a.game_master=self.f.m;s=RecordStudio(a,autoload=False);s.index=self.idx;s.root=self.f.root;s.selected=self.c.row;w=s.asset_workshop();deadline=time.monotonic()+5
            while w.model_future and time.monotonic()<deadline:a.update();time.sleep(.02)
            a.update();p=w.correct_outfit();a.update();self.assertIsNone(a.grab_current());self.assertIs(p,w.correct_outfit());p.tool.set('Grab');p.mode();p.radius.set(20);self.assertTrue(p.enabled());cam=w.models[1].camera;mesh=w.models[1].mesh
            found=False
            for _,kind,start,count in mesh.outfit_inspection_ranges:
                if kind!='garment':continue
                for face in mesh.faces[start:start+count]:
                    vs=[cam.project(*mesh.vertices[i]) for i in face];x=sum(v[0] for v in vs)/3;y=sum(v[1] for v in vs)/3
                    if 0<x<cam.width and 0<y<cam.height:
                        w.press_left(1,SimpleNamespace(x=x,y=y))
                        if p.stroke:found=True;break
                if found:break
            self.assertTrue(found);w.release_left(1,SimpleNamespace(x=x+12,y=y));self.assertTrue(w.character.outfit_corrections);self.assertEqual(w.character.shape_values,{});self.assertEqual(w.models[1].camera,cam)
            p.history(False);self.assertFalse(w.character.outfit_corrections);p.history(True);self.assertTrue(w.character.outfit_corrections)
            self.assertTrue(w.save_project());__import__("test_character_save").wait_save(w);self.assertFalse(a.world.project_characters[w.project_key]['error']);self.assertTrue(a.world.project_characters[w.project_key]['outfit_corrections']);p.destroy();self.assertIsNone(w.outfit_brushes);w.destroy();s.close()
        finally:a.destroy()
    def test_gui_auto_correction_apply_undo_and_cancel(self):
        import time
        from unittest.mock import patch
        from concurrent.futures import Future
        from app import App
        from ftt.records.record_ui import RecordStudio
        from ftt.characters.outfit_auto_fit import AutoResult
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings80.json')
        try:
            a.world=World(size=1);a.game_master=self.f.m;s=RecordStudio(a,autoload=False);s.index=self.idx;s.root=self.f.root;s.selected=self.c.row;w=s.asset_workshop();deadline=time.monotonic()+5
            while w.model_future and time.monotonic()<deadline:a.update();time.sleep(.02)
            a.update();p=w.correct_outfit();a.update();path=p.target();self.assertTrue(path);cam=w.models[1].camera
            dab=['Body','Grab',[-10,-5,61.5],15,[3,0,0],.8,False]
            with patch('ftt.characters.outfit_correction_ui.solve',return_value=AutoResult([dab],2,1,3,'Reduced detected crossings.')):
                p.auto();deadline=time.monotonic()+5
                while p.auto_future and time.monotonic()<deadline:a.update();time.sleep(.02)
            self.assertIsNone(p.auto_future);self.assertEqual(len(w.character.outfit_corrections[path]),1);self.assertIn('2 → 1',p.status.get());self.assertEqual(w.models[1].camera,cam)
            p.history(False);self.assertFalse(w.character.outfit_corrections);p.history(True);self.assertTrue(w.character.outfit_corrections)
            with patch.object(w.studio.app.mesh_executor,'submit',return_value=Future()):
                p.auto();self.assertIsNotNone(p.auto_future);future=p.auto_future;p.auto();self.assertTrue(future.cancelled());self.assertIsNone(p.auto_future)
            self.assertEqual(len(w.character.outfit_corrections[path]),1)
            with patch.object(w.studio.app.mesh_executor,'submit',return_value=Future()):
                p.auto();future=p.auto_future;w.refresh_models();self.assertTrue(future.cancelled());self.assertIsNone(p.auto_future)
            self.assertTrue(w.save_project());__import__("test_character_save").wait_save(w);self.assertFalse(a.world.project_characters[w.project_key]['error']);p.destroy();w.destroy();s.close()
        finally:a.destroy()
