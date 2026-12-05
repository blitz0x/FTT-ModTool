import unittest, os
from copy import deepcopy
from unittest.mock import patch
from ftt.narrative.quest_sequence import build_sequence,MODES,VISIT
from ftt.narrative.quest_stage_graph import edges, warnings, positions, put_stage, add_transition, scan, exact_stage, remove_stage
from ftt.narrative.quest_actions import compile_topic
from core import World,export,walk
from interiors import new_cell
import test_quest_inventory

class StageGraphTests(unittest.TestCase):
    def setUp(self):
        f=self.fixture=test_quest_inventory.InventoryQuestTests();f.setUp();self.addCleanup(f.doCleanups);self.w=f.w;self.m=f.m;self.n=f.f.n
        c=new_cell(self.w,'Room');self.w.interiors.append(c)
        task=dict(mode=MODES[0],npc=self.n,objective='Speak to contact',choice='Done?',response='Thanks.')
        self.s,self.k=build_sequence(self.w,'Graph journey',self.n,'Help?','Yes.',[task,dict(mode=VISIT,objective='Visit room',destination=['interior',0,c['slot']]),task],100,0,master=self.m)
        self.w.narrative=self.s
    def test_existing_paths(self):
        es=edges(self.s,self.k);self.assertEqual({(e.source,e.target) for e in es},{(0,10),(10,20),(20,30),(30,100)});self.assertFalse(warnings(self.s,self.k));self.assertEqual(set(positions(self.s,self.k)),{0,10,20,30,100})
    def test_branches_native_export_and_reload(self):
        before=deepcopy(self.s);s=put_stage(self.w,self.s,self.k,40,'Alternative report',0,'Deliver a different report',adding=True);s,t=add_transition(self.w,s,self.k,10,40,self.n,'Alternative route?','Go ahead.');s,u=add_transition(self.w,s,self.k,40,100,self.n,'Report.','Thank you.')
        self.assertEqual(before,self.s);self.assertEqual({(e.source,e.target) for e in edges(s,self.k)}-{(e.source,e.target) for e in edges(before,self.k)},{(10,40),(40,100)});self.assertTrue(any('Alternative routes' in w for w in warnings(s,self.k)));d=s['quests'][self.k]['topics'][t];self.assertEqual(d['stage'],10);src,_=compile_topic(d,s);self.assertIn('GetStage ',src);self.assertIn('GetStageDone ',src);self.assertIn('SetStage ',src);self.assertNotIn('RewardXP',src)
        self.w.narrative=s;p=self.fixture.f.root/'graph.json';self.w.save(p);w=World.load(p);self.assertEqual(w.narrative,s);out=self.fixture.f.root/'graph.esp';export(w,self.m,out);self.assertTrue(any(r.typ=='QUST' and r.id&0xffffff==int(self.k) for r in walk(out.read_bytes())))
    def test_invalid_and_unknown(self):
        for a,b in [(30,10),(100,100),(100,110),(10,999)]:self.assertRaises(ValueError,add_transition,self.w,self.s,self.k,a,b,self.n,'A','B')
        self.assertRaises(ValueError,put_stage,self.w,self.s,self.k,10,'Duplicate',0,adding=True)
        row=dict(kind='Set stage',quest=self.k,index=100);self.assertIsNone(scan([row],self.k,None,'Quest script','Q',self.k)[0].source)
        eq=['binary','==',['query','GetStage',self.k,[]],['number','10']];self.assertIsNone(exact_stage(['binary','||',eq,eq],self.k));self.assertIsNone(scan([dict(kind='If',expr=eq),dict(kind='Else'),row,dict(kind='EndIf')],self.k,None,'Quest script','Q',self.k)[0].source)
    def test_remove_unused_only(self):
        s=put_stage(self.w,self.s,self.k,40,'Unused',0,adding=True);s=remove_stage(self.w,s,self.k,40);self.assertEqual(s,self.s);self.assertRaises(ValueError,remove_stage,self.w,self.s,self.k,10)
    def test_ui(self):
        from app import App
        from workflows import NARRATIVE
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.fixture.f.root/'prefs.json')
        try:
            a.world=self.w;a.game_master=self.m;a.select_workflow(NARRATIVE);a.update();panel=a.workflows.narrative_panel;panel.refresh();panel.trees['quests'].selection_set(self.k);a.update();g=panel.stage_graph();a.update();self.assertTrue(g.canvas.find_withtag('node:10'));g.select(10);g.journal.set('Revised journal');self.assertTrue(g.apply());self.assertEqual(self.w.narrative,self.s);g.start_link();self.assertEqual(g.connect,10);g.escape();self.assertIsNone(g.connect);win=g.new_stage();win.fields['index'].set('40');win.fields['text'].set('Alternate');win.submit_stage();a.update();g.select(10);win=g.link_dialog(10,40);win.fields['choice'].set('Other way?');win.fields['response'].set('Yes.');win.submit_transition();a.update();self.assertTrue(any(e.source==10 and e.target==40 for e in edges(g.s,self.k)));self.assertTrue(g.save());a.update();self.assertEqual(self.w.narrative['quests'][self.k]['stages'][0]['text'],'Revised journal')
        finally:a.destroy()
