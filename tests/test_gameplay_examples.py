import unittest,os,struct
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
from ftt.gameplay.gameplay_examples import EXAMPLES,build
from ftt.gameplay.gameplay_studio import candidate_script,open_studio
from narrative import state,validate
from ftt.narrative.quest_actions import compile_topic
from ftt.gameplay.script_references import validate_interactions
from ftt.gameplay.visual_gameplay import identify
from core import fields,walk,fid,export
import test_narrative

class ExampleTests(unittest.TestCase):
    def test_all_examples(self):
        f=test_narrative.NarrativeTests();f.setUp();self.addCleanup(f.doCleanups)
        from ftt.gameplay.script_references import npc_index
        actor=next(iter(npc_index(f.w)))
        from ftt.gameplay.script_references import bind
        obj=dict(slot=0,base=0x108,x=100,y=200,scale=1,angle=0,offset=0)
        f.w.objects.append(obj);dest=bind(obj)
        for e in EXAMPLES:
            with self.subTest(example=e.key):
                decl,body=build(e,dest if e.target_command=='MoveTo' else actor if '{actor}' in e.action else None)
                s,key=candidate_script(state(f.w),None,e.name,'FTT_Gameplay_'+e.key,True,decl,body)
                from copy import copy
                candidate=copy(f.w);candidate.narrative=s;validate(candidate);validate_interactions(candidate,s,f.m)
                src,result=compile_topic(s['quests'][key]['script'],s,scope=key)
                self.assertTrue(result.code);self.assertIn('If',src)
                if '{actor}' in e.action:self.assertIn(dest if e.target_command=='MoveTo' else actor,result.refs)
                if e.key=='actor':self.assertIn(15,result.refs)
    def test_actor_inventory(self):
        f=test_narrative.NarrativeTests();f.setUp();self.addCleanup(f.doCleanups)
        from ftt.gameplay.script_references import npc_index
        actor=next(iter(npc_index(f.w)));src=f'If {actor}.GetItemCount Caps001 < 10\n{actor}.AddItem Caps001 10\nElse\n{actor}.RemoveItem Caps001 1\nEndIf'
        s,key=candidate_script(state(f.w),None,'Actor inventory','FTT_ActorInv',True,'',src);f.w.narrative=s;validate(f.w);validate_interactions(f.w,s,f.m)
        text,res=compile_topic(s['quests'][key]['script'],s,scope=key)
        for op in (0x102f,0x1002,0x1052):self.assertIn(struct.pack('<H',op),res.code)
        self.assertEqual(identify(text.splitlines()[0])[0],'If target actor has items')
        self.assertEqual(identify(text.splitlines()[1])[0],'Give target actor an item')
        self.assertEqual(identify(text.splitlines()[3])[0],'Remove target actor item')
        for bad in (f'{actor}.AddItem Caps001 0',f'{actor}.RemoveItem MissingItem 1','AddItem Caps001 1'):
            self.assertRaises(ValueError,candidate_script,state(f.w),None,'Bad','FTT_Bad',True,'',bad)
        # Ensure the specific actor and item both resolve into the SCRO list.
        # The narrative fixture does not contain Caps001; add a synthetic record.
        from core import record,z,group,Master
        f.m.path.write_bytes(f.m.path.read_bytes()+group(0,'MISC',record('MISC',15,[('EDID',z('Caps001'))])))
        m=Master(f.m.path);p=f.root/'Actor.esp';export(f.w,m,p)
        refs=[b for r in walk(p.read_bytes()) if r.typ=='SCPT' for k,b in fields(r.data()) if k=='SCRO'];self.assertIn(fid(15),refs);self.assertIn(fid(0x01000000+int(f.n)+1),refs)
    def test_gui_draft(self):
        from app import App
        with TemporaryDirectory() as d,patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            a=App(Path(d)/'settings.json')
            try:
                a.update();studio=open_studio(a);a.update();w=studio.open_examples();a.update();self.assertTrue(w.winfo_exists());w.destroy()
                self.assertTrue(studio.load_example(EXAMPLES[0]));self.assertTrue(studio.dirty());self.assertEqual(len(state(a.world)['quests']),0);self.assertEqual(studio.page,'Events & actions');self.assertIsNotNone(studio.check())
                with patch('ftt.gameplay.gameplay_studio.messagebox.askyesno',return_value=False):self.assertFalse(studio.load_example(EXAMPLES[1]));self.assertEqual(studio.name.get(),EXAMPLES[0].name)
                studio.save();self.assertEqual(len(state(a.world)['quests']),1);self.assertFalse(studio.dirty());self.assertTrue(studio.load_example(EXAMPLES[1]));self.assertIsNone(studio.key)
            finally:a.destroy()
