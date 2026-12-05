import unittest
from core import record,walk,z,fid,P,sub
from ftt.narrative.voice_eligibility import profile,eligibility,signature
from ftt.narrative.inherited_voice import set_take
from ftt.narrative.sound_studio import inherited_lines
from ftt.narrative.dialogue_voice import attach
import test_inherited_voice

def rec(typ,id,parts):return next(walk(record(typ,id,parts)))
def ct(fn,param,value=1,flags=0,run=0):return ('CTDA',P('<B3xfIIIII',flags,float(value),fn,param,0,run,0))

class VoiceEligibilityTests(unittest.TestCase):
    def setUp(self):
        self.f=test_inherited_voice.InheritedVoiceTests();self.f.setUp();self.addCleanup(self.f.doCleanups);self.m=self.f.m;self.npc=self.f.s['npcs'][self.f.n];self.q=0x810;self.t=0x811;self.voice=ct(427,0x978)
    def quest(self,name='Generic',checks=()):
        self.m.dialogue_quests[self.q]=rec('QUST',self.q,[('EDID',z(name)),*checks])
    def info(self,*checks,speaker=None):
        return rec('INFO',0x812,[('DATA',P('<BBH',2,0,2)),('QSTI',fid(self.q)),('TPIC',fid(self.t)),('TRDT',P('<Ii4xB3xIB3x',0,0,1,0,0)),('NAM1',z('Test line')), *checks]+([('ANAM',fid(speaker))] if speaker else []))
    def allowed(self,r,npc=None):return eligibility(r,self.m,profile(npc or self.npc,self.m,0x978))[0]
    def test_generic_vs_unrelated_quest(self):
        for q in ['Generic','GenericAdult','GenericAdultCombat']:
            self.quest(q);self.assertTrue(self.allowed(self.info(self.voice,ct(289,0,1))))
        for q in ['vDialogueSloanGeneric','vDialogueNCRCivilian','VMS18','vDialogueCaesarsLegionMilitary']:
            self.quest(q);self.assertFalse(self.allowed(self.info(self.voice)))
    def test_quest_membership_and_actual_clone_faction(self):
        faction=0x1400;seed=self.m.npc_records[self.npc['base']];seed.raw+=sub('SNAM',P('<Ib3x',faction,2));self.quest('vDialogueNCRCivilian',[ct(71,faction)])
        r=self.info(self.voice);self.assertFalse(self.allowed(r));stamp=signature(self.npc);self.npc['factions']=[dict(faction=faction,rank=2)];self.assertTrue(self.allowed(r));self.assertNotEqual(stamp,signature(self.npc));self.assertFalse(self.allowed(self.info(self.voice,ct(73,faction,3,0x60))));self.assertTrue(self.allowed(self.info(self.voice,ct(73,faction,2,0x60))))
    def test_or_groups_and_target_conditions(self):
        self.quest('vDialogueFaction',[ct(71,0x1400,flags=1),ct(71,0x1401)])
        self.assertFalse(self.allowed(self.info(self.voice)));self.npc['factions']=[dict(faction=0x1401,rank=0)];self.assertTrue(self.allowed(self.info(self.voice)))
        self.quest('Generic');self.assertTrue(self.allowed(self.info(ct(71,0x1400,flags=1),ct(289,0))));self.assertTrue(self.allowed(self.info(ct(71,0x1400,run=2))));self.assertFalse(self.allowed(self.info(ct(71,0x1400),self.voice)))
    def test_original_actor_and_identity_race_sex_class(self):
        self.quest('QuestSpecific');self.assertFalse(self.allowed(self.info(ct(72,self.npc['base']))));original=dict(self.npc,clone=False);self.assertTrue(self.allowed(self.info(ct(72,self.npc['base'])),original));self.assertTrue(self.allowed(self.info(speaker=self.npc['base']),original));self.assertFalse(self.allowed(self.info(speaker=self.npc['base'])))
        self.quest('Generic');self.assertFalse(self.allowed(self.info(ct(69,0x987))));self.assertFalse(self.allowed(self.info(ct(70,1))));self.assertTrue(self.allowed(self.info(ct(70,0))))
        self.npc['stats']={'class':0x1402};self.assertTrue(self.allowed(self.info(ct(68,0x1402))));self.assertFalse(self.allowed(self.info(ct(68,0x1403))))
    def test_voice_list_and_stage_conditions(self):
        self.m.dialogue_form_lists[0x1403]=frozenset([0x978]);self.m.dialogue_form_lists[0x1404]=frozenset([0x979]);self.assertTrue(self.allowed(self.info(ct(427,0x1403))));self.assertFalse(self.allowed(self.info(ct(427,0x1404))))
        self.quest('Generic',[('INDX',P('<H',10)),ct(71,0x1400)]);self.assertTrue(self.allowed(self.info(self.voice)))
    def test_preserve_hidden_saved_take(self):
        r=self.m.dialogue_infos[self.f.src];d=dict(response='My take',speaker='inherited');attach(d,self.f.wav);set_take(self.f.s,self.f.n,r,1,'Take that!',None,d);self.quest('vDialogueSloanGeneric');rows=inherited_lines(self.f.s,self.f.n,self.m);self.assertEqual(len(rows),1);self.assertIn('outside current filter',rows[0].context);self.assertEqual(rows[0].topic['response'],'My take')
