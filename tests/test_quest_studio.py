import unittest
from copy import deepcopy
from ftt.narrative.quest_studio_ui import catalog,QuestGallery
from ftt.narrative.quest_builder_ui import QuestBuilder
from ftt.narrative.quest_sequence_ui import SequenceWizard
from ftt.narrative.quest_branch_templates_ui import BranchWizard
from narrative import state
import test_quest_starters

class QuestStudioTests(unittest.TestCase):
    def setUp(self):
        self.fixture=test_quest_starters.StarterTests();self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        self.a,self.p=self.fixture.app();self.g=self.p.new_quest();self.a.update()
    def choose(self,name):
        g=self.g;g.category.set('All templates');g.search.set('');key=next(k for k,v in g.entries.items() if v.name==name);g.tree.selection_set(key);g.select();return g.launch()
    def test_catalog_search_and_cancel(self):
        g=self.g;self.assertEqual(len(catalog()),18);self.assertEqual(len(g.tree.get_children()),18);g.category.set('Combat');self.assertEqual(len(g.tree.get_children()),3);g.search.set('nonexistent');self.assertEqual(len(g.tree.get_children()),0);self.assertEqual(str(g.launch_button['state']),'disabled');g.search.set('bounty');self.assertEqual(len(g.tree.get_children()),2);self.assertIs(g,self.p.new_quest());g.destroy()
    def test_basic_commit_and_overview(self):
        old=set(state(self.a.world)['quests']);w=self.choose('Conversation / introduction');self.assertIsInstance(w,QuestBuilder);w.fields['name'].set('Gallery conversation');w.save(open_graph=False);self.a.update();self.assertFalse(self.g.winfo_exists());key=(set(state(self.a.world)['quests'])-old).pop();self.p.trees['quests'].selection_set(key);self.p.update_actions('quests');self.assertIn('Gallery conversation',self.p.quest_summary.get());self.assertFalse(self.p.stage_graph_button.instate(['disabled']));self.assertFalse(self.p.quest_dialogue_button.instate(['disabled']))
    def test_branch_cancel_returns_and_selected_template(self):
        old=deepcopy(state(self.a.world));w=self.choose('Two leads');self.assertIsInstance(w,BranchWizard);self.assertEqual(w.loaded_template,'Two leads');w.close();self.a.update();self.assertTrue(self.g.winfo_exists());self.assertEqual(self.g.state(),'normal');self.assertEqual(state(self.a.world),old)
    def test_sequence_selected_and_cancel(self):
        w=self.choose('The investigation');self.assertIsInstance(w,SequenceWizard);self.a.update();picker=next(x for x in w.winfo_children() if x.winfo_class()=='Toplevel');self.assertEqual(picker.title(),'Multi-step quest templates');
        def descendants(widget):
            for c in widget.winfo_children():yield c;yield from descendants(c)
        from tkinter import ttk
        self.assertTrue(any(isinstance(c,ttk.Combobox) and c.get()=='The investigation' for c in descendants(picker)));picker.destroy();w.destroy();self.a.update();self.assertTrue(self.g.winfo_exists())
    def test_compact_layout_and_editor_handoff(self):
        from window_size_fixture import set_size
        g=self.g;set_size(g,'680x480');self.a.update();self.assertTrue(g.launch_button.winfo_viewable());self.assertGreater(g.launch_button.winfo_width(),60);self.assertLessEqual(g.launch_button.winfo_rooty()+g.launch_button.winfo_height(),g.winfo_rooty()+g.winfo_height());self.assertGreater(g.tree.winfo_width(),170)
        w=self.choose('Conversation / introduction');child=w.sequence();self.a.update();self.assertIs(g.active_editor,child);child.destroy();self.a.update();self.assertEqual(g.state(),'normal')
