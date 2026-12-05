import unittest,struct,os
from unittest.mock import patch
from ftt.narrative.quest_actions import compile_topic,parse_source
from narrative import state,validate
from core import World,export,walk,fields,fid
from object_events import update,compile_script
from ftt.gameplay.visual_gameplay import VisualEditor,identify,make_line
import test_object_events

class ReferenceScriptTests(unittest.TestCase):
    def setUp(self):
        f=test_object_events.ObjectEventTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f;self.s=state(f.w)
    def test_object_actions_roundtrip_export(self):
        src='If GetScale < 1.5\nSetScale 1.5\nSetAngle Z -90\nSetPos X 100.25\nElse\nSetScale 1\nEndIf\nDisable'
        rows=parse_source(src,self.s,attached=True);canonical,result=compile_topic({'actions':rows},self.s,attached=True)
        self.assertEqual(rows,parse_source(canonical,self.s,attached=True));self.assertFalse(result.engine_source);self.assertEqual(result.refs,())
        for payload in [struct.pack('<HHHcd',0x113c,11,1,b'z',1.5),struct.pack('<HHHccd',0x1009,12,2,b'Z',b'z',-90.),struct.pack('<HHHccd',0x1007,12,2,b'X',b'z',100.25),struct.pack('<HHH',0x1022,2,0)]:self.assertIn(payload,result.code)
        update(self.s,self.f.key,'OnActivate',rows);validate(self.f.w);p=self.f.root/'object.esp';export(self.f.w,self.f.m,p);rs=list(walk(p.read_bytes()));sc=next(r for r in rs if r.typ=='SCPT');act=next(r for r in rs if r.typ=='ACTI');self.assertEqual(act.fields()['SCRI'],fid(sc.id));self.assertIn(result.code,sc.fields()['SCDA']);self.assertFalse(any(r.typ=='QUST' for r in rs));self.assertIn(b'SetScale 1.5',sc.fields()['SCTX']);ftt=self.f.root/'object.ftt';self.f.w.save(ftt);self.assertEqual(World.load(ftt).narrative,self.s)
    def test_scope_and_arguments(self):
        for src in ['Enable','Disable','SetScale 2','SetPos X 0','SetAngle Z 90','If GetScale > 1\nEndIf','If GetDisabled == 1\nEndIf']:
            with self.subTest(src=src),self.assertRaises(ValueError):parse_source(src,self.s)
        for src in ['Enable 1','SetScale 0','SetScale nan','SetScale -2','SetPos W 1','SetPos Z 10000001','SetAngle X 361','SetAngle Z','Player.Disable','If GetPos W > 0\nEndIf']:
            with self.subTest(src=src),self.assertRaises(ValueError):parse_source(src,self.s,attached=True)
        src='If Player.GetScale > 0 && Player.GetPos Z > -100\nEndIf';rows=parse_source(src,self.s);_,r=compile_topic({'actions':rows},self.s);self.assertEqual(r.refs,(0x14,));self.assertIn(b'r\x01\x00X\x18\x10\x00\x00',r.code)
    def test_forms(self):
        from ftt.gameplay.attachment_graph_ui import AttachmentGraph
        for f,args in [('Set attached reference scale',['1.5']),('Set attached reference rotation',['Z','90']),('Disable attached reference',[]),('If attached reference scale matches',['<','1.5']),('If player position matches',['Z','>','0'])]:
            self.assertIn(f,AttachmentGraph.available_forms);self.assertEqual(identify(make_line(f,args)),(f,args));self.assertEqual(f in VisualEditor.available_forms,'attached reference' not in f)
    def test_gui(self):
        from app import App
        from ftt.gameplay.gameplay_studio import open_studio
        f=self.f
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        self.addCleanup(a.destroy);a.world=f.w;a.game_master=f.m;s=open_studio(a);s.show('Script attachments');a.update();s.object_tree.selection_set(f.key);ed=s.open_object_events();g=ed.edit_graph();a.update();v=g.visual;v.graph_add(v.graph.edges[0]);dlg=v.dialog;dlg.form.set('Set attached reference scale');dlg.build();dlg.inputs['Scale'].set('1.75');dlg.apply();a.update();self.assertIn('SetScale 1.75',g.draft()[4]);g.save();ed.save();a.update();self.assertEqual(state(a.world)['object_events'][f.key]['events']['OnActivate'][0]['command'],'SetScale')
