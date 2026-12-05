import os,unittest
from copy import deepcopy
from unittest.mock import patch
from core import World,export,walk
from ftt.narrative.quest_branch_templates import TEMPLATES,template,build_branch
from ftt.narrative.quest_stage_graph import edges,warnings
from ftt.narrative.quest_rewards import plan,payment
from ftt.narrative.quest_actions import compile_topic
import test_quest_inventory

class BranchTemplateTests(unittest.TestCase):
    def setUp(self):
        f=self.fixture=test_quest_inventory.InventoryQuestTests();f.setUp();self.addCleanup(f.doCleanups);self.w=f.w;self.m=f.m;self.n=f.f.n
    def prepared(self,name):
        p=template(name);p['giver']=self.n
        for t in p['tasks']:t['npc']=self.n
        return p
    def test_all_templates_export(self):
        original=deepcopy(self.w.narrative)
        for i,name in enumerate(TEMPLATES):
            with self.subTest(name=name):
                self.w.narrative=deepcopy(original);p=self.prepared(name);s,k=build_branch(self.w,p,self.m);self.assertEqual(self.w.narrative,original)
                q=s['quests'][k];self.assertEqual({(e.source,e.target) for e in edges(s,k)},{(0,10),(10,20),(10,40),(20,30),(30,60),(40,50),(50,60),(60,100)})
                self.assertEqual(len(q['objectives']),6);self.assertEqual(payment(q,k),(p['xp'],p['caps']));st,ts=plan(q,k,s);self.assertIn(100,st)
                for tid,d in q['topics'].items():
                    rows=ts.get(tid,d)['actions'];self.assertEqual(rows[0]['kind'],'If');src,_=compile_topic({'actions':rows},s);self.assertIn('GetStage ',src);self.assertIn('GetStageDone ',src)
                    if d['stage']!=60:self.assertEqual(len([r for r in rows if r['kind']=='Show objective']),1)
                self.assertFalse(any('no known' in x for x in warnings(s,k)))
                self.w.narrative=s;path=self.fixture.f.root/f'branch{i}.json';self.w.save(path);w=World.load(path);self.assertEqual(w.narrative,s);out=self.fixture.f.root/f'branch{i}.esp';export(w,self.m,out);self.assertTrue(any(r.typ=='QUST' and r.id&0xffffff==int(k) for r in walk(out.read_bytes())))
    def test_invalid_assignment_and_duplicate_choices(self):
        p=self.prepared(next(iter(TEMPLATES)));p['tasks'][1]['npc']=None;self.assertRaises(ValueError,build_branch,self.w,p,self.m);p['tasks'][1]['npc']=self.n;p['branches'][1]['choice']=p['branches'][0]['choice'];self.assertRaises(ValueError,build_branch,self.w,p,self.m)
    def test_ui_review_and_create(self):
        from app import App
        from workflows import NARRATIVE
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.fixture.f.root/'prefs.json')
        try:
            a.world=self.w;a.game_master=self.m;a.select_workflow(NARRATIVE);a.update();panel=a.workflows.narrative_panel;parent=panel.edit('quests');w=parent.branch_templates();a.update();self.assertFalse(w.review_paths());self.assertIn('quest giver',w.status.get());label=w.labels[self.n];w.vars['giver'].set(label)
            for t in w.task_vars:t['npc'].set(label)
            self.assertTrue(w.review_paths());self.assertIn('ROUTE B',w.review.cget('text'));w.geometry('800x600');a.update();self.assertTrue(w.create.winfo_viewable());self.assertTrue(w.submit());a.update();self.assertTrue(any(q['name']==next(iter(TEMPLATES)) for q in self.w.narrative['quests'].values()))
        finally:a.destroy()
