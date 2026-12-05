import unittest,struct
from copy import deepcopy
from core import World,walk,fields,export,z,P,U
from records import Patch
from ftt.records.record_defaults import row_for
from ftt.projects.project_records import prepare,draft
from ftt.gameplay.script_inventory import register_project,PROJECT_BASE,used,all_used
from ftt.gameplay.gameplay_studio import candidate_script
from ftt.narrative.quest_actions import compile_topic,parse_source
from narrative import state,validate
from ftt.gameplay.visual_gameplay import prepare_node,identify
from ftt.gameplay.gameplay_dataflow import sockets,links
from ftt.gameplay.gameplay_graph import flow
import test_record_objects
import test_record_progression

class GameplayRecords(unittest.TestCase):
    def setUp(self):
        f=test_record_objects.ObjectRecordsTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f
        p=Patch();self.ids={}
        for typ,ed,changes in [('MESG','FTTWelcome',{'DESC':'Welcome'}),('NOTE','FTTLog',{'TNAM':'Read me'})]:
            self.ids[typ]=p.stage(f.idx,row_for(typ),{'EDID':ed,**changes},True)['local']
        self.ids['SOUN']=p.stage(f.idx,f.row(0x311),{'EDID':'FTTSound'},True)['local']
        self.w=prepare(World(size=1),f.m,f.idx,p)
        self.s=deepcopy(state(self.w))
        for typ,n in self.ids.items():register_project(self.s,PROJECT_BASE+n,self.w,{typ})
    def test_calls_and_export(self):
        body='ShowMessage FTTWelcome\nPlaySound FTTSound\nAddNote FTTLog\nSet Choice to GetButtonPressed\nIf GetHasNote FTTLog == 1\nRemoveNote FTTLog\nEndIf'
        self.w.narrative,k=candidate_script(self.s,None,'Records','FTTRecords',True,'long Choice',body);validate(self.w)
        src,res=compile_topic(self.w.narrative['quests'][k]['script'],self.w.narrative,scope=k)
        self.assertFalse(res.engine_source);self.assertEqual(set(res.refs),{PROJECT_BASE+n for n in self.ids.values()});self.assertEqual(used(self.w.narrative),set())
        self.assertEqual(parse_source(src,self.w.narrative,k),self.w.narrative['quests'][k]['script']['actions'])
        for op in (0x1059,0x1026,0x117c,0x101f,0x117e,0x117d):self.assertIn(struct.pack('<H',op),res.code)
        path=self.f.root/'project.ftt';self.w.save(path);w=World.load(path);out=self.f.root/'out.esp';export(w,self.f.m,out);rs=list(walk(out.read_bytes()));forms={r.id for r in rs if r.typ in self.ids};refs={U('<I',b)[0] for r in rs if r.typ=='SCPT' for tag,b in fields(r.data()) if tag=='SCRO'};self.assertEqual(refs,forms)
        from ftt.records.record_usage import report
        self.assertIn(('Used by','Records','Gameplay script',('script',k)),report(w,self.f.m,self.f.idx,('project',self.ids['MESG']))[0])
        p=draft(w.record_registry);p.data['edits']=[e for e in p.data['edits'] if e['local']!=self.ids['MESG']]
        with self.assertRaisesRegex(ValueError,'Project script record missing'):prepare(w,self.f.m,self.f.idx,p)
        for bad in ('ShowMessage FTTLog','AddNote FTTWelcome','Player.AddPerk FTTWelcome'):
            with self.assertRaises(ValueError):candidate_script(self.s,None,'Bad','FTTBad',True,'',bad)
    def test_standard_queries(self):
        d,line=prepare_node('Read player level',['Level'],'',None);self.assertEqual(d,'long Level');self.assertEqual(identify(line),('Read player level',['Level']))
        d,line2=prepare_node('Read message button',['Choice'],d,None);self.assertEqual(identify(line2),('Read message button',['Choice']))
        s,k=candidate_script(self.s,None,'Read','FTTRead',True,d,line+'\n'+line2+'\nIf Choice == 0\nShowMessage FTTWelcome\nEndIf')
        text,res=compile_topic(s['quests'][k]['script'],s,scope=k);self.assertFalse(res.engine_source);ls=text.splitlines();idx,e=flow(ls,False);ports=sockets(ls,d,idx);self.assertIn('Choice',[p.value for p in ports if p.output]);self.assertTrue(any(a.value=='Choice' for a,b in links(ls,e,ports)))
    def test_perks_abilities_items(self):
        f=test_record_progression.ProgressionTests();f.setUp();self.addCleanup(f.doCleanups)
        p=Patch();ids={}
        for typ,n,ed in [('PERK',0x236,'FTTPerk'),('SPEL',0x232,'FTTAbility')]:ids[typ]=p.stage(f.idx,f.row(n),{'EDID':ed},True)['local']
        w=prepare(World(size=1),f.m,f.idx,p);s=deepcopy(state(w));
        for typ,n in ids.items():register_project(s,PROJECT_BASE+n,w,{typ})
        s,k=candidate_script(s,None,'Progression','FTTProgression',True,'long Owned','Player.AddPerk FTTPerk\nSet Owned to Player.HasPerk FTTPerk\nPlayer.AddSpell FTTAbility\nPlayer.RemoveSpell FTTAbility\nPlayer.RemovePerk FTTPerk');w.narrative=s;validate(w)
        out=f.root/'out.esp';export(w,f.m,out);rs=list(walk(out.read_bytes()));refs={U('<I',b)[0] for r in rs if r.typ=='SCPT' for tag,b in fields(r.data()) if tag=='SCRO'};self.assertIn(0x14,refs);self.assertTrue(all(r.id in refs for r in rs if r.typ in ids))
    def test_dlc_and_multiworld_relocation(self):
        from core import record,group
        from test_records import plugin
        from dlc import load_data
        from records import Index
        from multiworld import add
        f=self.f;dlc=plugin(f.root/'DeadMoney.esm',['FalloutNV.esm'],[group(0,'SOUN',record('SOUN',0x01000300,[('EDID',z('DLCWind')),('OBND',bytes(12)),('FNAM',z('wind.wav'))]))]);idx=Index([f.base,dlc]);m=load_data(f.root)
        p=Patch();n=p.stage(idx,idx.by_key['deadmoney.esm',0x01000300],{'EDID':'FTTDLCWind'},True)['local'];w=prepare(World(size=1),m,idx,p);w=add(w,'Second','SecondWorld');s=deepcopy(state(w));register_project(s,PROJECT_BASE+n,w,{'SOUN'});w.narrative,k=candidate_script(s,None,'Wind','FTTWind',True,'','PlaySound FTTDLCWind');out=f.root/'wind.esp';export(w,m,out);rs=list(walk(out.read_bytes()));sound=next(r for r in rs if r.typ=='SOUN');self.assertEqual(sound.id>>24,2);self.assertIn(sound.id,{U('<I',b)[0] for r in rs if r.typ=='SCPT' for tag,b in fields(r.data()) if tag=='SCRO'})
    def test_gui_message_node(self):
        from app import App
        from ftt.gameplay.gameplay_studio import open_studio
        from unittest.mock import patch
        import os
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):app=App(self.f.root/'settings.json')
        try:
            app.game_master=self.f.m;app.world=self.w;studio=open_studio(app);app.update();studio.visual.add();dialog=studio.visual.dialog
            dialog.form.set('Show project message');dialog.build();dialog.pick('Message');app.update()
            from ftt.narrative.quest_item_picker import QuestItemPicker
            picker=next(w for w in dialog.winfo_children() if isinstance(w,QuestItemPicker));picker.tree.selection_set(str(PROJECT_BASE+self.ids['MESG']));picker.choose();dialog.apply();app.update()
            self.assertIn('ShowMessage FTTWelcome',studio.draft()[4]);self.assertIsNotNone(studio.check());studio.save();self.assertFalse(studio.dirty());self.assertIn('ShowMessage FTTWelcome',studio.draft()[4])
        finally:app.destroy()
    def test_project_items(self):
        from test_record_integration import NPCRegistryIntegrationTests
        f=NPCRegistryIntegrationTests();f.setUp();self.addCleanup(f.doCleanups)
        from ftt.gameplay.script_inventory import register,label
        s=deepcopy(state(f.w));register(s,f.item,f.m,f.w);self.assertEqual(label(s,f.item),'CustomSupply')
        s,k=candidate_script(s,None,'Items','FTTItems',True,'long Count','Player.AddItem CustomSupply 2\nSet Count to Player.GetItemCount CustomSupply');f.w.narrative=s;validate(f.w)
        out=f.root/'out.esp';export(f.w,f.m,out);rs=list(walk(out.read_bytes()));r=next(r for r in rs if r.typ=='MISC' and r.fields()['EDID']==z('CustomSupply'));self.assertIn(r.id,{U('<I',b)[0] for r in rs if r.typ=='SCPT' for tag,b in fields(r.data()) if tag=='SCRO'})

if __name__=='__main__':unittest.main()
