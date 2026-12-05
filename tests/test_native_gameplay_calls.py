import unittest
from copy import deepcopy
from core import World,export,walk
from ftt.gameplay.gameplay_studio import candidate_script
from narrative import state,validate
from ftt.narrative.persistent_quests import compile_script,update_script
from ftt.narrative.quest_actions import compile_topic,parse_source
from ftt.gameplay.native_gameplay_calls import EXAMPLE_DECL,EXAMPLE_BODY,CALLS
import test_narrative

class NativeGameplayCalls(unittest.TestCase):
    def setUp(self):
        self.f=test_narrative.NarrativeTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.w=self.f.w;self.s=state(self.w)
    def create(self,body=EXAMPLE_BODY,decl=EXAMPLE_DECL):
        return candidate_script(self.s,None,'Player probe','FTT_PlayerProbe',True,decl,body)
    def test_probe(self):
        s,key=self.create();q=s['quests'][key];self.w.narrative=s;validate(self.w)
        source,result=compile_topic(q['script'],s,key);self.assertTrue(result.engine_source)
        self.assertEqual(result.refs,(0x14,0xf));self.assertEqual(result.code,bytes.fromhex('1e000000'))
        self.assertIn('Player.AddItem Caps001 137',source);self.assertIn('Let PlayerLevel := Player.GetLevel',source)
        self.assertEqual(parse_source(source,s,key),q['script']['actions'])
        p=self.f.root/'calls.ftt';self.w.save(p);self.assertEqual(World.load(p).narrative,s)
    def test_all_calls(self):
        decl='string_var Marker\nfloat Stat'
        lines=[]
        for name,(kind,query,_,_,arg) in CALLS.items():
            if kind=='item':arg='Caps001'
            lines.append(('Let Stat := ' if query else '')+'Player.'+name+(' '+arg if arg else ''))
        s,key=self.create('\n'.join(lines),decl);q=s['quests'][key];src,res=compile_topic(q['script'],s,key)
        self.assertEqual(src,'\n'.join(lines));self.assertEqual(res.refs,(0x14,0xf));self.assertTrue(res.engine_source)
    def test_invalid_calls_rollback(self):
        s,key=self.create();before=deepcopy(s)
        for line in ['Let ProbeLabel := Player.GetLevel','Player.GetActorValue Strength','Let CurrentStrength := Player.ModAV Strength 2','Let BaseStrength := Player.GetAV BadStat','Player.ModAV Strength nan','Player.SetAV Strength -1','Player.GetLevel 1','Player.EquipItem MissingItem','Player.ModAV Strength 1000001','Let BaseStrength := Player.GetAV Strength extra','Let Missing := Player.GetLevel']:
            with self.subTest(line=line),self.assertRaises(ValueError):update_script(s,key,EXAMPLE_DECL,line)
            self.assertEqual(s,before)
        with self.assertRaises(ValueError):self.create('Let Stat := Player.GetAV Strength','float Stat')
        with self.assertRaises(ValueError):parse_source('Player.SetAV Strength 5',s)
    def test_real_plugin(self):
        s,key=self.create('Let Stat := Player.GetAV Strength\nPlayer.ModAV CarryWeight -5','string_var Marker\nfloat Stat');self.w.narrative=s
        path=self.f.root/'calls.esp';export(self.w,self.f.m,path)
        sc=next(r for r in walk(path.read_bytes()) if r.typ=='SCPT' and r.id&0xffffff==int(key)+1)
        self.assertIn(b'Let Stat := Player.GetActorValue Strength',sc.fields()['SCTX']);self.assertIn(b'Player.ModActorValue CarryWeight -5',sc.fields()['SCTX']);self.assertEqual(sc.fields()['SCDA'],dict(compile_script(key,s))['SCDA'])
    def test_registered_item_master_and_dependency(self):
        from core import record,group,z,P,fields,fid,string
        from dlc import load_data,SLOTS
        from ftt.gameplay.script_inventory import register
        p=self.f.root/'HonestHearts.esm';p.write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,2,0x1000)),('MAST',z('FalloutNV.esm')),('DATA',P('<Q',0))],1)+group(0,'WEAP',record('WEAP',0x1000999,[('EDID',z('DLCWeapon'))])))
        m=load_data(self.f.root);n=(SLOTS['honesthearts.esm']<<24)|0x999
        register(self.s,n,m);s,key=self.create('Player.EquipItem DLCWeapon\nLet Stat := Player.GetEquipped DLCWeapon\nPlayer.UnequipItem DLCWeapon','string_var Marker\nfloat Stat');self.w.narrative=s
        path=self.f.root/'equip.esp';export(self.w,m,path);recs=list(walk(path.read_bytes()))
        self.assertEqual([string(b) for t,b in fields(recs[0].data()) if t=='MAST'],['FalloutNV.esm','HonestHearts.esm'])
        sc=next(r for r in recs if r.typ=='SCPT' and r.id&0xffffff==int(key)+1)
        self.assertEqual([b for t,b in fields(sc.data()) if t=='SCRO'],[fid(0x14),fid(0x1000999)])
        previous=path.read_bytes();p.unlink()
        with self.assertRaises(ValueError):export(self.w,load_data(self.f.root),path)
        self.assertEqual(path.read_bytes(),previous)
    def test_gui_probe(self):
        from app import App
        from ftt.gameplay.gameplay_studio import open_studio
        from unittest.mock import patch
        import os
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):app=App(self.f.root/'probe-settings.json')
        self.addCleanup(app.destroy);app.world=self.w;app.game_master=self.f.m;app.update()
        st=open_studio(app);st.new();st.player_example();self.assertIsNotNone(st.check());st.save();self.assertFalse(st.dirty());self.assertIn('137',st.text_value(st.body));st.destroy()
