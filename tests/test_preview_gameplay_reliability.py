import unittest
from copy import deepcopy
from pathlib import Path
import importlib.util
import test_quest_inventory
from ftt.narrative.quest_rewards import plan
from ftt.narrative.quest_actions import compile_topic
from ftt.narrative.persistent_quests import update_script
from ftt.gameplay.gameplay_safety import unconditional_rewards
from ftt.projects.project_readiness import inspect
from core import export,walk,z

class PreviewGameplayTests(unittest.TestCase):
    def setUp(self):
        self.f=test_quest_inventory.InventoryQuestTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
    def test_handover_order_and_stage_guard_in_both_paths(self):
        s,key=self.f.make(caps=25);q=s['quests'][key];original=deepcopy(s)
        stages,topics=plan(q,key,s);self.assertIn(100,stages)
        src=compile_topic(next(iter(topics.values())),s)[0]
        self.assertIn('GetStage '+q['edid']+' == 10',src);self.assertLess(src.index('RemoveItem'),src.index('SetStage'))
        self.assertEqual(s,original)
        update_script(s,self.f.f.q,'',f'SetStage {q["edid"]} 100')
        stages,topics=plan(q,key,s);self.assertFalse(stages)
        src=compile_topic(next(iter(topics.values())),s)[0];self.assertLess(src.index('RemoveItem'),src.index('SetStage'));self.assertLess(src.index('SetStage'),src.index('AddItem'))
        self.f.w.narrative=s;out=self.f.f.root/'safe.esp';export(self.f.w,self.f.m,out)
        info=next(r for r in walk(out.read_bytes()) if r.typ=='INFO' and r.fields()['NAM1']==z('Thanks.'))
        self.assertIn(b'GetStage ',info.fields()['SCTX']);self.assertIn(b'RewardXP 25',info.fields()['SCTX'])
    def test_explicit_stage_and_custom_actions(self):
        s,key=self.f.make(caps=25);q=s['quests'][key];q['stages'][0]['actions']=[dict(kind='Award XP',index=1)]
        stages,topics=plan(q,key,s);self.assertFalse(stages);self.assertTrue(topics)
        end=list(q['topics'].values())[-1];end['actions'].insert(-1,dict(kind='Return'))
        self.assertEqual(plan(q,key,s),({},{}))
    def test_repeating_reward_warning_and_guard(self):
        s=self.f.w.narrative;key=self.f.f.q
        update_script(s,key,'','RewardXP 5');r=inspect(self.f.w,self.f.m)
        self.assertTrue(any('Unconditional reward' in x['message'] for x in r['issues']))
        update_script(s,key,'short Granted','If Granted == 0\nSet Granted to 1\nRewardXP 5\nEndIf');r=inspect(self.f.w,self.f.m)
        self.assertFalse(any('Unconditional reward' in x['message'] for x in r['issues']))
        self.assertEqual(unconditional_rewards([{'kind':'Return'},{'kind':'Award XP'}]),[])
    def test_preview_cannot_release(self):
        import diagnostics
        spec=importlib.util.spec_from_file_location('release_tag_test',Path(diagnostics.__file__).parent/'packaging/release_tag.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
        mod.validate_tag('refs/heads/main','0.9.6-preview.9');mod.validate_tag('','0.9.6-preview.9')
        with self.assertRaisesRegex(ValueError,'manual builds'):mod.validate_tag('refs/tags/v0.9.6-preview.9','0.9.6-preview.9')
        with self.assertRaises(ValueError):mod.validate_tag('refs/tags/v0.9.6-rc.4','0.9.6-preview.9')
        mod.validate_tag('refs/tags/v0.9.6-rc.4','0.9.6-rc.4')

    def test_recording_review_and_runtime_case(self):
        import io,wave
        from ftt.narrative.dialogue_voice import attach
        s=self.f.w.narrative;key=self.f.f.q;d=s['quests'][key]['topics'][self.f.f.t]
        buf=io.BytesIO()
        with wave.open(buf,'wb') as out:
            out.setparams((1,2,44100,0,'NONE','not compressed'));out.writeframes(b'\0\0'*441)
        attach(d,buf.getvalue());d['response']='Updated subtitle';saved=deepcopy(d['voice_audio'])
        report=inspect(self.f.w,self.f.m)
        self.assertTrue(any(x['area']=='Audio' and 'retained' in x['message'] for x in report['issues']))
        self.assertTrue(any(x['id']=='voice:quest:'+key for x in report['runtime_cases']))
        self.assertEqual(d['voice_audio'],saved)

    def test_merchant_runtime_case_has_no_restock_promise(self):
        from runtime_verification import cases
        npc=self.f.w.narrative['npcs'][self.f.f.n];npc['merchant']={'hours':[20,4],'topic':'123','response':'Trade'}
        case=next(x for x in cases(self.f.w,self.f.w) if x['id']=='merchant:'+self.f.f.n)
        self.assertIn('midnight',case['steps']);self.assertIn('not implemented',case['expected'])
