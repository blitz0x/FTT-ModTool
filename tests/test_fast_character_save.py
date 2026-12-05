"""Regression coverage for targeted save history and texture-free geometry loading."""
import unittest
from unittest.mock import patch
import test_project_characters
from ftt.characters.character_preview import load_pieces
from ftt.characters.body_studio import shape_frames
from ftt.projects.project_characters import capture, key
from meshes import MeshLibrary

class SaveGeometryTests(unittest.TestCase):
    def setUp(self):
        f=test_project_characters.ProjectCharacterTests();f.setUp();self.addCleanup(f.doCleanups);self.c=f.c
    def test_geometry_only_matches_body_frame_without_texture_reads(self):
        c=self.c;c.shape_values={'Waist':-85,'Hips':95}
        full,_=load_pieces(c,facegen=False)
        lib=MeshLibrary(c.library.root);read=lib.read_asset;reads=[]
        def tracked(path):
            reads.append(path);return read(path)
        with patch.object(lib,'read_asset',side_effect=tracked):
            limited,_=load_pieces(c,facegen=False,library=lib,load_textures=False,labels={'Head','Upper body','Left hand','Right hand'})
        self.assertTrue(reads);self.assertTrue(all(p.endswith('.nif') for p in reads))
        a=shape_frames(full)[0];b=shape_frames(limited)[0];vs=next(p.mesh.vertices for p in full if p.label=='Upper body')
        self.assertEqual(a.deform(vs,c.shape_values),b.deform(vs,c.shape_values))
        self.assertFalse(capture(c)['error'])
    def test_preview_still_loads_textures(self):
        from test_character_preview import CharacterPreviewTests
        f=CharacterPreviewTests();f.setUp();self.addCleanup(f.doCleanups)
        full,_=load_pieces(f.c,facegen=False);self.assertTrue(any(p.original for p in full));self.assertTrue(any(p.mesh.textures for p in full))

class SaveHistoryTests(unittest.TestCase):
    def test_character_history_no_world_compression_and_mixed_undo(self):
        from test_history import HistoryTests
        from app import CharacterEntryHistory
        f=HistoryTests();f.setUp();self.addCleanup(f.doCleanups);a=f.app
        c=test_project_characters.ProjectCharacterTests();c.setUp();self.addCleanup(c.doCleanups)
        c.c.shape_values={'Waist':-50};entry=capture(c.c);k=key(c.c)
        self.assertFalse(entry['error'])
        with patch.object(a,'history_state',side_effect=AssertionError('Whole world compression')):
            self.assertTrue(a.commit_character_entry('project_characters',k,entry,'appearance'))
            self.assertFalse(a.commit_character_entry('project_characters',k,entry,'appearance'))
            self.assertIsInstance(a.undo[-1][1],CharacterEntryHistory)
            a.undo_action();self.assertNotIn(k,a.world.project_characters)
            a.redo_action();self.assertEqual(a.world.project_characters[k],entry)
        a.snapshot('terrain setting');a.world.texture=2;a.finish_edit()
        a.undo_action();self.assertEqual(a.world.texture,0);self.assertIn(k,a.world.project_characters)
        a.undo_action();self.assertNotIn(k,a.world.project_characters)
        a.redo_action();a.redo_action();self.assertEqual(a.world.texture,2);self.assertEqual(a.world.project_characters[k],entry)
        self.assertTrue(a.autosave())
