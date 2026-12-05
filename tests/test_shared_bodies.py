import unittest,zipfile,time
from copy import deepcopy
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch
from core import World, export_archive, export, walk
from multiworld import add,switch
from ftt.characters.character_preview import load_pieces,combine
from ftt.projects.project_characters import dec,capture as capture_character,key
from ftt.characters.shared_bodies import capture,restore,validate,merge_assets,reference
from meshes import parse_nif
import test_project_characters

class SharedBodyTests(unittest.TestCase):
    def setUp(self):
        f=test_project_characters.ProjectCharacterTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f;self.c=f.c;self.pieces,_=load_pieces(self.c)
    def saved(self):
        self.c.shape_values={'Waist':-175,'Hips':185};return capture(self.c,self.pieces)
    def test_export_matches_preview_without_private_race(self):
        d=self.saved();self.assertIn('meshes/body.nif',d['assets']);self.assertNotIn('meshes/head.nif',d['assets']);self.assertEqual(self.c.private_meshes,{})
        mesh=parse_nif(dec(d['assets']['meshes/body.nif']));edited,_,_=combine(self.c,self.pieces,True)
        from ftt.characters.body_studio import shape_frames,piece_vertices
        piece=next(p for p in self.pieces if p.label=='Upper body');expected=piece_vertices(piece,self.c.shape_values,shape_frames(self.pieces))
        for a,b in zip(mesh.vertices,expected):
            for x,y in zip(a,b):self.assertAlmostEqual(x,y,places=4)
        w=World(size=1,shared_bodies={'female':d});p=self.f.root/'global.zip';report=export_archive(w,self.f.m,p)
        with zipfile.ZipFile(p) as a:
            self.assertEqual(a.read('meshes/body.nif'),dec(d['assets']['meshes/body.nif']));self.assertFalse(any(r.typ in ('NPC_','RACE') for r in walk(a.read(w.edid+'.esm'))))
        self.assertEqual((self.f.root/'meshes/body.nif').read_bytes(),self.f.body)
        self.assertEqual(report['shared_body_assets'],1)
        with self.assertRaises(ValueError):export(w,self.f.m,self.f.root/'loose.esm')
    def test_switch_and_reload(self):
        d=self.saved();w=World(size=1,shared_bodies={'female':d});w=add(w,'Other','OtherWorld',1);self.assertEqual(w.shared_bodies,switch(w,0).shared_bodies);p=self.f.root/'project.json';w.save(p);w=World.load(p);w.validate();self.assertEqual(w.shared_bodies['female'],d);self.c.shape_values={};restore(self.c,d);self.assertEqual(self.c.shape_values,d['sliders'])
    def test_conflicts(self):
        d=self.saved();w=World(size=1,shared_bodies={'female':d,'male':deepcopy(d)});self.assertRaisesRegex(ValueError,'share a mesh path',validate,w)
        w.shared_bodies.pop('male');self.assertRaisesRegex(ValueError,'conflicts',merge_assets,w,{'meshes/body.nif':b'other'})
    def test_individual_and_shared(self):
        d=self.saved();self.c.shape_values={'Waist':30};npc=capture_character(self.c);self.assertFalse(npc['error']);w=World(size=1,shared_bodies={'female':d},project_characters={key(self.c):npc});p=self.f.root/'combined.zip';export_archive(w,self.f.m,p)
        with zipfile.ZipFile(p) as a:
            self.assertIn('meshes/body.nif',a.namelist());self.assertTrue(any('nvfmt_variants' in n and n.endswith('.nif') for n in a.namelist()));self.assertIn(w.edid+'.esp',a.namelist())
    def test_reference_restore_and_reset(self):
        d=self.saved();self.assertEqual(reference(self.f.idx,self.f.root,'female',d),self.c.row)
        self.c.shape_values={};self.assertEqual(capture(self.c,self.pieces)['assets'],{})
    def test_two_sexes_and_mo2_cleanup(self):
        from core import record,group,fields,P,z,node_count,Master
        from records import Index
        from ftt.characters.character_workshop import Character
        from meshes import MeshLibrary
        from mo2 import Connection
        f=self.f;d=self.saved();path=f.m.path;blob=path.read_bytes();head=next(walk(blob));body=blob[24+len(head.raw):]
        race=record('RACE',0x210,[('EDID',z('MaleRace')),('NAM0',b''),('MNAM',b''),('INDX',P('<I',0)),('MODL',z('head.nif')),('NAM1',b''),('MNAM',b''),('INDX',P('<I',0)),('MODL',z('malebody.nif'))]);npc=record('NPC_',0x211,[('EDID',z('Chet')),('FULL',z('Chet')),('ACBS',bytes(24)),('RNAM',P('<I',0x210))]);body+=group(0,'RACE',race)+group(0,'NPC_',npc);path.write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,node_count(body),0x1000))],1)+body);(f.root/'meshes/malebody.nif').write_bytes(f.body);idx=Index([path]);row=reference(idx,f.root,'male');c=Character(idx,row,MeshLibrary(f.root));self.assertFalse(c.female);c.shape_values={'Waist':180};male=capture(c,load_pieces(c)[0]);self.assertNotEqual(dec(male['assets']['meshes/malebody.nif']),dec(d['assets']['meshes/body.nif']));w=World(size=1,shared_bodies={'female':d,'male':male});w.validate()
        root=f.root;mods=root/'mods';mods.mkdir();profile=root/'Profile';profile.mkdir();exe=root/'ModOrganizer.exe';exe.touch();(profile/'modlist.txt').touch();(profile/'plugins.txt').write_text('FalloutNV.esm\n');conn=Connection(str(exe),str(mods),str(profile));m=Master(path);report,folder,plugin=conn.publish(w,m);self.assertEqual(report['published_resources'],2);self.assertEqual((folder/'meshes/body.nif').read_bytes(),dec(d['assets']['meshes/body.nif']));w.shared_bodies.pop('female');report,_,_=conn.publish(w,m);self.assertEqual(report['removed_resources'],1);self.assertFalse((folder/'meshes/body.nif').exists());self.assertTrue((folder/'meshes/malebody.nif').exists());self.assertEqual((root/'meshes/body.nif').read_bytes(),f.body)
    def test_project_explorer_direct_open(self):
        from app import App
        from ftt.projects.project_explorer import ProjectExplorer
        from concurrent.futures import Future
        d=self.saved();future=Future();future.set_result(self.f.idx)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        try:
            a.world=World(size=1,shared_bodies={'female':d});a.game_master=self.f.m
            with patch.object(a.record_index_service,'request',return_value=future):
                explorer=a.workflows.explorer('Bodies');self.assertIn('2 modified sliders',explorer.body_status['female'].get());explorer.edit_body('female');a.update();win=a.direct_character_window;self.assertIsNotNone(win);self.assertEqual(win.shared_body,'female');self.assertEqual(win.shape_window.vars['Waist'].get(),-175);win.destroy()
        finally:a.destroy()
    def test_ui(self):
        from app import App
        from ftt.characters.character_workshop_ui import CharacterWorkshop
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        try:
            a.world=World(size=1);a.game_master=self.f.m;ctx=SimpleNamespace(app=a,index=self.f.idx,root=self.f.root);win=CharacterWorkshop(ctx,self.c.row,parent=a,shared_body='female')
            deadline=time.monotonic()+5
            while win.model_future and time.monotonic()<deadline:a.update();time.sleep(.02)
            self.assertIsNone(win.model_future);self.assertNotIn('Jaw width',win.shape_window.vars);self.assertEqual(win.outfit.get(),'Reference body (no outfit)');win.shape_window.vars['Waist'].set(-40);win.shape_window.apply()
            with patch('ftt.characters.character_workshop_ui.messagebox.showerror',side_effect=AssertionError('shared save failed')):self.assertTrue(win.save_project());__import__("test_character_save").wait_save(win)
            self.assertIn('female',a.world.shared_bodies);self.assertFalse(a.world.project_characters);win.destroy();win=CharacterWorkshop(ctx,self.c.row,parent=a,shared_body='female');a.update();self.assertEqual(win.shape_window.vars['Waist'].get(),-40);win.destroy()
        finally:a.destroy()
