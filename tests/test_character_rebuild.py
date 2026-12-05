import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from core import World, export_archive, walk
from ftt.projects.project_characters import capture, key, dec, enc
from ftt.characters.character_rebuild import prepare, rebuild, start, commit, variants
import test_project_characters as fixture
import test_project_npc_characters as clones

class RebuildTests(unittest.TestCase):
    def setUp(self):
        f=fixture.ProjectCharacterTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f
        f.c.shape_values={'Waist':40};self.key=key(f.c);self.w=World(size=1,project_characters={self.key:capture(f.c)})
        self.assertFalse(self.w.project_characters[self.key]['error'])
    def build(self):
        w,s=prepare(self.w,self.key)
        return s,rebuild(w,self.key,s,self.f.idx,self.f.m,self.f.root)
    def test_repair_preserves_token_and_private_ids(self):
        old=self.w.project_characters[self.key];expected=dict(old['assets']);old['assets']={};old['error']='old bake';self.w.export_exclusions=['npc:'+self.key]
        saved,result=self.build();self.assertEqual(result['assets'],expected);self.assertEqual(result['token'],old['token']);self.assertEqual(variants(result),variants(old));self.assertEqual(result['sliders'],old['sliders']);self.assertFalse(result['error']);self.assertEqual(old['assets'],{})
        a=SimpleNamespace(world=self.w,game_master=self.f.m,commit_character_entry=Mock(return_value=True))
        with patch('zlib.compress',side_effect=AssertionError('compression')):self.assertTrue(commit(a,self.w,self.f.m,self.key,saved,result))
        a.commit_character_entry.assert_called_once_with('project_characters',self.key,result,'Rebuild character assets');self.assertEqual(self.w.export_exclusions,['npc:'+self.key])
    def test_failure_does_not_replace_saved_draft(self):
        w,s=prepare(self.w,self.key);(self.f.root/'meshes/body.nif').unlink();future=start(w,self.key,s,self.f.idx,self.f.m,self.f.root)
        with self.assertRaises(ValueError):future.result(timeout=10)
        self.assertEqual(self.w.project_characters[self.key],s)
    def test_stale_result_rejected(self):
        s,r=self.build();a=SimpleNamespace(world=self.w,game_master=self.f.m,commit_character_entry=Mock());self.w.project_characters[self.key]['sliders']['Waist']=50
        with self.assertRaisesRegex(ValueError,'changed during rebuild'):commit(a,self.w,self.f.m,self.key,s,r)
        a.commit_character_entry.assert_not_called()
    def test_variant_retirement_rejected(self):
        w,s=prepare(self.w,self.key)
        with patch('ftt.characters.character_rebuild.capture',return_value=dict(s,bundle=None,assets={})):
            with self.assertRaisesRegex(ValueError,'FormIDs'):rebuild(w,self.key,s,self.f.idx,self.f.m,self.f.root)
    def test_source_change_after_worker_rejected(self):
        import os
        s,r=self.build();p=self.f.m.path;st=p.stat();os.utime(p,ns=(st.st_atime_ns,st.st_mtime_ns+1000000));a=SimpleNamespace(world=self.w,game_master=self.f.m,commit_character_entry=Mock())
        with self.assertRaisesRegex(ValueError,'source changed'):commit(a,self.w,self.f.m,self.key,s,r)
        a.commit_character_entry.assert_not_called()

class CloneRebuild(unittest.TestCase):
    def test_legacy_clone_bundle_regenerated_without_changing_actor(self):
        f=clones.IndependentNPCs();f.setUp();self.addCleanup(f.doCleanups)
        c=f.character(f.ids[0]);c.replace(next(r for r in c.resources if r.editable),f.f.raw);k=key(c);old=capture(c);old.pop('clone_bundle_version');old['error']='legacy bundle'
        # Older bundles used the original template NPC FormID in the internal ESP.
        from multiworld_export import parse,encode,Group
        from core import record,fields
        nodes=parse(dec(old['bundle']));g=next(g for g in nodes if isinstance(g,Group) and g.label==b'NPC_');r=next(walk(g.children[0]));g.children[0]=record('NPC_',0x202,list(fields(r.data())),r.flags,r.version);old['bundle']=enc(b''.join(encode(n) for n in nodes));f.w.project_characters[k]=old
        detached,s=prepare(f.w,k);result=start(detached,k,s,f.f.idx,f.f.m,f.f.root).result(timeout=10)
        self.assertEqual(result['clone_bundle_version'],2);self.assertEqual(result['token'],old['token']);self.assertEqual(variants(result),variants(old));self.assertEqual(len(f.w.narrative['npcs']),2)
        f.w.project_characters[k]=result;path=f.f.root/'rebuilt.zip';rep=export_archive(f.w,f.f.m,path)
        import zipfile
        with zipfile.ZipFile(path) as z:recs=list(walk(z.read(rep['plugin'])))
        self.assertEqual({r.id&0xffffff for r in recs if r.typ=='NPC_'},{int(n) for n in f.ids})

class RebuildUI(unittest.TestCase):
    def test_normal_save_regenerates_missing_assets(self):
        from app import App
        from ftt.characters.character_workshop_ui import CharacterWorkshop
        from test_character_save import wait_save
        from time import monotonic,sleep
        f=fixture.ProjectCharacterTests();f.setUp();self.addCleanup(f.doCleanups)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        try:
            f.c.shape_values={'Waist':40};k=key(f.c);old=capture(f.c);expected=dict(old['assets']);old['assets']={};old['error']='old bundle'
            a.world=World(size=1,project_characters={k:old});a.game_master=f.m;a.update()
            e=a.workflows.explorer('Contents');e.refresh();e.tree.selection_set('npc:'+k);a.update()
            self.assertFalse(hasattr(e,'rebuild_btn'));self.assertIn('Save to project',e.loc_hint.get())
            win=CharacterWorkshop(SimpleNamespace(app=a,index=f.idx,root=f.root),f.c.row,parent=a)
            deadline=monotonic()+8
            while win.model_future and monotonic()<deadline:a.update();sleep(.01)
            self.assertIsNone(win.model_future);self.assertFalse(win.project_btn.instate(['disabled']))
            menu=win.nametowidget(win.diagnostic_menu.cget('menu'))
            self.assertEqual(menu.entrycget(0,'label'),'Inspect published outfit…')
            with patch('ftt.characters.character_workshop_ui.messagebox.showerror',side_effect=AssertionError('save failed')):
                self.assertTrue(win.save_project());wait_save(win)
            result=a.world.project_characters[k];self.assertFalse(result['error']);self.assertEqual(result['assets'],expected);self.assertEqual(result['token'],old['token']);self.assertEqual(variants(result),variants(old))
            a.undo_action();self.assertEqual(a.world.project_characters[k],old)
        finally:a.destroy()
