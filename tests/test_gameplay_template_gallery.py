import unittest,os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from ftt.gameplay.gameplay_examples import EXAMPLES,build
from ftt.gameplay.gameplay_template_options import options,configure,preview_model,uses_source
from ftt.gameplay.gameplay_studio import candidate_script,open_studio
from narrative import state,validate
from ftt.narrative.quest_actions import compile_topic
from copy import copy
import test_narrative

E={e.key:e for e in EXAMPLES}
class TemplateGalleryTests(unittest.TestCase):
    def test_default_options_and_preview(self):
        for e in EXAMPLES:
            with self.subTest(e=e.key):
                self.assertEqual(configure(e,{}),e)
                nodes,edges=preview_model(e)
                self.assertTrue(all(x.source in nodes and x.target in nodes for x in edges))
                self.assertIn('start',nodes);self.assertIn('end',nodes)
                self.assertTrue(all(n[0]!='join' for n in nodes.values()))
    def test_branch_preview_and_amount(self):
        e=configure(E['branch'],{'row0':200,'row1':70,'row3':45});nodes,edges=preview_model(e)
        self.assertIn('Caps001 < 200',e.action);self.assertIn('RewardXP 45',e.action)
        self.assertEqual({x.label for x in edges if x.source==0},{'True','False'})
        self.assertEqual(len(nodes),5)
        self.assertNotEqual(E['branch'].action,e.action)
        for bad in ('0','-5','foo','1.5','1234567890123','3\nRewardXP 90'):
            with self.assertRaises(ValueError):configure(E['branch'],{'row1':bad})
    def test_exchange_and_rearm(self):
        e=configure(E['exchange'],{'amount':250,'row1':125});decl,body=build(e)
        self.assertIn('GetItemCount Caps001 >= 250',body);self.assertIn('RemoveItem Caps001 250',body);self.assertIn('RewardXP 125',body)
        from ftt.gameplay.gameplay_events import detect
        d,b=build(E['combat_exit']);self.assertTrue(detect(d,b).recurring);self.assertEqual(detect(d,b).amount,0)
        self.assertTrue(uses_source(E['resupply']));self.assertFalse(uses_source(e))
        from ftt.gameplay.gameplay_timers import detect as timer
        d,b=build(configure(E['resupply'],{'amount':75,'row0':20}));self.assertEqual(timer(d,b).seconds,75);self.assertIn('AddItem Caps001 20',b)
    def test_configured_compilation(self):
        f=test_narrative.NarrativeTests();f.setUp();self.addCleanup(f.doCleanups)
        from ftt.gameplay.script_references import npc_index,bind,validate_interactions
        actor=next(iter(npc_index(f.w)));obj=dict(slot=0,base=0x108,x=100,y=200,scale=1,angle=0,offset=0);f.w.objects.append(obj);dest=bind(obj)
        for e in EXAMPLES:
            with self.subTest(e=e.key):
                cfg=configure(e,{o.key:o.default+1 for o in options(e)})
                d,b=build(cfg,dest if e.target_command=='MoveTo' else actor if '{actor}' in e.action else None)
                s,k=candidate_script(state(f.w),None,e.name,'FTT_Gameplay_'+e.key,True,d,b);world=copy(f.w);world.narrative=s;validate(world);validate_interactions(world,s,f.m);self.assertTrue(compile_topic(s['quests'][k]['script'],s,scope=k)[1].code)
    def test_gui_filter_validation_and_draft(self):
        from app import App
        with TemporaryDirectory() as d,patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            a=App(Path(d)/'settings.json')
            try:
                a.update();studio=open_studio(a);a.update();w=studio.open_examples();a.update();w.search.set('Caps for experience');a.update();self.assertEqual(set(w.cards),{'exchange'});self.assertEqual(w.selected.key,'exchange');w.fields['amount'].set('0');a.update();self.assertTrue(w.load_button.instate(['disabled']));self.assertIsNone(w.configured);w.fields['amount'].set('230');w.fields['row1'].set('80');a.update();self.assertFalse(w.load_button.instate(['disabled']));w.search.set('not a real template');a.update();self.assertTrue(w.load_button.instate(['disabled']));w.search.set('Caps for experience');a.update();self.assertEqual(w.fields['amount'].get(),'230');w.load();a.update();self.assertTrue(studio.dirty());self.assertEqual(len(state(a.world)['quests']),0);self.assertIn('RemoveItem Caps001 230',studio.text_value(studio.body));self.assertIsNotNone(studio.check());studio.save();self.assertEqual(len(state(a.world)['quests']),1)
            finally:a.destroy()
