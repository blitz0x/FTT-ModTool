import time,os,unittest
from copy import deepcopy
from unittest.mock import patch
from core import World,walk,export,z,U,fields
from records import Index
from ftt.records.record_defaults import row_for
from contextual_creation import create_candidate, ContextCreation
from ftt.actors.npc_inventory import PROJECT_BASE,project_options,rows_from_parts
import test_npc_inventory

class ContextTests(unittest.TestCase):
    def setUp(self):
        f=test_npc_inventory.InventoryTests();f.setUp();self.addCleanup(f.doCleanups);f.prepare();self.root=f.root;self.m=f.m;self.w=f.w;self.key=f.key;self.idx=Index([self.m.path]);self.row=self.idx.by_key['falloutnv.esm',0x930]
    def test_candidate_and_native_export(self):
        w,n=create_candidate(self.w,self.m,self.idx,self.row,'Courier rifle',{'WEAP'});self.assertFalse(self.w.record_registry);self.assertEqual(project_options(w)[PROJECT_BASE+n],('Courier rifle','WEAP'))
        w,n2=create_candidate(w,self.m,self.idx,self.row,'Courier rifle',{'WEAP'});self.assertNotEqual(n,n2);edits=w.record_registry['patch']['edits'];self.assertEqual(edits[1]['changes']['EDID'],'FTT_Courier_rifle_2')
        w.narrative=deepcopy(w.narrative);w.narrative['npcs'][self.key]['inventory']=[dict(item=PROJECT_BASE+n,count=2)]
        path=self.root/'record.ftt';w.save(path);w=World.load(path);out=self.root/'record.esp';export(w,self.m,out);recs=list(walk(out.read_bytes()));gun=next(r for r in recs if r.typ=='WEAP' and r.fields()['EDID']==z('FTT_Courier_rifle'));npc=next(r for r in recs if r.typ=='NPC_');self.assertEqual(gun.fields()['FULL'],z('Courier rifle'));self.assertEqual(rows_from_parts(fields(npc.data())),[dict(item=gun.id,count=2)])
    def test_bad_type_and_empty_name(self):
        for name,types in [('Valid',{'ARMO'}),('',{'WEAP'})]:
            with self.assertRaises(ValueError):create_candidate(self.w,self.m,self.idx,self.row,name,types)
        self.assertFalse(self.w.record_registry)
    def app(self):
        from app import App
        from workflows import NARRATIVE
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.m;a.select_workflow(NARRATIVE);a.update();return a
    def wait(self,a,dialog):
        deadline=time.monotonic()+10
        while dialog.index is None and time.monotonic()<deadline:a.update();time.sleep(.03)
        self.assertIsNotNone(dialog.index,dialog.status.get());a.update()
    def choose(self,a,win,typ,name):
        self.wait(a,win);win.kind.set(next(k for k,v in win.type_labels.items() if v==typ));win.name.set(name);self.assertTrue(win.rows);win.commit();a.update();self.assertFalse(win.winfo_exists())
    def test_inventory_and_merchant_preserve_draft(self):
        from narrative_ui import EditDialog
        a=self.app();d=EditDialog(a.workflows.narrative_panel,'npcs',self.key);a.update();d.vars['name'].set('Unsaved name');p=d.inventory_panel;p.mode.set('Custom inventory');p.change_mode();p.copy_starting();old=deepcopy(p.rows)
        win=p.create_item();self.choose(a,win,'WEAP','New rifle');self.assertEqual(d.get('name'),'Unsaved name');self.assertEqual(p.rows,old);n=PROJECT_BASE+0x800;self.assertEqual(p.available.selection(),(str(n),));self.assertEqual(a.grab_current(),d);p.qty.set('3');p.add_item();self.assertEqual(p.rows[-1],dict(item=n,count=3))
        picker=d.roles_panel.pick();win=picker.create_item();self.choose(a,win,'NOTE','Shop note');self.assertEqual(a.grab_current(),picker);picker.choose();self.assertEqual(d.roles_panel.rows[-1],dict(item=n+1,count=1));self.assertEqual(a.grab_current(),d)
        d.save();a.update();self.assertEqual(self.w.narrative['npcs'][self.key]['name'],'Unsaved name');self.assertEqual(self.w.narrative['npcs'][self.key]['inventory'][-1],dict(item=n,count=3))
    def test_environment_create_apply(self):
        from ftt.projects.project_record_ui import EnvironmentDialog
        a=self.app();d=EnvironmentDialog(a,None);deadline=time.monotonic()+10
        while d.picker is None and time.monotonic()<deadline:a.update();time.sleep(.03)
        self.assertIsNotNone(d.picker,d.status.get());d.field.set('Encounter zone');d.change_field();win=d.create_definition();self.choose(a,win,'ECZN','Quiet zone');self.assertEqual(d.picker.value,0x800);d.commit();a.update();self.assertEqual(self.w.environment,{'encounter':0x800});self.assertFalse(d.winfo_exists());out=self.root/'environment.esp';export(self.w,self.m,out);records=list(walk(out.read_bytes()));zone=next(r for r in records if r.typ=='ECZN');wrld=next(r for r in records if r.typ=='WRLD');self.assertEqual(U('<I',wrld.fields()['XEZN'])[0],zone.id)
    def test_cancel_and_stale_guard(self):
        a=self.app();win=ContextCreation(a,a,{'NOTE'},lambda n:self.fail('Unexpected assignment'));self.wait(a,win);win.destroy();a.update();self.assertFalse(self.w.record_registry)
        win=ContextCreation(a,a,{'NOTE'},lambda n:self.fail('Unexpected assignment'));self.wait(a,win);win.name.set('Should not save');a.world=World(size=1);win.commit();self.assertTrue(win.winfo_exists());self.assertIn('changed',win.status.get());self.assertFalse(a.world.record_registry);win.destroy()
    def test_visual_gameplay_create_reward(self):
        from ftt.gameplay.gameplay_studio import open_studio
        a=self.app();s=open_studio(a);s.show('Events & actions');a.update();v=s.visual;v.guard();v.add();d=v.dialog;picker=d.pick();win=picker.create_item();self.choose(a,win,'WEAP','Reward rifle');self.assertEqual(picker.tree.selection(),(str(PROJECT_BASE+0x800),));picker.choose();self.assertEqual(d.inputs['Item'].get(),'FTT_Reward_rifle');d.inputs['Quantity'].set('2');d.apply();self.assertIn('Player.AddItem FTT_Reward_rifle 2',s.draft()[4]);s.save();self.assertFalse(s.dirty());out=self.root/'reward.esp';export(self.w,self.m,out);recs=list(walk(out.read_bytes()));self.assertTrue(any(r.typ=='SCPT' and b'FTT_Reward_rifle' in r.fields().get('SCTX',b'') for r in recs))
    def test_quest_reward_picker(self):
        from ftt.narrative.quest_actions_ui import ActionEditor
        from narrative import state
        a=self.app();s=deepcopy(state(self.w));actions=[];owner=a;d=ActionEditor(owner,s,None,{'name':'Reward'},actions.extend,master=self.m,world=self.w,app=a);picker=d.pick_item('Give item');win=picker.create_item();self.choose(a,win,'NOTE','Quest note');picker.choose();self.assertEqual(d.rows,[{'kind':'Give item','item':PROJECT_BASE+0x800,'count':1}]);d.save();self.assertEqual(actions[0]['item'],PROJECT_BASE+0x800);self.assertEqual(s['script_items'][str(PROJECT_BASE+0x800)],'NOTE:FTT_Quest_note')
