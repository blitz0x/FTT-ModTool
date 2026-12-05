import os,unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from ftt.gameplay.gameplay_graph import flow,relocate,valid_layout,source_digest
from ftt.gameplay.visual_gameplay import once,guard_name
from ftt.gameplay.gameplay_studio import candidate_script,open_studio
from core import World
from narrative import state
from ftt.narrative.persistent_quests import compile_script

class GraphTests(unittest.TestCase):
    def test_branch_flow(self):
        lines=['If Count == 1','Player.AddItem Caps001 10','ElseIf Count == 2','Player.AddItem Caps001 20','Else','Player.AddItem Caps001 30','EndIf','Player.AddItem Caps001 40']
        nodes,edges=flow(lines);pairs={(e.source,e.target,e.label) for e in edges}
        for pair in [('start',0,''),(0,1,'True'),(0,2,'False'),(1,6,''),(2,3,'True'),(2,4,'False'),(3,6,''),(4,5,''),(5,6,''),(6,7,''),(7,'end','')]:self.assertIn(pair,pairs)
        self.assertEqual(next(e for e in edges if e.source==2 and e.label=='False').slot,5)
        self.assertIsNone(next(e for e in edges if e.source==0 and e.label=='False').slot)
        self.assertRaises(ValueError,flow,['If Count == 1'])
    def test_nested_branches(self):
        rows=['If Count == 1','If Count == 2','Return','EndIf','Else','Player.AddItem Caps001 20','EndIf'];_,edges=flow(rows);pairs={(e.source,e.target,e.label) for e in edges}
        self.assertIn((1,3,'False'),pairs);self.assertIn((3,6,''),pairs);self.assertIn((2,'end',''),pairs)
    def test_relocation(self):
        decl,body=once('short Count','Player.AddItem Caps001 1\nIf Count == 1\n    Player.AddItem Caps001 2\nEndIf\nPlayer.AddItem Caps001 3');rows=body.splitlines()
        _,edges=flow(rows,True);edge=next(e for e in edges if e.source==3 and e.label=='False');new,i=relocate(rows,6,edge.slot,edge.add_else,True)
        self.assertEqual(new[i].strip(),'Player.AddItem Caps001 3');self.assertEqual(new[i-1].strip(),'Else');self.assertTrue(guard_name(decl,'\n'.join(new)))
        s,k=candidate_script(state(World(size=1)),None,'Graph','FTT_Graph',True,decl,'\n'.join(new));self.assertIn(b'Else',dict(compile_script(k,s))['SCTX'])
        self.assertRaises(ValueError,relocate,rows,3,4,False,True);self.assertRaises(ValueError,relocate,rows,1,4,False,True)
        new,i=relocate(rows,3,2,False,True);self.assertEqual(i,2);self.assertEqual(new[2].strip(),'If Count == 1');self.assertEqual(new[4].strip(),'EndIf')
    def test_gui_graph_authoring(self):
        from app import App
        with TemporaryDirectory() as d,patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            a=App(Path(d)/'settings.json')
            try:
                s=open_studio(a);s.geometry('1100x700');a.update();v=s.visual;g=v.graph
                self.assertEqual(s.page,'Events & actions');self.assertTrue(g.winfo_ismapped());self.assertGreater(g.winfo_height(),180);self.assertTrue(v.save_btn.winfo_ismapped());self.assertNotIn(str(s.right),s.panes.panes())
                # Add via trigger connector, then search for a condition.
                v.graph_add(g.edges[0]);dlg=v.dialog;dlg.node_search.set('player has items');self.assertEqual(dlg.form.get(),'If player has items');dlg.inputs['Quantity'].set('2');dlg.apply();a.update();self.assertTrue(v.guarded());self.assertIn('If Player.GetItemCount Caps001 == 2',s.draft()[4]);condition=next(k for k,n in g.nodes.items() if n[2]=='condition')
                true=next(e for e in g.edges if e.source==condition and e.label=='True');v.graph_add(true);dlg=v.dialog;dlg.inputs['Quantity'].set('211');dlg.apply();a.update();self.assertIn('Player.AddItem Caps001 211',s.draft()[4]);
                false=next(e for e in g.edges if e.source==condition and e.label=='False');v.graph_add(false);dlg=v.dialog;dlg.inputs['Quantity'].set('19');dlg.apply();a.update();self.assertIn('Else\n        Player.AddItem Caps001 19',s.draft()[4]);self.assertIsNotNone(s.check())
                # Rewire true action to trigger output (outside condition, inside guard).
                action=next(i for i,l in enumerate(v.lines()) if '211' in l);v.graph_move(action,g.edges[0]);a.update();self.assertEqual(v.lines()[2].strip(),'Player.AddItem Caps001 211');self.assertTrue(v.guarded());self.assertIsNotNone(s.check())
                v.toggle_view();a.update();self.assertTrue(v.tree.winfo_ismapped());v.toggle_view();a.update();self.assertTrue(g.winfo_ismapped());s.toggle_graph_library();a.update();self.assertIn(str(s.right),s.panes.panes());s.toggle_graph_library();s.save();self.assertFalse(s.dirty());key=s.key;s.show('Scripts');s.show('Events & actions');a.update();self.assertEqual(s.key,key);self.assertTrue(v.guarded());self.assertTrue(any(e.label=='False' for e in g.edges))
            finally:a.destroy()

    def test_layout_and_mouse_interactions(self):
        from app import App
        with TemporaryDirectory() as d,patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            a=App(Path(d)/'settings.json')
            try:
                s=open_studio(a);s.geometry('1100x700');a.update();v=s.visual;g=v.graph;g.fit()
                # Exercise actual Canvas event bindings, not just editor helpers.
                x,y,edge=next(p for p in g.ports if p[2].source=='start');g.event_generate('<Button-1>',x=int(x),y=int(y));g.event_generate('<ButtonRelease-1>',x=int(x),y=int(y));a.update();self.assertTrue(v.dialog.winfo_exists());v.dialog.inputs['Quantity'].set('211');v.dialog.apply();a.update()
                g.fit();node=next(i for i,n in g.nodes.items() if n[2]=='action');x,y,r,b=g.boxes[node];x=int((x+r)/2);y=int(y+12*g.scale_factor);before=g.positions[node];g.event_generate('<Button-1>',x=x,y=y);g.event_generate('<B1-Motion>',x=x+22,y=y+25);g.event_generate('<ButtonRelease-1>',x=x+22,y=y+25);a.update();self.assertNotEqual(before,g.positions[node]);self.assertTrue(g.layout_dirty)
                expected=tuple(round(z,2) for z in g.positions[node]);s.save();a.update();key=s.key;q=state(a.world)['quests'][key];self.assertTrue(valid_layout(q['graph_layout']));self.assertEqual(tuple(q['graph_layout']['positions'][str(node)]),expected);self.assertFalse(s.dirty());self.assertEqual(tuple(g.positions[node]),expected)
                data=compile_script(key,state(a.world));copy_state=__import__('copy').deepcopy(state(a.world));copy_state['quests'][key].pop('graph_layout');self.assertEqual(data,compile_script(key,copy_state))
                p=Path(d)/'graph.ftt';a.world.save(p);self.assertEqual(World.load(p).narrative['quests'][key]['graph_layout'],q['graph_layout']);s.destroy();s=open_studio(a,key);a.update();self.assertEqual(tuple(s.visual.graph.positions[node]),expected);self.assertFalse(s.dirty())
            finally:a.destroy()
    def test_layout_validation(self):
        self.assertTrue(valid_layout({'source':source_digest(''),'positions':{'start':[1.,2.],'2':[3,4]}}))
        self.assertFalse(valid_layout({'source':source_digest(''),'positions':{'start':[float('nan'),2]}}))
        self.assertFalse(valid_layout({'source':source_digest(''),'positions':{'start':[10**1000,2]}}))
        self.assertFalse(valid_layout({'source':'bad','positions':{}}))
