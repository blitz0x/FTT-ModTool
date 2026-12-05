from copy import deepcopy
import os
from unittest.mock import patch
import unittest
from core import export,walk,fields,fid
from ftt.narrative.dialogue_branches import add_branch,Walkthrough
from narrative import validate
import test_narrative

class BranchTests(unittest.TestCase):
    def setUp(self):
        self.f=test_narrative.NarrativeTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.s=self.f.w.narrative;self.q=self.f.q;self.t=self.f.t;self.topics=self.s['quests'][self.q]['topics']
        self.options=[dict(name='Persuade',response='Agreed.',set_stage=20,goodbye=True),dict(name='Try again',response='No.')]
        self.check=dict(kind='Skill / SPECIAL',ref='Speech',op='>=',value=50)
    def test_native_export(self):
        a,b=add_branch(self.s,self.q,self.t,self.options,self.check);validate(self.f.w)
        self.assertEqual(self.topics[a]['conditions'][0][0]['op'],'>=');self.assertEqual(self.topics[b]['conditions'][0][0]['op'],'<')
        self.assertEqual(self.topics[a]['actions'][0]['index'],20);self.assertEqual(self.topics[b]['stage'],10)
        p=self.f.root/'branches.esp';export(self.f.w,self.f.m,p);by={r.id:r for r in walk(p.read_bytes())};base=0x1000000
        self.assertEqual([v for t,v in fields(by[base+int(self.t)+1].data()) if t=='TCLT'],[fid(base+int(a)),fid(base+int(b))]);self.assertIn('SCHR',by[base+int(a)+1].fields())
        self.assertEqual([v[0]&0xe0 for t,v in fields(by[base+int(b)+1].data()) if t=='CTDA'][-1],0x80)
    def test_atomic_bad_stage_or_skill(self):
        baseline=deepcopy(self.s)
        for opts,check in [(self.options,{**self.check,'value':101}),([self.options[0],{**self.options[1],'set_stage':999}],None),([self.options[0],{**self.options[1],'response':''}],None)]:
            with self.assertRaises(ValueError):add_branch(self.s,self.q,self.t,opts,check)
            self.assertEqual(self.s,baseline)
    def test_walkthrough(self):
        a,b=add_branch(self.s,self.q,self.t,self.options);self.topics[b]['choices']=[self.t];before=deepcopy(self.s);w=Walkthrough(self.topics)
        self.assertEqual(w.choices(),[self.t]);w.choose(self.t);self.assertEqual(w.choices(),[a,b]);w.choose(a);self.assertEqual(w.choices(),[]);w.back();w.choose(b);w.choose(self.t);self.assertEqual(w.choices(),[a,b]);w.restart();self.assertEqual(w.choices(),[self.t]);self.assertEqual(before,self.s)
        with self.assertRaises(ValueError):w.choose(a)
    def test_ui_branch_preview_zoom(self):
        from app import App
        from workflows import NARRATIVE
        from ftt.narrative.dialogue_graph_ui import DialogueGraph
        from ftt.narrative.dialogue_branches_ui import BranchDialog,PreviewDialog
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):app=App(self.f.root/'settings.json')
        self.addCleanup(app.destroy);app.world=self.f.w;app.game_master=self.f.m;app.select_workflow(NARRATIVE);app.update();g=DialogueGraph(app.workflows.narrative_panel,self.q,self.t);app.update()
        g.zoom_by(1.2);g.fit_graph();g.create_branch();app.update();d=next(x for x in g.winfo_children() if isinstance(x,BranchDialog));d.mode.set('Skill check');d.forms[0][4].set('20');d.save();app.update();a,b=g.topics[self.t]['choices'];self.assertEqual(g.topics[a]['actions'][0]['index'],20)
        g.preview();app.update();p=next(x for x in g.winfo_children() if isinstance(x,PreviewDialog));p.choose();self.assertEqual(p.walk.choices(),[a,b]);p.choose();self.assertIn('Set stage 20',p.transcript.get('1.0','end'));p.close();g.save();app.update();self.assertEqual(self.f.w.narrative['quests'][self.q]['topics'][self.t]['choices'],[a,b])
    def test_stage_after_parent_action(self):
        from ftt.narrative.dialogue_graph import warnings
        self.topics[self.t]['actions']=[dict(kind='Set stage',quest=self.q,index=20)]
        a,b=add_branch(self.s,self.q,self.t,self.options)
        self.assertEqual(self.topics[a]['stage'],20);self.assertEqual(self.topics[b]['stage'],20)
        self.assertEqual(warnings(self.topics,self.q),[])
        self.topics[b]['stage']=10;self.assertTrue(any('Different required stages' in w for w in warnings(self.topics,self.q)))
