import unittest,struct
from copy import deepcopy
from core import Master,World,record,group,z,P,U,walk,fields,export,string,fid
from dlc import SLOTS,load_data
from ftt.narrative.quest_actions import parse_source,compile_topic
from ftt.narrative.quest_builder import build
from ftt.gameplay.script_inventory import register
import test_narrative

class InventoryQuestTests(unittest.TestCase):
    def setUp(self):
        f=self.f=test_narrative.NarrativeTests();f.setUp();self.addCleanup(f.doCleanups);self.w=f.w;self.s=self.w.narrative
        p=f.m.path;p.write_bytes(p.read_bytes()+group(0,'MISC',record('MISC',0xf,[('EDID',z('Caps001')),('FULL',z('Bottle cap'))])+record('MISC',0x999,[('EDID',z('Parcel')),('FULL',z('Parcel'))])+record('MISC',0x998,[('EDID',z('RewardItem')),('FULL',z('Reward'))])))
        self.m=Master(p)
    def make(self,mode='Collect items',item=0x999,**kw):
        return build(self.w,'Parcel task',self.f.n,'Deliver parcel','Help?','Yes.','Done.','Thanks.',25,item_mode=mode,task_item=item,task_count=2,master=self.m,**kw)
    def test_exact_inventory_bytecode(self):
        register(self.s,0x999,self.m)
        rows=parse_source('Player.AddItem Parcel 2\nPlayer.RemoveItem Parcel 1',self.s)
        src,r=compile_topic({'actions':rows},self.s)
        self.assertEqual(r.refs,(0x14,0x999))
        self.assertEqual(r.code,bytes.fromhex('1c00010002100a0002007202006e02000000 1c00010052100a0002007202006e01000000'))
        rows=parse_source('If Player.GetItemCount Parcel >= 2\nPlayer.RemoveItem Parcel 2\nEndIf',self.s);src,r=compile_topic({'actions':rows},self.s)
        expr=bytes.fromhex('20720100582f1005000100720200')+b' 2 >='
        self.assertEqual(r.code[:8+len(expr)],struct.pack('<HHHH',0x16,4+len(expr),1,len(expr))+expr)
        self.assertEqual(parse_source(src,self.s),rows)
    def test_guided_collection_delivery_rewards(self):
        for mode in ('Collect items','Deliver supplied items'):
            with self.subTest(mode=mode):
                before=deepcopy(self.s);s,k=self.make(mode,caps=50,reward_item=0x998,reward_count=3);self.assertEqual(before,self.s)
                start,end=s['quests'][k]['topics'].values();self.assertEqual(end['conditions'],[[dict(kind='Inventory item',ref=0x999,op='>=',value=2)]])
                self.assertEqual(any(r['kind']=='Give item' for r in start['actions']),mode=='Deliver supplied items')
                src,r=compile_topic(end,s);self.assertEqual(parse_source(src,s),end['actions']);self.assertIn('Player.GetItemCount Parcel',src);self.assertIn('Player.RemoveItem Parcel 2',src);self.assertIn('Player.AddItem Caps001 50',src);self.assertIn('Player.AddItem RewardItem 3',src);self.assertLess(src.index('SetStage'),src.index('Player.AddItem'))
                self.w.narrative=s;p=self.f.root/'task.json';self.w.save(p);w=World.load(p);self.assertEqual(w.narrative,s);out=self.f.root/'task.esp';export(w,self.m,out)
                info=next(r for r in walk(out.read_bytes()) if r.typ=='INFO' and r.fields()['NAM1']==z('Thanks.'));from ftt.narrative.quest_rewards import plan
                stages,topics=plan(s['quests'][k],k);self.assertEqual(info.fields()['SCDA'],compile_topic(next(iter(topics.values())),s)[1].code);qrec=next(r for r in walk(out.read_bytes()) if r.typ=='QUST' and r.id&0xffffff==int(k));self.assertEqual(qrec.fields()['SCDA'],compile_topic(stages[100],s)[1].code);self.assertIn(fid(0x14),[b for t,b in fields(info.data()) if t=='SCRO']);self.w.narrative=self.s
    def test_dlc_script_only_and_missing_master(self):
        p=self.f.root/'HonestHearts.esm';p.write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,2,0x1000)),('MAST',z('FalloutNV.esm')),('DATA',P('<Q',0))],1)+group(0,'MISC',record('MISC',0x1000999,[('EDID',z('DLCReward'))])))
        self.m=load_data(self.f.root);n=(SLOTS['honesthearts.esm']<<24)|0x999
        s,k=build(self.w,'Reward',self.f.n,'Speak','Help?','Yes.','Done.','Thanks.',reward_item=n,master=self.m);self.w.narrative=s
        out=self.f.root/'dlc.esp';export(self.w,self.m,out);recs=list(walk(out.read_bytes()));self.assertEqual([string(b) for t,b in fields(recs[0].data()) if t=='MAST'],['FalloutNV.esm','HonestHearts.esm']);info=next(r for r in recs if r.typ=='INFO' and r.fields()['NAM1']==z('Thanks.'));self.assertIn(fid(0x1000999),[b for r in recs if r.typ=='QUST' for t,b in fields(r.data()) if t=='SCRO']);old=out.read_bytes();p.unlink()
        with self.assertRaises(ValueError):export(self.w,load_data(self.f.root),out)
        self.assertEqual(out.read_bytes(),old)
    def test_reject_invalid(self):
        with self.assertRaises(ValueError):self.make(item=None)
        with self.assertRaises(ValueError):self.make(item=0x123)
        for src in ('Player.AddItem Caps001 0','Player.AddItem Unknown 1','Player.RemoveItem Caps001 -2'):
            with self.assertRaises(ValueError):parse_source(src,self.s)
    def test_visual_item_picker_and_wizard(self):
        import os
        from unittest.mock import patch
        from app import App
        from workflows import NARRATIVE
        from ftt.narrative.dialogue_graph_ui import DialogueGraph
        from ftt.narrative.quest_actions_ui import ActionEditor
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):app=App(self.f.root/'prefs.json')
        self.addCleanup(app.destroy);app.world=self.w;app.game_master=self.m;app.select_workflow(NARRATIVE);app.update();panel=app.workflows.narrative_panel
        wizard=panel.edit('quests');wizard.fields['name'].set('Guided delivery');wizard.fields['target'].set('Deliver supplied items');wizard.item_ids['task_item']=0x999;wizard.fields['caps'].set('10');wizard.save();app.update();self.assertIn('script_items',app.world.narrative)
        graph=next(x for x in panel.winfo_children() if isinstance(x,DialogueGraph));graph.destroy();graph=DialogueGraph(panel,self.f.q,self.f.t);graph.edit_actions();ed=next(x for x in graph.winfo_children() if isinstance(x,ActionEditor));picker=ed.pick_item('Give item');picker.search.set('RewardItem');self.assertTrue(picker.tree.exists(str(0x998)));picker.tree.selection_set(str(0x998));picker.qty.set('4');picker.choose();self.assertEqual(ed.rows[-1],dict(kind='Give item',item=0x998,count=4));self.assertNotIn(str(0x998),graph.s['script_items']);ed.save();self.assertIn(str(0x998),graph.s['script_items']);graph.save();app.update();self.assertEqual(app.world.narrative['quests'][self.f.q]['topics'][self.f.t]['actions'][-1]['count'],4)
    def test_script_item_refs_in_persistent_and_event(self):
        from ftt.narrative.persistent_quests import update_script
        from ftt.actors.npc_events import update
        register(self.s,0x999,self.m);update_script(self.s,self.f.q,'','If Player.GetItemCount Parcel == 0\nPlayer.AddItem Parcel 1\nEndIf');update(self.s,self.f.n,'OnLoad',parse_source('Player.RemoveItem Parcel 1',self.s))
        out=self.f.root/'both.esp';export(self.w,self.m,out);scripts=[r for r in walk(out.read_bytes()) if r.typ=='SCPT'];self.assertEqual(len(scripts),2)
        for r in scripts:self.assertEqual([U('<I',b)[0] for t,b in fields(r.data()) if t=='SCRO'],[0x14,0x999])
