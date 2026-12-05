import unittest
from copy import deepcopy
from ftt.narrative.quest_studio_ui import catalog
from ftt.narrative.quest_visuals import template_diagram, native_diagram, stage_card, transition_label
from ftt.narrative.quest_stage_graph import edges
import test_quest_stage_graph

class QuestVisualTests(unittest.TestCase):
    def test_templates(self):
        for row in catalog():
            cards,links,layout=template_diagram(row)
            self.assertEqual({c.key for c in cards},set(layout))
            self.assertTrue(all(a in layout and b in layout for a,b in links))
            if row.kind=='branch':
                self.assertEqual(len(cards),10)
                self.assertIn(('a1','report'),links)
                self.assertIn(('b1','report'),links)
    def test_native_preview_and_edit(self):
        import os
        from unittest.mock import patch
        from app import App
        from workflows import NARRATIVE
        f=test_quest_stage_graph.StageGraphTests();f.setUp();self.addCleanup(f.doCleanups)
        cards,links,layout=native_diagram(f.s,f.k)
        self.assertEqual(set(links),{(0,10),(10,20),(20,30),(30,100)})
        self.assertEqual(stage_card(f.s['quests'][f.k],10).title,'Speak to contact')
        self.assertIn('Talk to ',transition_label(f.s,f.k,edges(f.s,f.k)[0]))
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(f.fixture.f.root/'prefs.json')
        try:
            a.world=f.w;a.game_master=f.m;a.select_workflow(NARRATIVE);a.update();p=a.workflows.narrative_panel;p.refresh();p.trees['quests'].selection_set(f.k);a.update()
            self.assertIn(10,p.quest_preview.keys.values());g=p.stage_graph(10);a.update();self.assertEqual(g.selected,10)
            g.journal.set('Saved by selecting a different step');self.assertTrue(g.select(20));self.assertEqual(f.w.narrative,f.s)
            g.journal.set('');self.assertFalse(g.select(30));self.assertEqual(g.selected,20)
            g.journal.set('Saved directly by Save to project');self.assertTrue(g.save());a.update()
            rows={r['index']:r for r in f.w.narrative['quests'][f.k]['stages']}
            self.assertEqual(rows[10]['text'],'Saved by selecting a different step');self.assertEqual(rows[20]['text'],'Saved directly by Save to project')
            d=p.open_graph('quests');a.update();d.stage_box.current(d.stage_ids.index('20'));d.choose_stage();self.assertEqual(d.stage.get(),'20');d.destroy()
        finally:a.destroy()
