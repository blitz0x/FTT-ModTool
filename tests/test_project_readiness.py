import unittest
from copy import deepcopy
from unittest.mock import patch
from ftt.projects.project_readiness import inspect,format_report
from ftt.narrative.quest_builder import build
import test_narrative

class ReadinessTests(unittest.TestCase):
    def setUp(self):
        self.f=f=test_narrative.NarrativeTests();f.setUp();self.addCleanup(f.doCleanups)
        self.w=f.w;self.m=f.m
    def test_rehearsal_uses_full_archive_without_mutating_project(self):
        before=deepcopy(self.w.__dict__);files=set(self.f.root.iterdir())
        result=inspect(self.w,self.m,rehearse=True)
        self.assertFalse([x for x in result['issues'] if x['level']=='Error'],result)
        self.assertTrue(result['build']['plugin'].endswith('.esp'))
        self.assertEqual(result['build']['records']['NPC_'],1)
        self.assertEqual(before,self.w.__dict__);self.assertEqual(files,set(self.f.root.iterdir()))
        self.assertIn('Full archive rehearsal: passed',format_report(result))
    def test_missing_master_and_structure(self):
        self.assertIsNone(inspect(self.w,rehearse=True)['build'])
        self.w.narrative['npcs'].clear();r=inspect(self.w,self.m,rehearse=True)
        self.assertEqual(r['issues'][0]['level'],'Error');self.assertIsNone(r['build'])
    def test_unplaced_and_graph_warnings(self):
        self.w.narrative['npcs'][self.f.n]['placement']=None
        self.w.narrative['quests'][self.f.q]['topics'][self.f.t]['top_level']=False
        r=inspect(self.w,self.m);text=format_report(r)
        self.assertIn('unplaced',text);self.assertIn('Unreachable',text)
        self.assertIn('Completion stage 20 has no authored',text)
        self.assertIsNone(r['build'])
    def test_guided_rewards_and_checklist(self):
        s,q=build(self.w,'Reward test',self.f.n,'Speak','Help?','Yes','Done','Thanks',125,master=self.m,markers=True)
        self.w.narrative=s;r=inspect(self.w,self.m,rehearse=True);self.assertIsNotNone(r['build'],r)
        self.assertIn('125 XP / 0 caps',format_report(r));self.assertIn('Stage-script payment',format_report(r));self.assertTrue(any('before and after' in t for t in r['checklist']))
        self.assertTrue(any('compass' in t for t in r['checklist']))
    def test_export_error_is_reported(self):
        with patch('core.export_archive',side_effect=ValueError('Missing test master')):r=inspect(self.w,self.m,rehearse=True)
        self.assertIsNone(r['build']);self.assertTrue(any(x['level']=='Error' and 'Missing test master' in x['message'] for x in r['issues']))
    def test_ui_refresh_and_navigation(self):
        from app import App
        from workflows import NARRATIVE
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.m;a.select_workflow(NARRATIVE);a.update()
        p=a.workflows.narrative_panel;win=p.readiness();a.update()
        self.assertTrue(win.tree.get_children());win.refresh(True);self.assertIsNotNone(win.result['build'])
        row=next(str(i) for i,r in enumerate(win.result['issues']) if r['kind']=='quests');win.tree.selection_set(row)
        with patch.object(p,'edit') as edit:win.open_selected();edit.assert_called_once_with('quests',self.f.q)
        win.copy();self.assertIn('Project readiness',win.clipboard_get());win.destroy()
