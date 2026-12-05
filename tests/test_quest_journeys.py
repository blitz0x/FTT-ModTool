import unittest, os
from copy import deepcopy
from unittest.mock import patch
from ftt.narrative.quest_journeys import JOURNEYS,roles,draft,missing
from ftt.narrative.quest_sequence import build_sequence,MODES,VISIT,DEFEAT
from ftt.narrative.quest_rewards import plan,payment
from ftt.narrative.quest_actions import compile_topic
from interiors import new_cell
from core import World,export,walk
import test_quest_inventory

class JourneyTests(unittest.TestCase):
    def setUp(self):
        f=self.fixture=test_quest_inventory.InventoryQuestTests();f.setUp();self.addCleanup(f.doCleanups);self.w=f.w;self.m=f.m;self.n=f.f.n
        from narrative import allocate
        self.targets=[]
        for i in range(2):
            k=allocate(self.w.narrative);d=deepcopy(self.w.narrative['npcs'][self.n]);d.update(name=f'Enemy {i}',edid=f'TestEnemy{i}');self.w.narrative['npcs'][k]=d;self.targets.append(k)
        self.cells=[]
        for i in range(3):
            c=new_cell(self.w,f'Site {i+1}');self.w.interiors.append(c);self.cells.append(['interior',0,c['slot']])
    def prepared(self,name):
        contacts={r:self.n for r in roles(name)};targets=iter(self.targets)
        for mode,role,*_ in JOURNEYS[name][3]:
            if mode==DEFEAT:contacts[role]=next(targets)
        tasks,xp,caps=draft(name,self.n,contacts)
        for i,t in enumerate(tasks):
            if t['mode']==VISIT:t['destination']=self.cells[i%3]
            if t['mode'] in MODES[1:3]:t.update(item=0x999,count=2)
        return tasks,xp,caps
    def test_every_template_validates_saves_and_exports(self):
        original=deepcopy(self.w.narrative)
        for i,name in enumerate(JOURNEYS):
            with self.subTest(template=name):
                self.w.narrative=deepcopy(original);tasks,xp,caps=self.prepared(name)
                self.assertGreaterEqual(len(tasks),5);self.assertFalse(any(missing(t,original['npcs'],self.cells) for t in tasks))
                s,k=build_sequence(self.w,name,self.n,'Can I help?','Yes.',tasks,xp,caps,master=self.m)
                self.assertEqual(self.w.narrative,original);q=s['quests'][k]
                self.assertEqual(len(q['objectives']),len(tasks));self.assertEqual(len(q['stages']),len(tasks)+1);self.assertEqual(payment(q,k),(xp,caps));self.assertIn(100,plan(q,k,s)[0])
                for d in q['topics'].values():
                    if 0<d['stage']<len(tasks)*10:self.assertIn('GetStage ',compile_topic(d,s)[0])
                self.w.narrative=s;p=self.fixture.f.root/f'journey{i}.json';self.w.save(p);w=World.load(p);self.assertEqual(w.narrative,s)
                out=self.fixture.f.root/f'journey{i}.esp';export(w,self.m,out);self.assertTrue(any(r.typ=='QUST' and r.id&0xffffff==int(k) for r in walk(out.read_bytes())))
    def test_unassigned_dependencies_are_not_silently_filled(self):
        name='The investigation';self.assertRaises(ValueError,draft,name,self.n,{})
        tasks,_,_=draft(name,self.n,{r:self.n for r in roles(name)})
        self.assertEqual(sum(bool(missing(t,self.w.narrative['npcs'],self.cells)) for t in tasks),3)
        self.assertRaises(ValueError,build_sequence,self.w,name,self.n,'Help?','Yes.',tasks,master=self.m)
    def test_template_ui(self):
        from app import App
        from workflows import NARRATIVE
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.fixture.f.root/'prefs.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.m;a.select_workflow(NARRATIVE);a.update();panel=a.workflows.narrative_panel
        w=panel.edit('quests').sequence();a.update();picker=w.open_templates();a.update();self.assertTrue(picker.winfo_exists());picker.destroy();a.update()
        name='The investigation';w.apply_template(name,{r:self.n for r in roles(name)});a.update();self.assertEqual(w.page,1);self.assertEqual(len(w.steps),6);self.assertIn('Choose destination',str(w.tree.item('1','values')));w.advance();self.assertEqual(w.page,1)
        w.steps,_,_=self.prepared(name);w.refresh();w.reset_task();w.advance();self.assertEqual(w.page,2);w.advance();self.assertEqual(w.page,3);self.assertIn('6 objectives',w.review.get('1.0','end'));w.advance();a.update();self.assertTrue(any(q['name']==name for q in self.w.narrative['quests'].values()))
