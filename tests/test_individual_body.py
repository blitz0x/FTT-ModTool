"""Regression: a clone keeps its own outfit even at neutral or masked settings."""
import unittest
from unittest.mock import patch
from core import walk,fields,P,World
from ftt.projects.project_characters import capture,restore,dec,key
from ftt.projects.project_npc_characters import configure,row_for,change_design
from ftt.characters.character_workshop import Character
from meshes import MeshLibrary,parse_nif
from ftt.characters.outfit_fit import bake_outfits
import test_clone_outfit_playtest as clone_fixtures

class IndependentOutfitSave(unittest.TestCase):
    def setUp(self):
        f=clone_fixtures.CloneOutfitTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f
    def test_reset_sliders_keeps_private_outfit_and_body(self):
        f=self.f;c=f.c;w=f.w;old=w.project_characters[f.identity]
        fresh=configure(Character(c.index,row_for(c.index,w,f.identity),MeshLibrary(c.library.root)),w,f.m,f.identity)
        restore(fresh,old);self.assertTrue(fresh.individual_body)
        fresh.shape_values={};d=capture(fresh);self.assertFalse(d['error'],d['error']);self.assertTrue(d['individual_body']);self.assertEqual(d['sliders'],{})
        w.project_characters[f.identity]=d;f.conn.publish(w,f.m)
        from outfit_playtest import inspect_published
        r=inspect_published(w,f.conn,f.identity);self.assertEqual(len(r['outfits']),1);self.assertEqual(len(r['body_paths']),1)
        path=r['outfits'][0][2];self.assertEqual((f.folder/path).read_bytes(),f.f.original);self.assertNotEqual((f.folder/'meshes/outfit.nif').read_bytes(),f.f.original)
        self.assertEqual((f.folder/r['body_paths'][0]).read_bytes(),f.f.f.body)
        p=f.f.f.root/'isolation.json';w.save(p);reopened=World.load(p);self.assertTrue(reopened.project_characters[f.identity]['individual_body'])
        fresh.individual_body=False;d=capture(fresh);self.assertFalse(d['individual_body']);self.assertFalse(d['bundle'])
    def test_world_preview_respects_neutral_isolation(self):
        from ftt.actors.npc_world_preview import assemble
        f=self.f;c=f.c;w=f.w
        c.shape_values={};c.individual_body=True
        w.project_characters[f.identity]=capture(c)
        with_global=assemble(c.index,c.library.root,f.m,w,f.local)
        without_global=assemble(c.index,c.library.root,f.m,w,f.local,shared={})
        self.assertEqual(with_global.vertices,without_global.vertices)
    def test_noop_outfit_still_private(self):
        f=self.f;c=f.c
        with patch('shape_nif.rewrite',side_effect=lambda raw,deform:(raw,0)):
            fitted=bake_outfits(c)
        self.assertEqual(len(fitted),1);self.assertEqual(fitted[0][2],f.f.original)
    def test_dlc_armor_not_silently_ignored(self):
        c=self.f.c;c.unfitted_dlc_body_items=['DLC armor']
        d=capture(c);self.assertIn('DLC armor',d['error']);self.assertIsNone(d['bundle']);self.assertEqual(d['sliders'],c.shape_values)
    def test_clothing_change_neutral_isolated_requires_rebuild(self):
        f=self.f;c=f.c;c.shape_values={};c.individual_body=True;d=capture(c);self.assertFalse(d['error'],d['error']);n=dict(f.w.narrative['npcs'][f.local],outfit=[])
        rebased=change_design(d,n);self.assertIn('rebuild',rebased['error']);self.assertTrue(rebased['individual_body'])
