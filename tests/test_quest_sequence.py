import unittest,os
from copy import deepcopy
from unittest.mock import patch
import test_quest_inventory
from ftt.narrative.quest_sequence import build_sequence,MODES
from ftt.narrative.quest_rewards import plan,payment
from core import World,export,walk

class SequenceTests(unittest.TestCase):
    def setUp(self):
        f=test_quest_inventory.InventoryQuestTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f;self.w=f.w;self.m=f.m;self.n=f.f.n
    def task(self,mode=MODES[0],**kw):return dict(mode=mode,npc=self.n,objective='Speak to contact',choice='Done?',response='Thanks.',**kw)
    def test_sequence_export(self):
        old=deepcopy(self.w.narrative);s,k=build_sequence(self.w,'Journey',self.n,'Help?','Yes.',[self.task(),self.task(MODES[2],item=0x999,count=2),self.task(MODES[1],item=0x998,count=1)],100,69,(),self.m);self.assertEqual(old,self.w.narrative);q=s['quests'][k];self.assertEqual([r['index'] for r in q['stages']],[10,20,30,100]);self.assertEqual([d['stage'] for d in q['topics'].values()],[0,10,20,30]);self.assertEqual(payment(q,k),(100,69));stages,topics=plan(q,k,s);self.assertEqual([r['kind'] for r in stages[100]['actions']],['Award XP','Give item']);self.assertEqual([r['kind'] for r in next(iter(topics.values()))['actions']],['If','Take item','Complete objective','Set stage','EndIf']);self.assertEqual([r['kind'] for r in list(q['topics'].values())[2]['actions']],['If','Take item','Complete objective','Set stage','Show objective','EndIf']);self.w.narrative=s;p=self.f.f.root/'sequence.json';self.w.save(p);w=World.load(p);self.assertEqual(w.narrative,s);out=self.f.f.root/'sequence.esp';export(w,self.m,out);self.assertTrue(any(r.typ=='QUST' and r.id&0xffffff==int(k) for r in walk(out.read_bytes())))
    def test_no_reward_final_item(self):
        s,k=build_sequence(self.w,'Journey',self.n,'Help?','Yes.',[self.task(MODES[1],item=0x999,count=1)],0,0,(),self.m);stages,topics=plan(s['quests'][k],k,s);self.assertFalse(stages);self.assertEqual(next(iter(topics.values()))['actions'][1]['kind'],'Take item')
    def test_visit_sequence(self):
        from interiors import new_cell
        from ftt.narrative.quest_actions import compile_topic
        c=new_cell(self.w,'Room');self.w.interiors.append(c);s,k=build_sequence(self.w,'Visit',self.n,'Help?','Yes.',[dict(mode=MODES[3],objective='Visit room',destination=['interior',0,c['slot']]),self.task()],100,69,(),self.m);q=s['quests'][k];self.assertEqual([d['stage'] for d in q['topics'].values()],[0,20]);src,_=compile_topic(q['script'],s,scope=k);self.assertIn('Player.GetInCell '+c['edid'],src);self.assertTrue(q['objectives'][0]['targets']);self.assertEqual(payment(q,k),(100,69));self.w.narrative=s;out=self.f.f.root/'visit.esp';export(self.w,self.m,out);self.assertTrue(any(r.typ=='SCPT' for r in walk(out.read_bytes())))
    def test_ui(self):
        from app import App
        from workflows import NARRATIVE
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.f.f.root/'prefs.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.m;a.select_workflow(NARRATIVE);a.update();p=a.workflows.narrative_panel
        d=p.edit('npcs');a.update();self.assertTrue(d.guided);d.guide_show(1);self.assertEqual(d.npc_tabs.select(),d.guided_tabs[1]);d.toggle_guide();self.assertFalse(d.guided);d.destroy()
        w=p.edit('quests');a.update();self.assertEqual(w.page,0);w.fields['target'].set('Collect items');w.show_page(1);w.show_page(0);self.assertEqual(w.page,0);w=w.sequence();a.update();w.vars['name'].set('Multi');w.advance();self.assertEqual(w.page,1);w.vars['objective'].set('Speak');w.store_task();self.assertEqual(len(w.steps),1);w.vars['objective'].set('Return');w.store_task();w.advance();w.advance();self.assertEqual(w.page,3);w.advance();a.update();self.assertTrue(any(q['name']=='Multi' for q in self.w.narrative['quests'].values()))
