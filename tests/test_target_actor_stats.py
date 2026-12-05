"""Explicit target actor operations: bytecode, reference type, graph and examples."""
import struct,unittest,os
from unittest.mock import patch
from core import fields,walk,fid,export,World
from ftt.narrative.quest_actions import parse_source,compile_topic
from ftt.gameplay.gameplay_studio import candidate_script,open_studio
from ftt.gameplay.gameplay_examples import EXAMPLES,build
from ftt.gameplay.visual_gameplay import identify,field_choices
from narrative import state,validate
from ftt.gameplay.script_references import validate_interactions
import test_broad_reference_scripts

class TargetActorStatsTests(unittest.TestCase):
    def setUp(self):
        f=test_broad_reference_scripts.BroadReferenceTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f;self.w=f.w;self.s=state(self.w)
    def test_bytes_and_export(self):
        k=self.f.actor
        body=f'If {k}.GetActorValue Health < 50\n{k}.RestoreActorValue Health 20\n{k}.ModActorValue Guns -2.5\nEndIf\n{k}.SetRestrained 0'
        rows=parse_source(body,self.s,attached=True);canonical,r=compile_topic({'actions':rows},self.s,attached=True)
        self.assertEqual(rows,parse_source(canonical,self.s,attached=True));self.assertEqual(r.refs,(k,))
        pre=b'\x1c\x00\x01\x00'
        self.assertIn(b'r\x01\x00X'+struct.pack('<HHHH',0x100e,4,1,16),r.code)
        self.assertIn(pre+struct.pack('<HHHHci',0x1182,9,2,16,b'n',20),r.code)
        self.assertIn(pre+struct.pack('<HHHHcd',0x1010,13,2,41,b'z',-2.5),r.code)
        self.assertIn(pre+struct.pack('<HHHci',0x10f3,7,1,b'n',0),r.code)
        self.assertEqual(identify(canonical.splitlines()[0])[0],'If target actor stat matches')
        s,key=candidate_script(self.s,None,'Medic','FTT_Medic',True,'',body);self.w.narrative=s;validate(self.w);validate_interactions(self.w,s,self.f.m)
        path=self.f.root/'ActorStats.esp';export(self.w,self.f.m,path);rs=list(walk(path.read_bytes()));sc=next(x for x in rs if x.typ=='SCPT');self.assertIn(fid(0x791),[b for t,b in fields(sc.data()) if t=='SCRO']);self.assertFalse(any(x.id==0x791 for x in rs));self.assertIn(struct.pack('<HHHHci',0x1182,9,2,16,b'n',20),sc.fields()['SCDA'])
        path=self.f.root/'ActorStats.ftt';self.w.save(path);self.assertEqual(World.load(path).narrative,s)
    def test_reject_invalid(self):
        k=self.f.actor
        for bad in (f'{k}.RestoreActorValue Health -1',f'{k}.SetActorValue Bogus 5',f'{k}.SetActorValue Health nan',f'{k}.SetRestrained 2',f'{k}.ModActorValue Guns 1000001','RestoreActorValue Health 1','If GetActorValue Health > 0\nEndIf',f'If {k}.GetBaseActorValue Fake > 0\nEndIf'):
            with self.subTest(bad=bad),self.assertRaises(ValueError):parse_source(bad,self.s)
        for bad in (f'{self.f.orig}.SetActorValue Health 1',f'If {self.f.orig}.GetRestrained == 1\nEndIf'):
            rows=parse_source(bad,self.s)
            with self.assertRaisesRegex(ValueError,'cannot target'):validate_interactions(self.w,rows,self.f.m)
        with self.assertRaisesRegex(ValueError,'standard bytecode'):candidate_script(self.s,None,'Mixed','FTT_Mixed',True,'string_var Marker',f'{k}.RestoreActorValue Health 1')
    def test_project_actor_and_attached_event(self):
        from ftt.actors.npc_events import update
        k=self.f.npc;rows=parse_source(f'If {k}.GetDead == 0\n{k}.SetRestrained 0\nEndIf',self.s,attached=True)
        update(self.s,self.f.f.n,'OnLoad',rows);validate(self.w);validate_interactions(self.w,self.s,self.f.m)
        p=self.f.root/'Event.esp';export(self.w,self.f.m,p);rs=list(walk(p.read_bytes()));a=next(r for r in rs if r.typ=='ACHR');self.assertTrue(a.flags&0x400);self.assertIn(fid(a.id),[b for r in rs if r.typ=='SCPT' for t,b in fields(r.data()) if t=='SCRO'])
    def test_examples_and_picker(self):
        from app import App
        from ftt.gameplay.script_reference_picker import ReferenceTargetPicker
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.f.m;s=open_studio(a);a.update()
        example=next(e for e in EXAMPLES if e.key=='actor_heal')
        with self.assertRaises(ValueError):build(example)
        lib=s.open_examples();a.update();lib.destroy();self.assertTrue(s.load_example(example,self.f.actor));self.assertIsNotNone(s.check());self.assertIn('RestoreActorValue',s.draft()[-1]);self.assertIn('Health',field_choices('Target attribute','',self.s)[0]);self.assertEqual(field_choices('Actor state','',self.s)[0],('0','1'))
        picker=ReferenceTargetPicker(s,a,lambda k:None,command='RestoreActorValue');self.assertEqual(picker.scope.get(),'Project NPCs');picker.scope.set('Original game / DLC');picker.refresh();self.assertTrue(picker.tree.exists(self.f.actor));self.assertFalse(picker.tree.exists(self.f.orig));picker.destroy()
