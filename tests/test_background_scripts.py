import unittest, os
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from core import World, export
from narrative import state, is_background_script, story_quests, validate
from ftt.gameplay.gameplay_studio import candidate_script, open_studio
from ftt.projects.project_readiness import inspect
from native_quest_source import warnings
from runtime_verification import cases
import test_narrative

class BackgroundScripts(unittest.TestCase):
    def test_legacy_identity_and_export(self):
        f=test_narrative.NarrativeTests(); f.setUp(); self.addCleanup(f.doCleanups)
        w=f.w; s,key=candidate_script(state(w),None,'Old script','FTT_Gameplay_123',True,'short Granted','Set Granted to 1')
        q=s['quests'][key]; q.pop('background_script'); w.narrative=s
        self.assertTrue(is_background_script(q)); self.assertEqual(set(story_quests(s)),{f.q})
        p=f.root/'test.esp'; export(w,f.m,p); before=p.read_bytes()
        q['background_script']=True; export(w,f.m,p); self.assertEqual(before,p.read_bytes())
        project=f.root/'test.ftt'; w.save(project); self.assertEqual(World.load(project).narrative,s)
        self.assertFalse(is_background_script(dict(q,stages=[{'index':0}]))); self.assertFalse(is_background_script(dict(q,edid='CustomID',background_script=False)))
        q['objectives']=[{'index':1,'text':'Objective'}]
        with self.assertRaisesRegex(ValueError,'Background scripts'):validate(w)
    def test_readiness_classification(self):
        w=World(size=1); s,key=candidate_script(state(w),None,'Native test','CustomID',True,'array_var Values\nlong Count','Let Values := Ar_List 1, 2\nLet Count := Ar_Size Values'); w.narrative=s
        r=inspect(w); self.assertEqual([i['kind'] for i in r['issues'] if i['key']==key],['scripts']); self.assertTrue(warnings(w)); self.assertTrue(any(x['id']=='script:'+key for x in cases(w,w))); self.assertFalse(any(x['id']=='quest:'+key for x in cases(w,w)))
    def test_gui_legacy_and_delete(self):
        from app import App
        from workflows import NARRATIVE, HOME
        with TemporaryDirectory() as d, patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            a=App(Path(d)/'settings.json')
            try:
                st=open_studio(a); st.decl.insert('1.0','short Granted'); st.body.insert('1.0','Set Granted to 1'); st.save(); key=st.key
                self.assertTrue(is_background_script(state(a.world)['quests'][key])); self.assertTrue(st.remove_button.instate(['!disabled']))
                a.select_workflow(NARRATIVE); a.update(); panel=a.workflows.narrative_panel; self.assertFalse(panel.trees['quests'].exists(key))
                a.select_workflow(HOME); a.update(); ex=a.workflows.home_explorer; iid='quests:'+key; self.assertEqual(ex.story_tree.set(iid,'kind'),'Gameplay script'); ex.story_tree.selection_set(iid); ex.open_story(); self.assertEqual(st.key,key)
                # A second script has a dependency on the first. Removal must be blocked.
                st.new(); st.name.set('Dependent'); st.decl.insert('1.0','short Value'); st.body.insert('1.0',f'Set Value to {state(a.world)["quests"][key]["edid"]}.Granted'); st.save(); second=st.key; self.assertNotEqual(key,second)
                st.open_quest(key)
                with patch('ftt.gameplay.gameplay_studio.messagebox.askyesno',return_value=True):st.remove()
                self.assertIn(key,state(a.world)['quests'])
                st.open_quest(second)
                with patch('ftt.gameplay.gameplay_studio.messagebox.askyesno',return_value=True):st.remove()
                self.assertNotIn(second,state(a.world)['quests']); st.open_quest(key)
                with patch('ftt.gameplay.gameplay_studio.messagebox.askyesno',return_value=True):st.remove()
                self.assertNotIn(key,state(a.world)['quests']); self.assertFalse(ex.tree.exists(iid))
            finally:a.destroy()
    def test_home_removal_and_undo(self):
        from app import App
        with TemporaryDirectory() as d, patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            a=App(Path(d)/'settings.json')
            try:
                ex=a.workflows.explorer('Contents');st=open_studio(a)
                st.decl.insert('1.0','short Granted');st.body.insert('1.0','Set Granted to 1');st.save();first=st.key;iid='quests:'+first
                st.new();st.name.set('Dependent');st.decl.insert('1.0','short Value');st.body.insert('1.0',f'Set Value to {state(a.world)["quests"][first]["edid"]}.Granted');st.save();second=st.key;sid='quests:'+second
                ex.tree.selection_set(iid);ex.update_actions();self.assertTrue(ex.remove_btn.instate(['!disabled']))
                with patch('ftt.gameplay.gameplay_studio.messagebox.showerror') as err,patch('ftt.gameplay.gameplay_studio.messagebox.askyesno',return_value=True):
                    ex.remove_selected();err.assert_called_once()
                self.assertIn(first,state(a.world)['quests'])
                st.body.insert('end','\n; draft');ex.tree.selection_set(sid)
                with patch('ftt.gameplay.gameplay_studio.messagebox.showinfo') as info:ex.remove_selected();info.assert_called_once()
                self.assertTrue(st.dirty());self.assertIn(second,state(a.world)['quests']);st.reload(force=True)
                with patch('ftt.gameplay.gameplay_studio.messagebox.askyesno',return_value=False):ex.remove_selected()
                self.assertIn(second,state(a.world)['quests'])
                a.commit_export_selection([sid]);ex.refresh();ex.tree.selection_set(sid);ex.update_actions();self.assertTrue(ex.remove_btn.instate(['!disabled']))
                with patch('ftt.gameplay.gameplay_studio.messagebox.askyesno',return_value=True):ex.remove_selected()
                self.assertNotIn(second,state(a.world)['quests']);self.assertNotIn(sid,a.world.export_exclusions);self.assertFalse(ex.tree.exists(sid));self.assertFalse(ex.story_tree.exists(sid));self.assertFalse(st.dirty())
                a.undo_action();self.assertIn(second,state(a.world)['quests']);self.assertIn(sid,a.world.export_exclusions);self.assertEqual(ex.tree.set(sid,'include'),'☐')
                a.redo_action();self.assertNotIn(second,state(a.world)['quests']);self.assertNotIn(sid,a.world.export_exclusions)
                # A real quest's attached script cannot be removed from Contents.
                s=deepcopy(state(a.world));q=s['quests'][first];q.pop('background_script');q['edid']='FTT_RealQuest';q['stages']=[{'index':10,'text':'Stage','flag':0}];a.commit_narrative(s,a.world.project_characters,'Actual quest');a.workflows.refresh();ex.tree.selection_set(iid);ex.update_actions();self.assertTrue(ex.remove_btn.instate(['disabled']));self.assertFalse(ex.remove_selected());self.assertIn(first,state(a.world)['quests'])
            finally:a.destroy()
