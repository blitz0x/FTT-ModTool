import os,unittest
from unittest.mock import patch
from core import Master,record,group,z,fid,walk,fields,PERSIST,P,export,World
from narrative import state,validate
from ftt.gameplay.script_references import original_index,npc_index,validate_original
from ftt.gameplay.gameplay_studio import candidate_script
from ftt.gameplay.visual_gameplay import identify
import test_narrative

class BroadReferenceTests(unittest.TestCase):
    def setUp(self):
        f=test_narrative.NarrativeTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f;self.w=f.w;self.root=f.root
        self.orig='FTT_Orig_00000790';self.actor='FTT_Orig_00000791';self.npc=next(iter(npc_index(self.w)))
        p=f.m.path
        def ref(typ,n,base,flags):return record(typ,n,[('EDID',z('Ref'+str(n))),('NAME',fid(base)),('DATA',P('<6f',1,2,3,0,0,0))],flags)
        p.write_bytes(p.read_bytes()+group(0,'CELL',group(2,0,group(3,0,group(6,0x103,group(8,0x103,ref('REFR',0x790,0x102,PERSIST),ref('ACHR',0x791,0x777,PERSIST)),group(9,0x103,ref('REFR',0x792,0x102,0)))))))
        self.m=Master(p)
    def script(self,src):
        s,k=candidate_script(state(self.w),None,'Broad target','FTT_Gameplay_Broad',True,'',src);self.w.narrative=s;return k
    def test_original_export(self):
        idx=original_index(self.m);self.assertIn(self.orig,idx);self.assertIn(self.actor,idx);self.assertNotIn('FTT_Orig_00000792',idx);self.assertEqual(idx[self.orig][2],'DOOR');self.assertEqual(idx[self.actor][2],'NPC_')
        self.script(f'{self.orig}.Unlock\n{self.actor}.SetScale 2');p=self.root/'Test.esp';export(self.w,self.m,p);rs=list(walk(p.read_bytes()));script=next(r for r in rs if r.typ=='SCPT');self.assertEqual([b for k,b in fields(script.data()) if k=='SCRO'],[fid(0x790),fid(0x791)]);self.assertFalse(any(r.id in (0x790,0x791) for r in rs));self.assertEqual(identify(self.orig+'.Unlock')[1],[self.orig])
    def test_npc_persistent(self):
        self.script(self.npc+'.SetScale 2');p=self.root/'NPC.esp';export(self.w,self.m,p);rs=list(walk(p.read_bytes()));a=next(r for r in rs if r.typ=='ACHR');self.assertTrue(a.flags&PERSIST);self.assertEqual(a.path[-2:],((6,fid(0x01000801)),(8,fid(0x01000801))));self.assertEqual(a.id,0x01000000+int(self.f.n)+1);self.assertIn(fid(a.id),[b for r in rs if r.typ=='SCPT' for k,b in fields(r.data()) if k=='SCRO']);p=self.root/'NPC.ftt';self.w.save(p);validate(World.load(p));self.w.narrative['npcs'][self.f.n]['placement']=None;self.assertRaisesRegex(ValueError,'removed or excluded',validate,self.w)
    def test_invalid_original(self):
        self.script('FTT_Orig_00000792.Disable');self.assertRaisesRegex(ValueError,'nonpersistent',validate_original,self.w,self.m)
    def test_incompatible_actor(self):
        self.script(self.actor+'.Unlock');self.assertRaisesRegex(ValueError,'cannot target',export,self.w,self.m,self.root/'Wrong.esp')
    def test_dlc_reference(self):
        from test_records import plugin
        from dlc import load_data
        ref=record('REFR',0x01000801,[('EDID',z('DLCRef')),('NAME',fid(0x102)),('DATA',P('<6f',1,2,3,0,0,0))],PERSIST)
        plugin(self.root/'DeadMoney.esm',['FalloutNV.esm'],[group(0,'CELL',group(2,0,group(3,0,group(6,0x103,group(8,0x103,ref)))))])
        m=load_data(self.root);key='FTT_Orig_10000801';self.assertIn(key,original_index(m));self.script(key+'.Unlock');p=self.root/'DLC.esp';export(self.w,m,p);rs=list(walk(p.read_bytes()));self.assertIn(z('DeadMoney.esm'),[b for k,b in fields(rs[0].data()) if k=='MAST']);self.assertIn(fid(0x01000801),[b for r in rs if r.typ=='SCPT' for k,b in fields(r.data()) if k=='SCRO'])
    def test_picker(self):
        from app import App
        from ftt.gameplay.script_reference_picker import ReferenceTargetPicker
        out=[]
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.m
        picker=ReferenceTargetPicker(a,a,out.append,command='Unlock');picker.scope.set('Original game / DLC');picker.refresh();a.update();self.assertTrue(picker.tree.exists(self.orig));self.assertFalse(picker.tree.exists(self.actor));picker.tree.selection_set(self.orig);picker.choose();self.assertEqual(out,[self.orig]);picker=ReferenceTargetPicker(a,a,out.append);picker.scope.set('Project NPCs');picker.refresh();picker.tree.selection_set(self.npc);picker.choose();self.assertEqual(out[-1],self.npc)
    def test_later_override_excluded(self):
        from test_records import plugin
        from dlc import load_data
        override=record('REFR',0x790,[('EDID',z('ModifiedDoor')),('NAME',fid(0x102)),('DATA',P('<6f',1,2,3,0,0,0))],PERSIST)
        p=plugin(self.root/'DeadMoney.esm',['FalloutNV.esm'],[group(0,'CELL',group(2,0,group(3,0,group(6,0x103,group(8,0x103,override)))))])
        m=load_data(self.root);self.assertNotIn(self.orig,original_index(m));self.script(self.orig+'.Unlock');self.assertRaisesRegex(ValueError,'nonpersistent or overridden',export,self.w,m,self.root/'Wrong.esp')
    def test_missing_master_and_native_source_rejected(self):
        self.script('FTT_Orig_10000801.Disable');self.assertRaisesRegex(ValueError,'Missing official master',export,self.w,self.m,self.root/'Wrong.esp')
        with self.assertRaisesRegex(ValueError,'standard bytecode'):
            candidate_script(state(self.w),None,'Mixed','FTT_Gameplay_Mixed',True,'array_var Values',self.orig+'.Disable')
    def test_attached_actor_export(self):
        from ftt.actors.npc_events import update
        from ftt.narrative.quest_actions import parse_source
        src=f'If {self.orig}.GetLocked == 1\n{self.orig}.Unlock\nEndIf'
        rows=parse_source(src,state(self.w),attached=True);update(state(self.w),self.f.n,'OnLoad',rows)
        p=self.root/'Attached.esp';export(self.w,self.m,p);rs=list(walk(p.read_bytes()));self.assertIn(fid(0x790),[b for r in rs if r.typ=='SCPT' for k,b in fields(r.data()) if k=='SCRO']);self.assertFalse(any(r.id==0x790 for r in rs))
