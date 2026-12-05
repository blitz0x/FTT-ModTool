import os, unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from ftt.gameplay.gameplay_timers import wrap,detect,unwrap
from ftt.gameplay.gameplay_graph import flow,relocate
from ftt.gameplay.gameplay_studio import candidate_script,open_studio
from ftt.gameplay.visual_gameplay import once,prepare_node
from narrative import state
from ftt.narrative.persistent_quests import compile_script
from ftt.narrative.quest_actions import compile_topic
from core import World

class TimerTests(unittest.TestCase):
    def test_roundtrip(self):
        for mode in ('delay','timer'):
            with self.subTest(mode=mode):
                d,b=once('long Result','Set Result to 1\nReturn');d,b=wrap(d,b,10,mode);t=detect(d,b);self.assertIsNotNone(t);self.assertEqual(t.mode,mode)
                s,k=candidate_script(state(World(size=1)),None,'Timer','FTT_TimerTest',True,d,b)
                canonical,result=compile_topic(s['quests'][k]['script'],s,scope=k);self.assertTrue(result.engine_source);self.assertEqual(result.code,bytes.fromhex('1e000000'));self.assertIn(b'GetSecondsPassed',dict(compile_script(k,s))['SCTX']);self.assertEqual(detect(d,canonical),t);self.assertEqual(unwrap(d,canonical)[1],'Set Result to 1\nReturn')
                nodes,edges=flow(canonical.splitlines(),(t.start,t.tail));self.assertEqual(nodes,[t.start,t.start+1]);self.assertEqual(edges[0].slot,t.start);self.assertRaises(ValueError,relocate,canonical.splitlines(),0,t.start,False,(t.start,t.tail));self.assertRaises(ValueError,prepare_node,'Set numeric variable',[t.elapsed,'0'],d,t.names)
                d2,b2=wrap(d,canonical,12,mode);self.assertEqual(d2,d);self.assertEqual(detect(d2,b2).seconds,12);self.assertEqual(unwrap(d2,b2)[1],'Set Result to 1\nReturn')
                w=World(size=1);w.narrative=s
                with TemporaryDirectory() as tmp:
                    p=Path(tmp)/'timer.ftt';w.save(p);self.assertEqual(World.load(p).narrative,s)
        for n in (0,-1,86401,1.5):self.assertRaises(ValueError,wrap,'','',n,'timer')
    def test_export(self):
        import test_narrative
        from core import export,walk,fid
        f=test_narrative.NarrativeTests();f.setUp();self.addCleanup(f.doCleanups)
        d,b=wrap('long Result','Set Result to 7',10,'delay');s,k=candidate_script(state(f.w),None,'Delayed','FTT_Delayed',True,d,b);f.w.narrative=s
        path=f.root/'timer.esp';export(f.w,f.m,path);rows=list(walk(path.read_bytes()));q=next(r for r in rows if r.typ=='QUST' and r.id&0xffffff==int(k));sc=next(r for r in rows if r.typ=='SCPT' and r.id&0xffffff==int(k)+1)
        self.assertEqual(q.fields()['SCRI'],fid(sc.id));self.assertIn(b'GetSecondsPassed',sc.fields()['SCTX']);self.assertEqual(sc.fields()['SCDA'],dict(compile_script(k,s))['SCDA'])
    def test_gui_initial_fit_and_timer(self):
        from app import App
        with TemporaryDirectory() as tmp,patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            a=App(Path(tmp)/'settings.json')
            try:
                s=open_studio(a);s.geometry('1100x700');a.update();v=s.visual;g=v.graph
                self.assertTrue(g.winfo_ismapped());self.assertGreater(g.scale_factor,.3)
                v.configure_timer(10,'delay');a.update();self.assertEqual(v.mode.get(),'delay');self.assertEqual(v.timer().seconds,10)
                v.graph_add(g.edges[0]);dlg=v.dialog;dlg.inputs['Quantity'].set('241');dlg.apply();a.update();self.assertIn('Player.AddItem Caps001 241',s.draft()[4]);self.assertEqual(v.timer().mode,'delay');self.assertIsNotNone(s.check());self.assertGreater(g.scale_factor,.3);self.assertEqual(len(g.nodes),3)
                self.assertTrue(all(k in ('start','end',v.timer().start) for k in g.nodes))
                s.save();key=s.key;a.update();self.assertEqual(v.timer().mode,'delay');self.assertFalse(s.dirty());s.destroy();s=open_studio(a,key);s.geometry('1450x850');a.update();v=s.visual;g=v.graph;self.assertGreater(g.scale_factor,.5);self.assertEqual(v.timer().mode,'delay');self.assertTrue(v.save_btn.winfo_ismapped())
                s.show('Scripts');g.request_fit();a.update();s.show('Events & actions');a.update();self.assertGreater(g.scale_factor,.5)
                g.wheel(type('E',(),{'x':100,'y':100,'delta':120})());z=g.scale_factor;s.geometry('1400x820');a.update();self.assertEqual(g.scale_factor,z)
                v.configure_timer(5,'timer');a.update();self.assertEqual(v.timer().mode,'timer');self.assertIn('Player.AddItem Caps001 241',s.draft()[4]);self.assertIsNotNone(s.check());v.guard();self.assertTrue(v.guarded());self.assertIsNone(v.timer());self.assertIn('Player.AddItem Caps001 241',s.draft()[4])
            finally:a.destroy()
