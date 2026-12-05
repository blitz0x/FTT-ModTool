import os,unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from ftt.gameplay.gameplay_events import wrap,detect,unwrap,KINDS
from ftt.gameplay.gameplay_studio import candidate_script,open_studio
from ftt.gameplay.gameplay_graph import flow,relocate
from ftt.gameplay.gameplay_timers import wrap as timer_wrap,detect as timer_detect
from ftt.gameplay.visual_gameplay import once,prepare_node
from ftt.narrative.quest_actions import compile_topic
from ftt.narrative.persistent_quests import compile_script
from narrative import state,validate
from core import World,export,walk,fid,fields
from ftt.narrative.quest_targets import register,label
from interiors import new_cell
import test_narrative

class EventTests(unittest.TestCase):
    def test_roundtrip_and_export(self):
        f=test_narrative.NarrativeTests();f.setUp();self.addCleanup(f.doCleanups)
        w=f.w;c=new_cell(w,'Event destination');w.interiors.append(c);s=state(w);key=register(s,w,f.m,['interior',0,c['slot']]);target=label(s,key)
        for kind,t,n,ref,opcode in [(KINDS[0],'Caps001',500,15,0x102f),(KINDS[1],target,1,key,0x1043),(KINDS[2],'NVFMT_TestQuest',20,f.q,0x103a)]:
            for recurring in (False,True):
                with self.subTest(kind=kind,recurring=recurring):
                    d,b=once('long Result','Set Result to 1\nReturn');d,b=wrap(d,b,kind,t,n,recurring);event=detect(d,b);self.assertIsNotNone(event);self.assertEqual(unwrap(d,b)[1],'Set Result to 1\nReturn');self.assertEqual(wrap(d,b,kind,t,n,recurring),(d,b))
                    u,k=candidate_script(s,None,'Event','FTT_EventTest',True,d,b);canonical,res=compile_topic(u['quests'][k]['script'],u,k);self.assertFalse(res.engine_source);self.assertIn(ref,res.refs);self.assertIn(opcode.to_bytes(2,'little'),res.code);self.assertEqual(detect(d,canonical),event);self.assertEqual(unwrap(d,canonical)[1],'Set Result to 1\nReturn');self.assertEqual('Set '+event.flag+' to 0' in canonical,recurring);self.assertLess(canonical.index('Set '+event.flag+' to 1'),canonical.index('Set Result to 1'));nodes,edges=flow(canonical.splitlines(),(event.start,event.tail));self.assertEqual(nodes,[3,4]);self.assertRaises(ValueError,relocate,canonical.splitlines(),0,3,False,(event.start,event.tail));self.assertRaises(ValueError,prepare_node,'Set numeric variable',[event.flag,'0'],d,event.names)
                    w.narrative=u;validate(w);p=f.root/'event.ftt';w.save(p);self.assertEqual(World.load(p).narrative,u)
                    if kind!=KINDS[0]:
                        path=f.root/'event.esp';export(w,f.m,path);sc=next(r for r in walk(path.read_bytes()) if r.typ=='SCPT' and r.id&0xffffff==int(k)+1);self.assertEqual(sc.fields()['SCDA'],dict(compile_script(k,u))['SCDA']);self.assertIn(fid(0x01004000 if kind==KINDS[1] else 0x01000000|int(f.q)),[v for t,v in fields(sc.data()) if t=='SCRO'])
                    d2,b2=timer_wrap(d,canonical,10,'delay');self.assertIsNotNone(timer_detect(d2,b2));self.assertIsNone(detect(d2,b2));d3,b3=wrap(d2,b2,kind,t,n,recurring);self.assertEqual(unwrap(d3,b3)[1],'Set Result to 1\nReturn');self.assertNotEqual(detect(d3,b3).flag,event.flag)
    def test_invalid(self):
        for kind,target,amount in [(KINDS[0],'Caps001',0),(KINDS[1],'Room',2),(KINDS[2],'Quest',32768),(KINDS[0],'Caps001\nReturn',1)]:self.assertRaises(ValueError,wrap,'','',kind,target,amount)
        d,b=wrap('','',KINDS[0],'MissingItem',1);self.assertRaises(ValueError,candidate_script,state(World(size=1)),None,'Event','FTT_E',True,d,b)
    def test_gui(self):
        from app import App
        with TemporaryDirectory() as tmp,patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            a=App(Path(tmp)/'settings.json')
            try:
                a.world.interiors.append(new_cell(a.world,'Event room'));s=open_studio(a);s.geometry('1100x700');a.update();v=s.visual;v.event_dialog();dlg=v.dialog;dlg.kind.set(KINDS[1]);dlg.build();self.assertTrue(dlg.target.get());dlg.apply();a.update();self.assertFalse(dlg.winfo_exists());self.assertEqual(v.event().kind,KINDS[1]);self.assertTrue(s.registered_cells);self.assertTrue(s.dirty());v.graph_add(v.graph.edges[0]);dlg=v.dialog;dlg.inputs['Quantity'].set('257');dlg.apply();self.assertIsNotNone(s.check());s.save();self.assertFalse(s.dirty());self.assertEqual(v.event().kind,KINDS[1]);self.assertEqual(len(v.graph.nodes),3);self.assertTrue(v.event_btn.winfo_ismapped());self.assertTrue(v.save_btn.winfo_ismapped());self.assertTrue(v.guard());self.assertIsNone(v.event());self.assertIn('Caps001 257',s.draft()[4]);s.save();s.new();s.event_example();self.assertEqual(v.event().amount,500);self.assertTrue(s.check())
            finally:a.destroy()
