from copy import deepcopy
from unittest.mock import patch
import os,unittest
from core import export,walk,fields,U,World
from ftt.narrative.quest_actions import compile_topic
from ftt.narrative.quest_outcomes import configure
from ftt.narrative.dialogue_branches import add_branch
import test_quest_inventory

class Outcomes(unittest.TestCase):
    def setUp(self):
        self.fixture=test_quest_inventory.InventoryQuestTests();self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        f=self.fixture.f;self.w=f.w;self.s=f.w.narrative;self.q=f.q;self.t=f.t;self.n=f.n;self.m=self.fixture.m;self.root=f.root
    def configure(self,**kw):
        return configure(self.w,self.s,self.q,10,'An ending.',master=self.m,**kw)
    def test_alternate_endings_and_native_export(self):
        a,b=add_branch(self.s,self.q,self.t,[dict(name='Accept',response='Thanks.'),dict(name='Refuse',response='Farewell.')]);end=self.configure(topic=a,objectives=[10],xp=25,caps=50,rewards=[(0x998,2),(0x998,1)]);fail=self.configure(topic=b,failed=True)
        self.assertNotEqual(end,fail);q=self.s['quests'][self.q];self.assertTrue(q['topics'][a]['goodbye']);self.assertEqual(q['topics'][a]['stage'],10)
        src,result=compile_topic(q['topics'][a],self.s);self.assertIn('GetStage NVFMT_TestQuest == 10',src);self.assertIn('GetStageDone NVFMT_TestQuest '+str(end)+' == 0',src);self.assertIn('Player.AddItem RewardItem 3',src);self.assertIn('RewardXP 25',src);self.assertTrue(result.code)
        p=self.root/'outcome.json';self.w.save(p);self.assertEqual(World.load(p).narrative,self.s)
        out=self.root/'outcome.esp';export(self.w,self.m,out);recs=list(walk(out.read_bytes()));qr=next(r for r in recs if r.typ=='QUST' and r.id&0xffffff==int(self.q));stages={};idx=None
        for tag,data in fields(qr.data()):
            if tag=='INDX':idx=U('<h',data)[0]
            if tag=='QSDT':stages[idx]=data[0]
        self.assertEqual(stages[end],1);self.assertEqual(stages[fail],2);self.assertEqual(stages[20],1)
        info=next(r for r in recs if r.typ=='INFO' and r.id&0xffffff==int(a)+1);self.assertIn('SCDA',info.fields());self.assertEqual(info.fields()['SCDA'],result.code)
    def test_death_failure_and_existing_events(self):
        end=self.configure(death_npc=self.n,failed=True);rows=self.s['npcs'][self.n]['events']['OnDeath'];src,_=compile_topic({'actions':rows},self.s,attached=True);self.assertIn('GetStage NVFMT_TestQuest == 10',src);self.assertIn('SetStage NVFMT_TestQuest '+str(end),src)
        out=self.root/'death.esp';export(self.w,self.m,out);recs=list(walk(out.read_bytes()));script=next(r for r in recs if r.typ=='SCPT');self.assertIn(b'Begin OnDeath',script.fields()['SCTX']);self.assertIn('SCDA',script.fields())
        old=deepcopy(self.s)
        with self.assertRaisesRegex(ValueError,'already has death'):self.configure(death_npc=self.n,failed=True)
        self.assertEqual(old,self.s)
    def test_atomic_invalid(self):
        old=deepcopy(self.s)
        for kw in [dict(topic=self.t,xp=-1),dict(topic=self.t,failed=True,caps=1),dict(topic=self.t,rewards=[(123456,1)]),dict(topic=self.t,objectives=[99]),dict(death_npc='missing',failed=True)]:
            with self.assertRaises(ValueError):self.configure(**kw)
            self.assertEqual(old,self.s)
        self.configure(topic=self.t);old=deepcopy(self.s)
        with self.assertRaisesRegex(ValueError,'existing actions'):self.configure(topic=self.t)
        self.assertEqual(old,self.s)
    def test_ui(self):
        from app import App
        from workflows import NARRATIVE
        from ftt.narrative.dialogue_graph_ui import DialogueGraph
        from ftt.narrative.quest_outcomes_ui import OutcomeDialog
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):app=App(self.root/'prefs.json')
        self.addCleanup(app.destroy);app.world=self.w;app.game_master=self.m;app.select_workflow(NARRATIVE);app.update();g=DialogueGraph(app.workflows.narrative_panel,self.q,self.t);app.update();g.flush();before=deepcopy(g.s)
        g.create_outcome();app.update();d=next(w for w in g.winfo_children() if isinstance(w,OutcomeDialog));self.assertTrue(d.objs.curselection());d.mode.set('Fail when NPC dies');app.update();self.assertFalse(d.pay.winfo_ismapped());d.mode.set('Complete via dialogue');app.update();self.assertTrue(d.pay.winfo_ismapped());d.close();self.assertEqual(g.s,before)
        g.create_outcome();app.update();d=next(w for w in g.winfo_children() if isinstance(w,OutcomeDialog));d.xp.set('75');d.caps.set('12');d.save();app.update();self.assertTrue(g.topics[self.t]['goodbye']);self.assertTrue(g.goodbye.get());self.assertFalse(self.w.narrative['quests'][self.q]['topics'][self.t]['goodbye']);g.save();app.update();self.assertTrue(self.w.narrative['quests'][self.q]['topics'][self.t]['goodbye'])
