"""Regression guards for the NPC and quest wizard responsiveness pass."""
import os
import unittest
from copy import deepcopy
from unittest.mock import patch
import test_narrative
import test_npc_design
from narrative import state, validate, clone_parts
from ftt.actors.npc_design import armor_browse_metadata, armor_catalog

class CatalogTests(unittest.TestCase):
    def setUp(self):
        f=test_npc_design.NPCDesignTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f
    def test_clothing_browse_cache_is_per_index_and_gender(self):
        m=self.f.m
        with patch('ftt.actors.npc_design.armor_catalog',wraps=armor_catalog) as scan:
            female=armor_browse_metadata(m,True)
            self.assertIs(armor_browse_metadata(m,True),female)
            armor_browse_metadata(m,False)
            self.assertEqual(scan.call_count,2)
            m.npc_armor=dict(m.npc_armor)
            self.assertIsNot(armor_browse_metadata(m,True),female)
            self.assertEqual(scan.call_count,3)
    def test_validation_never_scans_all_armor_or_trusts_ui_cache(self):
        m=self.f.m;d=self.f.d
        armor_browse_metadata(m,True)
        with patch('ftt.actors.npc_design.armor_catalog',side_effect=AssertionError('Full catalog scan during validation')):
            clone_parts(m.npc_records[d['base']],d,m)
            del m.npc_armor[d['outfit'][0]]
            with self.assertRaisesRegex(ValueError,'missing or incompatible'):
                clone_parts(m.npc_records[d['base']],d,m)

class WizardTests(unittest.TestCase):
    def setUp(self):
        f=test_narrative.NarrativeTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f
        from app import App
        from workflows import NARRATIVE
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):self.a=App(f.root/'settings.json')
        self.addCleanup(self.a.destroy);self.a.world=f.w;self.a.game_master=f.m;self.a.select_workflow(NARRATIVE);self.a.update();self.panel=self.a.workflows.narrative_panel
    def test_quest_commit_and_undo_dont_redraw_world(self):
        a=self.a;p=self.panel;s=deepcopy(state(a.world));s['quests'][self.f.q]['name']='Updated name'
        npc=p.trees['npcs'];npc.selection_set(self.f.n);npc.focus(self.f.n);a.update()
        with patch.object(a.locations,'refresh',side_effect=AssertionError('Unnecessary location refresh')),patch.object(a.locations.npcs,'redraw',side_effect=AssertionError('Unnecessary redraw')),patch.object(npc,'delete',side_effect=AssertionError('Unnecessary tree delete')),patch.object(npc,'insert',side_effect=AssertionError('Unnecessary tree insert')):
            p.commit(s,'Rename quest',a.world);a.undo_action();a.redo_action()
        self.assertEqual(npc.selection(),(self.f.n,));self.assertEqual(npc.focus(),self.f.n)
        self.assertEqual(p.trees['quests'].item(self.f.q,'text'),'Updated name')
        self.assertTrue(a._narrative_autosave_pending)
    def test_quest_wizard_validates_once_and_preserves_validation(self):
        a=self.a;p=self.panel;d=p.edit('quests');d.fields['name'].set('New quest')
        with patch('ftt.narrative.quest_builder.validate',side_effect=AssertionError('Duplicate builder validation')),patch('narrative_ui.validate',wraps=validate) as check,patch('ftt.narrative.quest_actions.pending',side_effect=AssertionError('Duplicate dialogue compilation')):
            d.save(open_graph=False)
            self.assertEqual(check.call_count,1)
            p.update_actions('quests');p.update_actions('quests')
        self.assertTrue(any(q['name']=='New quest' for q in state(a.world)['quests'].values()))
        before=deepcopy(state(a.world));bad=deepcopy(before);bad['quests'][self.f.q]['priority']=101
        with self.assertRaisesRegex(ValueError,'Invalid quest settings'):p.commit(bad,'Invalid',a.world)
        self.assertEqual(state(a.world),before)
    def test_npc_change_still_refreshes_world(self):
        a=self.a;s=deepcopy(state(a.world));s['npcs'][self.f.n]['name']='New name'
        with patch.object(a.locations,'refresh',wraps=a.locations.refresh) as refresh,patch.object(a.locations.npcs,'redraw',wraps=a.locations.npcs.redraw) as redraw:
            self.panel.commit(s,'Rename NPC',a.world)
            refresh.assert_called_once();redraw.assert_called_once()
