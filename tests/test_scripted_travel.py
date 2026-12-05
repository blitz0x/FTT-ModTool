import os,struct,unittest
from unittest.mock import patch
from core import export,walk,fields,fid,World,PERSIST
from narrative import state,validate
from ftt.gameplay.script_references import bind,used,validate_interactions
from ftt.narrative.quest_actions import parse_source,compile_topic
from ftt.gameplay.gameplay_studio import candidate_script,open_studio
from ftt.gameplay.gameplay_examples import EXAMPLES,build
from ftt.gameplay.visual_gameplay import identify,make_line
import test_broad_reference_scripts

class TravelTests(unittest.TestCase):
    def setUp(self):
        f=test_broad_reference_scripts.BroadReferenceTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f;self.w=f.w
        self.obj=dict(slot=0,base=0x108,x=100,y=200,scale=1,angle=0,offset=0);self.w.objects.append(self.obj);self.dest=bind(self.obj)
    def test_bytes(self):
        src=f'Player.MoveTo {self.dest} 0 -25.5 32';s=state(self.w);rows=parse_source(src,s);text,r=compile_topic({'actions':rows},s)
        self.assertEqual(text,src);self.assertEqual(r.refs,(self.dest,0x14));self.assertEqual(r.code,struct.pack('<HHHHHcHcdcdcd',0x1c,2,0x109e,32,4,b'r',1,b'z',0.,b'z',-25.5,b'z',32.))
        self.assertEqual(make_line(*identify(text)),text)
        text,r=compile_topic({'actions':parse_source(f'Player.MoveTo {self.dest}',s)},s);self.assertEqual(r.code,struct.pack('<HHHHHcH',0x1c,2,0x109e,5,1,b'r',1));self.assertEqual(make_line(*identify(text)),text)
    def test_export_and_persistence(self):
        e=next(e for e in EXAMPLES if e.key=='travel');decl,body=build(e,self.dest);s,k=candidate_script(state(self.w),None,'Travel','FTT_Travel',True,decl,body);self.w.narrative=s;validate(self.w);validate_interactions(self.w,s,self.f.m);self.assertIn(self.dest,used(s));p=self.f.root/'Travel.esp';export(self.w,self.f.m,p);records=list(walk(p.read_bytes()));dest=next(r for r in records if r.fields().get('EDID')==self.dest.encode()+b'\0');self.assertTrue(dest.flags&PERSIST);self.assertIn(fid(dest.id),[b for r in records if r.typ=='SCPT' for t,b in fields(r.data()) if t=='SCRO']);p=self.f.root/'Travel.ftt';self.w.save(p);self.assertIn(self.dest,used(World.load(p).narrative));self.w.objects.clear();self.assertRaisesRegex(ValueError,'removed or excluded',validate,self.w)
    def test_original_and_attachment(self):
        from ftt.actors.npc_events import update
        s=state(self.w);rows=parse_source(f'Player.MoveTo {self.f.orig} 20 0 32',s,attached=True);update(s,self.f.f.n,'OnLoad',rows);validate_interactions(self.w,s,self.f.m);p=self.f.root/'Attached.esp';export(self.w,self.f.m,p);records=list(walk(p.read_bytes()));self.assertIn(fid(0x790),[b for r in records if r.typ=='SCPT' for t,b in fields(r.data()) if t=='SCRO']);self.assertFalse(any(r.id==0x790 for r in records))
    def test_bad(self):
        s=state(self.w)
        for text in (f'MoveTo {self.dest}',f'{self.dest}.MoveTo {self.dest}',f'Player.MoveTo {self.dest} 0',f'Player.MoveTo {self.dest} 0 nan 0','Player.MoveTo BadRef','Player.MoveTo'):
            with self.subTest(text=text),self.assertRaises(ValueError):parse_source(text,s,attached=True)
        rows=parse_source(f'Player.MoveTo {self.f.actor}',s);self.assertRaisesRegex(ValueError,'cannot target',validate_interactions,self.w,rows,self.f.m)
        self.assertRaisesRegex(ValueError,'standard bytecode',candidate_script,s,None,'Mixed','FTT_Mixed',True,'string_var Marker',f'Player.MoveTo {self.dest}')
    def test_ui(self):
        from app import App
        from ftt.gameplay.script_reference_picker import ReferenceTargetPicker
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.f.m;s=open_studio(a);a.update();e=next(e for e in EXAMPLES if e.key=='travel');self.assertTrue(s.load_example(e,self.dest));self.assertIsNotNone(s.check());self.assertIn('Player.MoveTo',s.draft()[-1]);picker=ReferenceTargetPicker(s,a,lambda k:None,command='MoveTo');self.assertTrue(picker.tree.get_children());picker.scope.set('Original game / DLC');picker.refresh();self.assertTrue(picker.tree.exists(self.f.orig));self.assertFalse(picker.tree.exists(self.f.actor));picker.destroy()
