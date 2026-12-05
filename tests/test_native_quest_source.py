import struct
import unittest
from copy import deepcopy
from core import World,export,walk,fid,fields
from ftt.gameplay.gameplay_studio import candidate_script
from narrative import state,validate
from ftt.narrative.persistent_quests import compile_script,update_script
from ftt.narrative.quest_actions import compile_topic,parse_source
from native_quest_source import EXAMPLE_DECL,EXAMPLE_BODY,is_native
import test_narrative

class NativeQuestSource(unittest.TestCase):
    def setUp(self):
        self.f=test_narrative.NarrativeTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.w=self.f.w;self.s=state(self.w)
    def create(self,decl=EXAMPLE_DECL,body=EXAMPLE_BODY):
        return candidate_script(self.s,None,'Native probe','FTT_NativeProbe',True,decl,body)
    def test_source_and_inert_fallback(self):
        s,key=self.create();q=s['quests'][key];self.assertTrue(is_native(q));self.w.narrative=s;validate(self.w)
        parts=compile_script(key,s);p=dict(parts);self.assertIn(b'array_var Rewards\r\nstring_var Label',p['SCTX']);self.assertIn(b'Let Count := Ar_Size Rewards',p['SCTX']);self.assertIn(b'Player.AddItem Caps001 100',p['SCTX'])
        self.assertEqual(p['SCDA'],bytes.fromhex('1d000000100006000000080000001e00000011000000'))
        self.assertEqual([b[16] for t,b in parts if t=='SLSD'],[1,1,3,2,1]);self.assertEqual([b for t,b in parts if t=='SCRO'],[0x14,0xf]);self.assertEqual(struct.unpack('<4sIIIHH',p['SCHR'])[1:4],(2,len(p['SCDA']),5))
        self.assertEqual(parse_source(compile_topic(q['script'],s,key)[0],s,key),q['script']['actions']);r=compile_topic(q['script'],s,key)[1];self.assertTrue(r.engine_source);self.assertEqual(r.code,bytes.fromhex('1e000000'))
        path=self.f.root/'native.ftt';self.w.save(path);self.assertEqual(World.load(path).narrative,s)
    def test_plugin_attachment_and_source(self):
        # Fixture has no Caps001; test local-only native source in real exporter.
        s,key=self.create('array_var Values\nlong Count','Let Values := Ar_List 1, 2, 3\nLet Count := Ar_Size Values');self.w.narrative=s
        path=self.f.root/'native.esp';export(self.w,self.f.m,path);recs=list(walk(path.read_bytes()));q=next(r for r in recs if r.typ=='QUST' and r.id&0xffffff==int(key));sc=next(r for r in recs if r.typ=='SCPT' and r.id&0xffffff==int(key)+1);self.assertEqual(q.fields()['SCRI'],fid(sc.id));self.assertIn(b'Let Count := Ar_Size Values',sc.fields()['SCTX']);self.assertEqual(sc.fields()['SCDA'],dict(compile_script(key,s))['SCDA'])
    def test_invalid_and_rollback(self):
        s,key=self.create();old=deepcopy(s)
        for body in ['Let Rewards := Ar_List 1, UnknownForm','Let Rewards := Ar_List 99999999999','Let Label := Ar_Size Rewards','Let Count := sv_Length Rewards','Let Count := ImaginaryExtender 1','Set Rewards to 1','If Rewards == 1\nEndIf','Let Label := "a;b"','Let Label := "x"\nEndIf']:
            with self.subTest(body=body),self.assertRaises(ValueError):update_script(s,key,EXAMPLE_DECL,body)
            self.assertEqual(s,old)
        self.assertRaises(ValueError,update_script,s,key,'short Granted','Set Granted to 1')
        with self.assertRaises(ValueError):parse_source('Let Count := Ar_Size Rewards',s)
        with self.assertRaises(ValueError):compile_topic({'actions':[{'kind':'NVForever assignment','operation':'list','target':3,'value':[1]}]},s)
    def test_reference_dependency_remains(self):
        ed=self.s['quests'][self.f.q]['edid'];s,key=self.create('array_var Values\nlong Count',f'Let Values := Ar_List 1, 2\nLet Count := Ar_Size Values\nIf Count == 2\nSetStage {ed} 20\nEndIf');self.assertIn(self.f.q,compile_topic(s['quests'][key]['script'],s,key)[1].refs)
        s['quests'][self.f.q]['edid']='RenamedQuest';self.assertIn(b'SetStage RenamedQuest 20',dict(compile_script(key,s))['SCTX']);del s['quests'][self.f.q];self.assertRaises(ValueError,compile_script,key,s)

    def test_both_editors(self):
        from app import App
        from pathlib import Path
        from unittest.mock import patch
        from ftt.gameplay.gameplay_studio import open_studio
        from workflows import NARRATIVE
        import os
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):app=App(self.f.root/'settings-native.json')
        self.addCleanup(app.destroy);app.world=self.w;app.game_master=self.f.m;app.update()
        studio=open_studio(app);studio.new();studio.native_example();self.assertIsNotNone(studio.check());self.assertIn('runtime compilation required',studio.status.get());studio.save();app.update();key=studio.key
        self.assertTrue(is_native(state(app.world)['quests'][key]));studio.destroy();app.select_workflow(NARRATIVE);app.update();panel=app.workflows.narrative_panel
        self.assertFalse(panel.trees['quests'].exists(key));self.assertTrue(panel.trees['quests'].exists(self.f.q))
        panel.trees['quests'].selection_set(self.f.q);app.update();editor=panel.persistent_script();editor.decl.delete('1.0','end');editor.decl.insert('1.0',EXAMPLE_DECL);editor.body.delete('1.0','end');editor.body.insert('1.0',EXAMPLE_BODY);self.assertIsNotNone(editor.check());self.assertIn('runtime compilation required',editor.status.get());editor.save();app.update()
        self.assertTrue(is_native(state(app.world)['quests'][self.f.q]));self.assertTrue(panel.trees['quests'].exists(self.f.q))
        reopened=open_studio(app,key);self.assertIn('Let Count := Ar_Size Rewards',reopened.text_value(reopened.body));self.assertFalse(reopened.dirty());reopened.destroy()
