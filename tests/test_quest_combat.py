import unittest,os
from copy import deepcopy
from unittest.mock import patch
from core import World,export,walk,fid,fields
from narrative import allocate
from ftt.narrative.quest_sequence import build_sequence,DEFEAT,MODES,target_issue
from ftt.narrative.quest_actions import compile_topic,parse_source
from ftt.narrative.quest_stage_graph import edges,warnings
from ftt.narrative.quest_rewards import plan
from ftt.actors.npc_events import update
import test_quest_journeys

class CombatTests(unittest.TestCase):
    def setUp(self):
        f=self.f=test_quest_journeys.JourneyTests();f.setUp();self.addCleanup(f.doCleanups);self.w=f.w;self.m=f.m;self.n=f.n;self.enemy,self.other=f.targets
    def task(self,n):return dict(mode=DEFEAT,npc=n,objective='Defeat target')
    def report(self,n=None):return dict(mode=MODES[0],npc=n or self.n,objective='Report',choice='Done.',response='Thanks.')
    def build(self,steps):return build_sequence(self.w,'Bounty',self.n,'Help?','Yes.',steps,25,50,master=self.m)
    def test_guarded_poll_and_export(self):
        update(self.w.narrative,self.enemy,'OnLoad',[dict(kind='Award XP',index=1)])
        before=deepcopy(self.w.narrative);s,k=self.build([self.task(self.enemy),self.task(self.other),self.report()]);self.assertEqual(before,self.w.narrative);self.assertEqual(s['npcs'],before['npcs']);q=s['quests'][k];src,result=compile_topic(q['script'],s,scope=k);self.assertEqual(parse_source(src,s,scope=k),q['script']['actions']);self.assertIn(f'FTT_Npc_{int(self.enemy):06x}.GetDead == 1',src);self.assertIn('GetStageDone',src);self.assertLess(src.index('== 20'),src.index('== 10'));self.assertEqual([(e.source,e.target) for e in edges(s,k) if e.kind=='Quest script'],[(20,30),(10,20)]);self.assertFalse(any('no known' in x for x in warnings(s,k)));self.assertIn(100,plan(q,k,s)[0]);self.assertEqual(q['objectives'][0]['targets'],[self.enemy]);self.w.narrative=s;root=self.f.fixture.f.root;p=root/'combat.ftt';self.w.save(p);w=World.load(p);self.assertEqual(w.narrative,s);out=root/'combat.esp';export(w,self.m,out);rs=list(walk(out.read_bytes()));script=next(r for r in rs if r.typ=='SCPT' and b'GetDead == 1' in r.fields().get('SCTX',b''));refs=[b for t,b in fields(script.data()) if t=='SCRO'];self.assertTrue(script.fields()['SCDA'])
        for target in (self.enemy,self.other):
            actor=next(r for r in rs if r.typ=='ACHR' and r.id&0xffffff==int(target)+1);self.assertTrue(actor.flags&0x400);self.assertIn(fid(actor.id),refs)
    def test_bad_assignments_leave_project_unchanged(self):
        for steps in ([self.task(self.n),self.report()],[self.task(self.enemy)],[self.task(self.enemy),self.task(self.enemy),self.report()],[self.report(self.enemy),self.task(self.enemy),self.report()]):
            before=deepcopy(self.w.narrative)
            with self.assertRaises(ValueError):self.build(steps)
            self.assertEqual(before,self.w.narrative)
        d=self.w.narrative['npcs'][self.enemy];original=deepcopy(d)
        for change in ({'placement':None},{'clone':False},{'stats':{'essential':True}},{'stats':{'respawn':True}},{'companion':{'test':True}}):
            d.clear();d.update(original,**change);self.assertTrue(target_issue(d,self.m));before=deepcopy(self.w.narrative)
            with self.assertRaises(ValueError):self.build([self.task(self.enemy),self.report()])
            self.assertEqual(before,self.w.narrative)
    def test_ui_defeat_task(self):
        from app import App
        from workflows import NARRATIVE
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.f.fixture.f.root/'prefs.json')
        try:
            a.world=self.w;a.game_master=self.m;a.select_workflow(NARRATIVE);a.update();w=a.workflows.narrative_panel.edit('quests').sequence();a.update();w.vars['name'].set('Combat test');w.vars['giver'].set(w.npc_label(self.n));w.advance();w.vars['mode'].set(DEFEAT);w.vars['npc'].set(w.npc_label(self.enemy));w.vars['objective'].set('Defeat target');a.update();self.assertTrue(w.npc_box.winfo_ismapped());self.assertTrue(w.store_task());self.assertEqual(w.steps[0],self.task(self.enemy));w.add_return();w.advance();w.advance();self.assertEqual(w.page,3);self.assertIn('Any cause counts',w.review.get('1.0','end'));w.advance();a.update();self.assertTrue(any(q['name']=='Combat test' for q in self.w.narrative['quests'].values()))
        finally:a.destroy()
