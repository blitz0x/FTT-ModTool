import unittest
from copy import deepcopy
from unittest.mock import patch
from pathlib import Path
import test_quest_starters
from interiors import new_cell
from ftt.narrative.quest_sequence import VISIT

class DraftTests(unittest.TestCase):
    def setUp(self):
        f=test_quest_starters.StarterTests();f.setUp();self.addCleanup(f.doCleanups);self.a,self.p=f.app();self.world=f.w
        self.a.project=Path(self.a.preferences_path).with_name('Drafts.ftt')
        self.old=deepcopy(self.world.narrative)
    def test_basic_roundtrip_and_commit(self):
        w=self.p.edit('quests');w.fields['name'].set('Recovered quest');w.fields['response'].delete('1.0','end');w.fields['response'].insert('1.0','Recovered dialogue');w.rewards=[(0x999,2)];self.assertTrue(w.draft_controls.save());path=w.draft_controls.path;w.destroy()
        self.assertEqual(self.world.narrative,self.old);w=self.p.edit('quests')
        with patch('wizard_drafts.messagebox.askyesno',return_value=True):self.assertTrue(w.draft_controls.resume())
        self.assertEqual(w.get('response'),'Recovered dialogue');self.assertEqual(w.rewards,[(0x999,2)]);self.assertEqual(w.page,0)
        w.save(open_graph=False);self.assertFalse(path.exists());self.assertTrue(any(q['name']=='Recovered quest' for q in self.world.narrative['quests'].values()))
    def test_sequence_preserves_unfinished_task_and_destinations(self):
        cell=new_cell(self.world,'Draft site');self.world.interiors.append(cell);w=self.p.edit('quests').sequence();w.vars['name'].set('Journey draft');w.vars['mode'].set(VISIT);w.vars['destination'].set(next(iter(w.destinations)));w.vars['objective'].set('Visit');self.assertTrue(w.store_task());w.vars['objective'].set('Unfinished conversation');self.assertTrue(w.draft_controls.save());w.destroy();w=self.p.edit('quests').sequence()
        with patch('wizard_drafts.messagebox.askyesno',return_value=True):self.assertTrue(w.draft_controls.resume())
        self.assertEqual(w.steps[0]['destination'],next(iter(w.destinations.values())));self.assertEqual(w.get('objective'),'Unfinished conversation');self.assertEqual(w.page,0);self.assertEqual(self.world.narrative,self.old)
    def test_branch_and_scope(self):
        parent=self.p.edit('quests');w=parent.branch_templates();label=next(iter(w.npcs));w.vars['giver'].set(label);w.task_vars[0]['npc'].set(label);w.task_vars[0]['objective'].set('Custom route');self.assertTrue(w.draft_controls.save());path=w.draft_controls.path;w.close();w=parent.branch_templates()
        with patch('wizard_drafts.messagebox.askyesno',return_value=True):self.assertTrue(w.draft_controls.resume())
        self.assertEqual(w.task_vars[0]['objective'].get(),'Custom route');self.assertEqual(len(w.steps_ui.labels),5);self.a.project=Path(self.a.preferences_path).with_name('Other.ftt');self.assertFalse(w.draft_controls.save());self.assertTrue(path.exists());w.close();parent.destroy()
