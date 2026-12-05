import os,unittest
from copy import deepcopy
from unittest.mock import patch
from ftt.narrative.quest_starters import starter,STARTERS
from core import export,walk
import test_quest_inventory

class StarterTests(unittest.TestCase):
    def setUp(self):
        f=self.f=test_quest_inventory.InventoryQuestTests();f.setUp();self.addCleanup(f.doCleanups);self.w=f.w;self.m=f.m
    def app(self):
        from app import App
        from workflows import NARRATIVE
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.f.f.root/'prefs.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.m;a.select_workflow(NARRATIVE);a.update();return a,a.workflows.narrative_panel
    def test_templates(self):
        for name in list(STARTERS)[:-1]:self.assertTrue(starter(name,{})['objective'])
        with self.assertRaises(ValueError):starter('Bounty / defeat target',{})
        self.assertEqual(starter('Bounty / defeat target',{'Death of Guard':'a'})['target'],'Choose defeat target…')
    def test_review_create_export(self):
        a,p=self.app();w=p.edit('quests');old=deepcopy(self.w.narrative)
        w.fields['name'].set('Delivery');w.fields['starter'].set('Courier / delivery')
        with patch('tkinter.messagebox.askyesno',return_value=True):w.apply_starter()
        self.assertEqual(w.get('target'),'Deliver supplied items');w.item_ids['task_item']=0x999;w.fields['task_count'].set('2');w.fields['caps'].set('10')
        for i in range(3):w.next_page()
        self.assertEqual(w.page,3);w.fields['xp'].set('-1');w.next_page();self.assertEqual(w.page,3);w.fields['xp'].set('100');w.next_page();self.assertEqual(w.page,4)
        text=w.review_text.get('1.0','end');self.assertIn('Parcel',text);self.assertIn('Validation passed',text);self.assertEqual(self.w.narrative,old)
        w.next_page();a.update();self.assertTrue(any(q['name']=='Delivery' for q in self.w.narrative['quests'].values()))
        out=self.f.f.root/'starter.esp';export(self.w,self.m,out);self.assertTrue(any(r.typ=='QUST' for r in walk(out.read_bytes())))
    def test_cancel_review_and_return(self):
        a,p=self.app();w=p.edit('quests');old=deepcopy(self.w.narrative);w.fields['name'].set('Cancelled')
        for i in range(4):w.next_page()
        self.assertEqual(w.page,4);w.destroy();self.assertEqual(self.w.narrative,old)
        w=p.edit('quests').sequence();w.vars['name'].set('Journey');w.advance();w.add_return();self.assertEqual(len(w.steps),1);w.advance();w.vars['xp'].set('-1');w.advance();self.assertEqual(w.page,2);w.vars['xp'].set('100');w.advance();self.assertEqual(w.page,3);w.destroy();self.assertEqual(self.w.narrative,old)
