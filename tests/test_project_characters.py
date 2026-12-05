import unittest,struct,zipfile
from pathlib import Path
from core import World,Master,record,group,P,z,walk,node_count,fields,export_archive
from meshes import IDENTITY,parse_nif
from test_meshes import fixture_nif
from records import Index
from ftt.characters.character_workshop import Character
from meshes import MeshLibrary
from ftt.projects.project_characters import capture,key,restore,merge_into
from shape_nif import rewrite
from multiworld import add,switch
from test_core import Tests
from PIL import Image
from ftt.materials.texture_import import import_texture


def mesh_file(vertices):
    # Representative fixed-size stream with an opaque skin block; verifies no
    # skin data is touched, not that the fixture can animate in the game.
    shape=P('<iiiI3f9ffIiii',-1,0,-1,14,0,0,0,*IDENTITY,1,0,-1,1,2)
    n=len(vertices);data=P('<iHBBB',0,n,0,0,1)+b''.join(P('<3f',*v) for v in vertices)+P('<HB',1,1)+P('<3f',0,1,0)*n+P('<4fB',0,0,0,100,0)+P('<2f',0,0)*n+P('<HiH',0,-1,n-2)+P('<IB',3*(n-2),1)+b''.join(P('<3H',0,j,j+1) for j in range(1,n-1))+P('<H',0)
    kinds=[b'NiTriShape',b'NiTriShapeData',b'NiSkinInstance'];blocks=[shape,data,b'unchanged-skin-data']
    return b'Gamebryo File Format, Version 20.2.0.7\n'+P('<IBIII',0x14020007,1,11,3,34)+b'\0\0\0'+P('<H',3)+b''.join(P('<I',len(k))+k for k in kinds)+P('<3H3I',0,1,2,*map(len,blocks))+P('<III',0,0,0)+b''.join(blocks)+P('<Ii',1,0)

