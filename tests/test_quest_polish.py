import unittest
from copy import deepcopy
from unittest.mock import patch
import test_quest_starters
from window_size_fixture import set_size
from ftt.narrative.quest_builder_ui import task_hint

class QuestPolishTests(unittest.TestCase):
    def setUp(self):
        self.fixture=test_quest_starters.StarterTests();self.fixture.setUp();self.addCleanup(self.fixture.doCleanups);self.a,self.p=self.fixture.app();self.w=self.p.edit('quests');self.a.update()
    def test_template_card_applies_and_retains_edits_on_cancel(self):
        w=self.w;w.fields['name'].set('My delivery');w.choose_starter('Courier / delivery');self.assertEqual(w.get('target'),'Deliver supplied items');self.assertEqual(w.get('name'),'My delivery');self.assertIn('receives',w.target_hint.cget('text'));self.assertIn('My delivery',w.summary_labels['name'].cget('text'))
        w.fields['objective'].set('My own objective');old=deepcopy(w.template_snapshot)
        with patch('tkinter.messagebox.askyesno',return_value=False):w.choose_starter('Scavenger / collection')
        self.assertEqual(w.get('starter'),'Courier / delivery');self.assertEqual(w.get('objective'),'My own objective');self.assertEqual(w.template_snapshot,old)
        with patch('tkinter.messagebox.askyesno',return_value=True):w.choose_starter('Scavenger / collection')
        self.assertEqual(w.get('target'),'Collect items');self.assertIn('finds',w.target_hint.cget('text'))
    def test_validation_and_resize(self):
        w=self.w;w.fields['name'].set('Supplies');w.choose_starter('Scavenger / collection');w.item_ids['task_item']=0x999;w.fields['task_count'].set('oops');w.next_page();self.assertEqual(w.page,0);self.assertIn('whole number',w.status.get());w.fields['task_count'].set('3');w.next_page();self.assertEqual(w.page,1);self.assertEqual(float(w.progress['value']),2);set_size(w,'670x540');self.assertFalse(w.summary_panel.winfo_manager());set_size(w,'980x760');self.assertTrue(w.summary_panel.winfo_manager());w.next_page();w.next_page();w.fields['xp'].set('no');w.next_page();self.assertEqual(w.page,3);self.assertIn('Experience reward',w.status.get());w.fields['xp'].set('100');w.next_page();self.assertEqual(w.page,4);self.assertIn('Validation passed',w.review_text.get('1.0','end'))
    def test_multi_step_guidance(self):
        w=self.w.sequence();w.vars['name'].set('Journey');w.advance();self.assertEqual(w.page,1);self.assertIn('speaks',w.task_hint.cget('text'));w.vars['mode'].set('Visit interior');self.assertIn('automatically',w.task_hint.cget('text'));w.vars['mode'].set('Talk to NPC');w.add_return();w.advance();self.assertEqual(w.page,2)
