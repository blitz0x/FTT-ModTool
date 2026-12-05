import unittest,os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from ftt.gameplay.gameplay_debugger import analyze,Walkthrough
from ftt.gameplay.gameplay_examples import EXAMPLES,build
from narrative import state

class DebuggerTests(unittest.TestCase):
    def test_warnings_and_unreachable(self):
        rows,idx,edges,label,issues=analyze('', 'Player.AddItem Caps001 211\nReturn\nRewardXP 20')
        self.assertEqual([(i.node,i.title) for i in issues],[(0,'Possible repeated effect'),(2,'Unreachable node')])
        w=Walkthrough(rows,edges);w.run();self.assertEqual(w.current,'end');self.assertNotIn(2,[k for k,_ in w.trace])
        self.assertFalse(analyze('', 'If X == 1')[2]);self.assertEqual(analyze('', 'If X == 1')[4][0].severity,'error')
    def test_managed_templates(self):
        for e in EXAMPLES:
            if '{actor}' in e.action:continue
            with self.subTest(e=e.key):
                d,b=build(e);rows,idx,edges,label,issues=analyze(d,b)
                self.assertTrue(edges);self.assertFalse([i for i in issues if i.severity=='warning'])
    def test_branches(self):
        d,b=build(next(e for e in EXAMPLES if e.key=='branch'));r,_,edges,_,_=analyze(d,b);w=Walkthrough(r,edges);w.run();k=w.current;self.assertEqual(set(w.choices),{'True','False'});self.assertFalse(w.step());w.step('True');w.run();self.assertEqual(w.current,'end');self.assertIn('Player.AddItem',r[w.trace[2][0]]);w.reset();w.run();self.assertEqual(w.current,k);w.step('False');w.run();self.assertTrue(any('RewardXP' in r[i] for i,_ in w.trace if isinstance(i,int)));self.assertFalse(any('Player.AddItem' in r[i] for i,_ in w.trace if isinstance(i,int)))
    def test_attached(self):
        self.assertFalse(analyze('','Player.AddItem Caps001 2',True)[-1]);self.assertTrue(analyze('','Player.MoveTo Destination',True)[-1])
    def test_ui_read_only(self):
        from app import App
        from ftt.gameplay.gameplay_studio import open_studio
        with TemporaryDirectory() as d,patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            a=App(Path(d)/'settings.json')
            try:
                a.update();s=open_studio(a);a.update();s.load_example(next(e for e in EXAMPLES if e.key=='branch'));a.update();draft=s.draft();old=state(a.world);w=s.visual.open_debugger();a.update();self.assertTrue(w.valid);w.advance(run=True);self.assertFalse(w.true_button.instate(['disabled']));w.advance('True');w.advance(run=True);self.assertEqual(w.walk.current,'end');w.restart();self.assertEqual(w.walk.current,'start');w.close();self.assertEqual(draft,s.draft());self.assertEqual(old,state(a.world))
                s.body.delete('1.0','end');s.body.insert('1.0','Player.AddItem Caps001 211');s.visual.refresh();self.assertIn(0,s.visual.graph.debug_warnings);w=s.visual.open_debugger();a.update();self.assertTrue(w.valid);w.tabs.select(1);w.findings.selection_set('0');w.finding_selected();w.locate();a.update();self.assertEqual(s.visual.graph.selection,0);self.assertEqual(state(a.world),old)
            finally:a.destroy()
    def test_attached_window_and_grab(self):
        from test_object_events import ObjectEventTests
        from app import App
        from ftt.gameplay.gameplay_studio import open_studio
        from object_events import update
        from ftt.narrative.quest_actions import parse_source
        f=ObjectEventTests();f.setUp();self.addCleanup(f.doCleanups)
        update(state(f.w),f.key,'OnActivate',parse_source('Player.AddItem Caps001 283',state(f.w)))
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        try:
            a.world=f.w;a.game_master=f.m;s=open_studio(a);s.show('Script attachments');a.update();s.object_tree.selection_set(f.key);ed=s.open_object_events();g=ed.edit_graph();a.update();before=g.draft();w=g.visual.open_debugger();a.update();self.assertTrue(w.valid);self.assertEqual(w.grab_current(),w);w.advance(run=True);self.assertEqual(w.walk.current,'end');w.close();self.assertEqual(g.grab_current(),g);self.assertEqual(before,g.draft());self.assertFalse(g.dirty())
        finally:a.destroy()
    def test_invalid_draft_disables_walkthrough(self):
        from app import App
        from ftt.gameplay.gameplay_studio import open_studio
        with TemporaryDirectory() as d,patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            a=App(Path(d)/'settings.json')
            try:
                s=open_studio(a);s.body.insert('1.0','If X == 1');s.visual.refresh();a.update();w=s.visual.open_debugger();a.update();self.assertFalse(w.valid);self.assertTrue(w.step_button.instate(['disabled']));self.assertTrue(w.run_button.instate(['disabled']));self.assertTrue(w.issues);w.close()
            finally:a.destroy()
