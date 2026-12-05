import unittest,zipfile, tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from core import World,export_archive,walk,string
from ftt.projects.project_characters import active_drafts,restore,enc
from ftt.characters.character_package import build_character_files
from ftt.projects.project_npc_characters import design,key
from ftt.projects.project_explorer import ProjectExplorer
import test_project_npc_characters as fixtures


def legacy(name):
    token='abcdef012345';path=f'meshes/ftt_fullbody/{token}/actor.nif'
    return dict(name=name,source='falloutnv.esm',token=token,rows=[],sliders={},bundle=None,error='',assets={path:enc(b'old imported model')},full_body={'version':1,'model':path})

class RetiredImportTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.IndependentNPCs();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.w=self.f.w;self.n=self.f.ids[0];self.k=key(self.n)
        self.d=legacy('Old model');self.d['project_design']=design(self.w.narrative['npcs'][self.n]);self.w.project_characters[self.k]=self.d
        self.w.project_characters['falloutnv.esm:000203']=legacy('Original')
    def test_round_trip_and_export_omits_models_but_retains_npcs(self):
        p=self.f.f.root/'legacy.ftt';self.w.save(p);w=World.load(p);w.validate();self.assertEqual(w.project_characters,self.w.project_characters)
        self.assertFalse(active_drafts(w));restore(object(),self.d)
        out=self.f.f.root/'mod.zip';r=export_archive(w,self.f.f.m,out)
        with zipfile.ZipFile(out) as z:
            self.assertFalse(any('ftt_fullbody' in n for n in z.namelist()))
            npcs=[x for x in walk(z.read(r['plugin'])) if x.typ=='NPC_']
            self.assertEqual({string(x.fields()['FULL']) for x in npcs},{'New actor 0','New actor 1'})
            self.assertFalse(any(x.typ=='ARMO' for x in walk(z.read(r['plugin']))))
        self.assertEqual(w.project_characters,self.w.project_characters)
    def test_character_only_export_ignores_retired_drafts(self):
        _,assets,has_plugin=build_character_files(self.w,[],allow_empty=True)
        self.assertFalse(assets);self.assertFalse(has_plugin)
        with self.assertRaisesRegex(ValueError,'No saved appearance changes'):build_character_files(self.w,[])
    def test_remove_appearance_not_actor(self):
        panel=SimpleNamespace(tree=SimpleNamespace(selection=lambda:('npc:'+self.k,)),script_rows={},asset_rows={},selected_character=lambda:self.k,app=SimpleNamespace(world=self.w),remove_character=Mock(),remove_story_item=Mock())
        ProjectExplorer.remove_selected(panel)
        panel.remove_character.assert_called_once_with();panel.remove_story_item.assert_not_called()
    def test_normal_drafts_still_active(self):
        normal=dict(self.d);normal.pop('full_body');self.w.project_characters[self.k]=normal
        self.assertEqual(active_drafts(self.w),{self.k:normal})
