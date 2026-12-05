import os,unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from ftt.gameplay.gameplay_dataflow import sockets,links,connect
from ftt.gameplay.gameplay_graph import flow
from ftt.gameplay.visual_gameplay import once
from ftt.gameplay.gameplay_studio import candidate_script,open_studio
from core import World
from narrative import state
from ftt.narrative.persistent_quests import compile_script

class DataflowTests(unittest.TestCase):
    def fixture(self,body,decl='long Level\nlong Result\nstring_var SourceMarker'):
        decl,body=once(decl,body);lines=body.splitlines();idx,edges=flow(lines,True);ports=sockets(lines,decl,idx);return decl,lines,edges,ports
    def test_numeric_bind_and_compile(self):
        decl,lines,edges,ports=self.fixture('Let Level := Player.GetLevel\nSet Result to 0\nIf Result > 0\n    Player.AddItem Caps001 223\nEndIf')
        source=next(p for p in ports if p.output and p.value=='Level');target=next(p for p in ports if not p.output and p.node==3)
        rows=connect(lines,decl,edges,ports,source,target);self.assertIn('Set Result to Level','\n'.join(rows))
        idx,e=flow(rows,True);pp=sockets(rows,decl,idx);ll=links(rows,e,pp);self.assertEqual([(a.value,b.node) for a,b in ll],[('Level',3),('Result',4)])
        s,k=candidate_script(state(World(size=1)),None,'Data','FTT_Data',True,decl,'\n'.join(rows));self.assertIn(b'Set Result to Level',dict(compile_script(k,s))['SCTX'])
    def test_types_and_branches(self):
        decl,rows,e,p=self.fixture('If Result > 0\n    Let Level := Player.GetLevel\nEndIf\nSet Result to 0\nLet Text := "hi"\nLet Count := sv_Length Text','long Result\nlong Level\nlong Count\nstring_var Text')
        a=next(x for x in p if x.output and x.value=='Level');b=next(x for x in p if not x.output and x.label=='Value');c=next(x for x in p if not x.output and x.kind=='Text');self.assertRaisesRegex(ValueError,'every execution path',connect,rows,decl,e,p,a,b);self.assertRaisesRegex(ValueError,'Cannot connect Number to Text',connect,rows,decl,e,p,a,c)
        self.assertEqual([(x.value,y.value) for x,y in links(rows,e,p)],[('Text','Text')])
    def test_overwrite_and_guard(self):
        decl,rows,e,p=self.fixture('Let Level := Player.GetLevel\nSet Level to 1\nSet Result to Level\nIf FTT_Granted == 1\n    Return\nEndIf')
        aa=[x for x in p if x.output and x.value=='Level'];target=next(x for x in p if x.node==4 and not x.output);self.assertRaises(ValueError,connect,rows,decl,e,p,aa[0],target);self.assertEqual(links(rows,e,p)[0][0],aa[1]);self.assertFalse(any(x.value=='FTT_Granted' for x in p))
    def test_array_and_string(self):
        decl,rows,e,p=self.fixture('Let A := Ar_List 10, 20, 30\nLet B := Ar_List 1\nLet Count := Ar_Size B\nLet Text := "abc"\nLet Other := "x"\nLet Length := sv_Length Other','array_var A\narray_var B\nlong Count\nstring_var Text\nstring_var Other\nlong Length')
        for name,kind in [('A','Array'),('Text','Text')]:
            src=next(x for x in p if x.output and x.value==name);dst=next(x for x in p if not x.output and x.kind==kind);rows=connect(rows,decl,e,p,src,dst)
        s,k=candidate_script(state(World(size=1)),None,'Data','FTT_Data',True,decl,'\n'.join(rows));source=dict(compile_script(k,s))['SCTX'];self.assertIn(b'Ar_Size A',source);self.assertIn(b'sv_Length Text',source)
    def test_canonical_example(self):
        from ftt.gameplay.gameplay_dataflow import example
        from ftt.narrative.quest_actions import compile_topic
        decl,body=example();s,k=candidate_script(state(World(size=1)),None,'Data','FTT_Data',True,decl,body)
        canonical=compile_topic(s['quests'][k]['script'],s,scope=k)[0];rows=canonical.splitlines();idx,e=flow(rows,True);ports=sockets(rows,decl,idx)
        self.assertEqual([(a.value,b.value) for a,b in links(rows,e,ports)],[('PlayerLevel','PlayerLevel'),('ReadLevel','ReadLevel')]);self.assertIn(b'223',dict(compile_script(k,s))['SCTX'])
    def test_canvas_drag(self):
        from app import App
        with TemporaryDirectory() as d,patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            a=App(Path(d)/'settings.json')
            try:
                s=open_studio(a);s.geometry('1100x700');a.update();v=s.visual;g=v.graph
                decl,body=once('long Level\nlong Result\nstring_var SourceMarker','Let Level := Player.GetLevel\nSet Result to 0')
                v.apply(decl,body);a.update();g.fit();a.update();x,y,src=next(z for z in g.data_ports if z[2].output and z[2].value=='Level');u,w,dst=next(z for z in g.data_ports if not z[2].output)
                g.event_generate('<Button-1>',x=int(x),y=int(y));g.event_generate('<B1-Motion>',x=int(u),y=int(w));g.event_generate('<ButtonRelease-1>',x=int(u),y=int(w));a.update();self.assertIn('Set Result to Level',s.draft()[4]);self.assertEqual(len(g.data_links),1);self.assertIsNotNone(s.check());s.save();a.update();self.assertEqual(len(g.data_links),1);self.assertFalse(s.dirty())
            finally:a.destroy()