class ProjectCharacterTests(unittest.TestCase):
    def setUp(self):
        self.f=Tests();self.f.setUp();self.addCleanup(self.f.tearDown);self.root=self.f.root;path=self.f.m.path
        old=path.read_bytes();head=next(walk(old));body=old[24+len(head.raw):]
        race=record('RACE',0x200,[('EDID',z('RaceTest')),('NAM0',b''),('FNAM',b''),('INDX',P('<I',0)),('MODL',z('head.nif')),('MODD',b'\x01'),('MODS',P('<II',1,4)+b'Head'+P('<Ii',0x204,0)),('ICON',z('head.dds')),('NAM1',b''),('FNAM',b''),('INDX',P('<I',0)),('MODL',z('body.nif'))]);eye=record('EYES',0x201,[('EDID',z('Eyes')),('ICON',z('eyes.dds')),('DATA',b'\1')]);npcs=[record('NPC_',i,[('EDID',z('NPC'+str(i))),('FULL',z(name)),('ACBS',b'\1'+bytes(23)),('RNAM',P('<I',0x200)),('ENAM',P('<I',0x201)),('FGGS',b'opaque')]) for i,name in ((0x202,'Sunny Test'),(0x203,'Other Test'))];body+=group(0,'TXST',record('TXST',0x204,[('EDID',z('TestTextureSet'))]))+group(0,'EYES',eye)+group(0,'RACE',race)+group(0,'NPC_',*npcs);path.write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,node_count(body),0x1000))],1)+body);self.m=Master(path);self.idx=Index([path]);self.c=Character(self.idx,self.idx.winners['falloutnv.esm',0x202],MeshLibrary(self.root));(self.root/'meshes').mkdir();(self.root/'textures').mkdir();self.body=mesh_file([(x,y,z) for z in (0,16.5,35.5,51.5,61.5,74.5,81.5,86) for x in (-10,10) for y in (-5,5)]);self.head=mesh_file([(x,y,z) for z in (86,89.08,92.72,96.92,100) for x in (-5,5) for y in (-3,3)]);(self.root/'meshes/body.nif').write_bytes(self.body);(self.root/'meshes/head.nif').write_bytes(self.head);(self.root/'meshes/head.tri').write_bytes(b'test morph sidecar');p=self.root/'image.png';Image.new('RGBA',(16,16),'blue').save(p);self.raw=import_texture(p);(self.root/'textures/head.dds').write_bytes(self.raw);(self.root/'textures/eyes.dds').write_bytes(self.raw)
    def test_race_unknown_and_malformed_fields_block_with_details(self):
        from ftt.characters.character_variants import build_race
        from unittest.mock import patch
        original=self.idx.read(self.c.race)
        base=list(fields(original.data()))
        for tag,payload,message in [('ZZZZ',b'abc',r'RaceTest.*ZZZZ \(3 bytes\)'),('MODD',b'xx','Invalid race MODD'),('MODS',b'','Invalid race MODS header'),('MODS',P('<II',1,0)+P('<Ii',0x01000204,0),'Invalid race MODS texture FormID')]:
            with self.subTest(tag=tag,message=message):
                class Fake:
                    def data(self):return b''.join(k.encode('ascii')+P('<H',len(b))+b for k,b in base+[(tag,payload)])
                with patch.object(self.idx,'read',return_value=Fake()):
                    with self.assertRaisesRegex(ValueError,message):build_race(self.c,('falloutnv.esm',),0x01000800,{}, {})
    def test_transformed_writer(self):
        raw=fixture_nif();before=parse_nif(raw);new,n=rewrite(raw,lambda v:[(x+5,y-2,z+7) for x,y,z in v]);after=parse_nif(new);self.assertEqual(n,1);self.assertEqual(before.faces,after.faces);self.assertEqual(before.uvs,after.uvs)
        for a,b in zip(before.vertices,after.vertices):self.assertAlmostEqual(b[0],a[0]+5);self.assertAlmostEqual(b[1],a[1]-2);self.assertAlmostEqual(b[2],a[2]+7)
    def test_shape_bake_and_round_trip(self):
        self.c.shape_values={'Waist':-80,'Cheek width':60};d=capture(self.c);self.assertFalse(d['error'],d['error']);self.assertEqual(self.c.private_meshes,{})
        from ftt.projects.project_characters import dec
        nifs=[dec(b) for p,b in d['assets'].items() if p.endswith('.nif')];self.assertEqual(len(nifs),2);self.assertTrue(any(p.endswith('.tri') for p in d['assets']))
        for old,new in zip(sorted([self.body,self.head],key=len),sorted(nifs,key=len)):
            a,b=parse_nif(old),parse_nif(new);self.assertNotEqual(a.vertices,b.vertices);self.assertEqual(a.faces,b.faces);self.assertEqual(a.uvs,b.uvs);self.assertIn(b'unchanged-skin-data',new);self.assertEqual(len(old),len(new))
        w=World(size=1);w.project_characters[key(self.c)]=d;w=add(w,'Other','OtherWorld',1);self.assertEqual(w.project_characters,switch(w,0).project_characters);path=self.root/'project.json';w.save(path);w=World.load(path);w.validate();fresh=Character(self.idx,self.c.row,MeshLibrary(self.root));restore(fresh,w.project_characters[key(self.c)]);self.assertEqual(fresh.shape_values,self.c.shape_values);self.assertEqual(fresh.token,self.c.token)
        out=self.root/'world.zip';report=export_archive(w,self.m,out);self.assertEqual(report['characters'],1)
        with zipfile.ZipFile(out) as a:
            records={r.id:r for r in walk(a.read(report['plugin']))};npc=records[0x202];race=records[struct.unpack('<I',npc.fields()['RNAM'])[0]];self.assertEqual(race.typ,'RACE');self.assertEqual(race.fields()['MODD'],b'\x01');self.assertEqual(race.fields()['MODS'],P('<II',1,4)+b'Head'+P('<Ii',0x204,0));self.assertEqual(npc.fields()['FGGS'],b'opaque');self.assertEqual(len([r for r in records.values() if r.typ=='WRLD']),2);self.assertTrue(any(p.endswith('.nif') for p in a.namelist()))
    def test_binary_project_export_matches_original(self):
        self.c.replace(next(r for r in self.c.resources if r.editable),self.raw)
        self.c.shape_values={'Waist':-50};w=World(size=1);w.project_characters[key(self.c)]=capture(self.c)
        w=add(w,'Other','OtherWorld',1);w.validate()
        legacy=self.root/'project.nvfw.json';w.save(legacy);from project_store import migrate
        converted=migrate(legacy,w.__dict__);loaded=World.load(converted);loaded.validate()
        self.assertEqual(loaded.project_characters,w.project_characters)
        a=self.root/'before.zip';b=self.root/'after.zip';export_archive(w,self.m,a);export_archive(loaded,self.m,b)
        with zipfile.ZipFile(a) as za,zipfile.ZipFile(b) as zb:
            self.assertEqual(sorted(za.namelist()),sorted(zb.namelist()))
            for name in za.namelist():self.assertEqual(za.read(name),zb.read(name),name)
    def test_two_npcs_and_shared_conflict(self):
        w=World(size=1)
        for id in (0x202,0x203):
            c=Character(self.idx,self.idx.winners['falloutnv.esm',id],MeshLibrary(self.root));c.replace(next(r for r in c.resources if r.editable),self.raw);w.project_characters[key(c)]=capture(c)
        p=self.root/'world.zip';report=export_archive(w,self.m,p)
        with zipfile.ZipFile(p) as a:
            recs={r.id:r for r in walk(a.read(report['plugin']))};eyes=[struct.unpack('<I',recs[n].fields()['ENAM'])[0] for n in (0x202,0x203)];self.assertEqual(len(set(eyes)),2);self.assertTrue(all(recs[n].typ=='EYES' for n in eyes))
        first,second=w.project_characters.values();path='textures/test.dds';from ftt.projects.project_characters import enc
        first['assets'][path]=enc(b'one');second['assets'][path]=enc(b'two');old=p.read_bytes()
        with self.assertRaisesRegex(ValueError,'Conflicting shared'):export_archive(w,self.m,p)
        self.assertEqual(p.read_bytes(),old)
    def test_unavailable_shape_blocks_export_but_saves_draft(self):
        self.c.shape_values={'Waist':70};(self.root/'meshes/body.nif').unlink();d=capture(self.c);self.assertTrue(d['error']);self.assertEqual(d['sliders'],{'Waist':70});w=World(size=1,project_characters={key(self.c):d})
        with self.assertRaisesRegex(ValueError,'not exportable'):export_archive(w,self.m,self.root/'bad.zip')
    def test_source_change_blocks_archive(self):
        self.c.replace(next(r for r in self.c.resources if r.editable),self.raw);w=World(size=1,project_characters={key(self.c):capture(self.c)})
        import os
        path=self.m.path;st=path.stat();os.utime(path,ns=(st.st_atime_ns,st.st_mtime_ns+1000000))
        with self.assertRaisesRegex(ValueError,'source falloutnv.esm changed'):export_archive(w,self.m,self.root/'stale.zip')
    def test_shape_only_export_standalone(self):
        self.c.shape_values={'Waist':50};p=self.root/'shape.zip';name=self.c.export('ShapeTest',p)
        with zipfile.ZipFile(p) as a:
            self.assertIn(name,a.namelist());self.assertTrue(any(n.endswith('.nif') for n in a.namelist()));self.assertTrue(any(r.typ=='RACE' for r in walk(a.read(name))))
    def test_ui_save_and_reload(self):
        from app import App
        from ftt.records.record_ui import RecordStudio
        from unittest.mock import patch
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        try:
            a.world=World(size=1);a.game_master=self.m;s=RecordStudio(a,autoload=False);s.index=self.idx;s.root=self.root;s.selected=self.c.row;win=s.asset_workshop();a.update()
            import time
            deadline=time.monotonic()+8
            while win.model_future and time.monotonic()<deadline:a.update();time.sleep(.02)
            self.assertIsNone(win.model_future)
            win.shape_window.vars['Waist'].set(-40);win.shape_window.apply()
            with patch('ftt.characters.character_workshop_ui.messagebox.askyesno',side_effect=AssertionError('Routine project saves must not prompt')):
                from ftt.projects.project_characters import capture
                import threading
                ui_thread=threading.get_ident()
                def check_capture(character):
                    self.assertNotEqual(threading.get_ident(),ui_thread)
                    return capture(character)
                with patch('ftt.projects.project_characters.capture',side_effect=check_capture):self.assertTrue(win.save_project());__import__("test_character_save").wait_save(win)
                self.assertNotIn(win,a.processing_monitor.badges);self.assertIn('need playtesting',win.status.get())
                win.shape_window.vars['Waist'].set(-40);win.shape_window.apply();self.assertTrue(win.save_project());__import__("test_character_save").wait_save(win)
            self.assertTrue(win.project_key in a.world.project_characters);win.destroy();win=s.asset_workshop();a.update();self.assertEqual(win.shape_window.vars['Waist'].get(),-40);win.destroy();s.close()
        finally:a.destroy()
