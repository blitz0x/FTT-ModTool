import unittest
from copy import deepcopy
from unittest.mock import patch
from core import World,export,walk,fields,fid
from narrative import allocate,validate
from ftt.narrative.dialogue_graph import reachable,warnings,remove_topic,layout
import test_narrative

class GraphTests(unittest.TestCase):
    def setUp(self):
        self.f=test_narrative.NarrativeTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.w=self.f.w;self.s=self.w.narrative;self.q=self.f.q;self.t=self.f.t;self.topics=self.s['quests'][self.q]['topics']
        self.a=allocate(self.s);self.b=allocate(self.s)
        for key,label in ((self.a,'Yes'),(self.b,'No')):
            self.topics[key]=dict(edid='FTT_'+label,name=label,speaker=self.f.n,response='Response '+label,stage=10,goodbye=True,once=False,top_level=False,choices=[])
        self.topics[self.t].update(choices=[self.a,self.b],top_level=True)
    def test_export_and_reload(self):
        p=self.f.root/'graph.json';self.w.save(p);w=World.load(p);self.assertEqual(w.narrative,self.s)
        p=self.f.root/'graph.esp';export(w,self.f.m,p);by={r.id:r for r in walk(p.read_bytes())};base=0x1000000
        for k in (self.t,self.a,self.b):self.assertEqual(by[base+int(k)].fields()['DATA'],bytes((0,2 if k==self.t else 0)))
        info=by[base+int(self.t)+1];self.assertEqual([b for t,b in fields(info.data()) if t=='TCLT'],[fid(base+int(self.a)),fid(base+int(self.b))]);self.assertEqual(warnings(self.topics),[])
    def test_bad_edges(self):
        for edges in ([self.a,self.a],['missing']):
            self.topics[self.t]['choices']=edges
            with self.assertRaises(ValueError):validate(self.w)
        self.topics[self.t]['choices']=[self.a];self.topics[self.t]['goodbye']=True
        with self.assertRaisesRegex(ValueError,'Ending'):validate(self.w)
    def test_multi_speaker_and_unreachable(self):
        self.topics[self.t]['choices']=[self.a];self.assertEqual(reachable(self.topics),{self.t,self.a});self.assertIn('Unreachable: No',warnings(self.topics))
        n=allocate(self.s);self.s['npcs'][n]=dict(self.s['npcs'][self.f.n],edid='FTT_Other',name='Other',placement=None);self.topics[self.a]['speaker']=n
        with self.assertRaisesRegex(ValueError,'same NPC'):validate(self.w)
        self.topics[self.t]['choices']=[];self.topics[self.a]['top_level']=True;validate(self.w)
    def test_cycle_reuse_and_remove(self):
        self.topics[self.a].update(goodbye=False,choices=[self.t]);validate(self.w);self.assertEqual(set(layout(self.topics)),set(self.topics));self.assertEqual(reachable(self.topics),set(self.topics));remove_topic(self.topics,self.a);self.assertEqual(self.topics[self.t]['choices'],[self.b]);validate(self.w)
    def test_ui_save_and_legacy_editor(self):
        import os
        from app import App
        from workflows import NARRATIVE
        from ftt.narrative.dialogue_graph_ui import DialogueGraph
        from narrative_ui import EditDialog
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):app=App(self.f.root/'settings.json')
        self.addCleanup(app.destroy);app.world=self.w;app.game_master=self.f.m;app.select_workflow(NARRATIVE);app.update();panel=app.workflows.narrative_panel
        graph=DialogueGraph(panel,self.q,self.t);app.update();graph.add_node(False);new=graph.current;graph.name.set('Third choice');graph.response.delete('1.0','end');graph.response.insert('1.0','Third reply');graph.goodbye.set(True);graph.save();app.update()
        topics=self.w.narrative['quests'][self.q]['topics'];self.assertEqual(topics[new]['name'],'Third choice');self.assertEqual(topics[self.t]['choices'],[self.a,self.b,new]);self.assertIn('graph_pos',topics[new]);self.assertTrue(panel.trees['topics'].exists(self.q+':'+new))
        app.undo_action();app.update();self.assertNotIn(new,app.world.narrative['quests'][self.q]['topics']);app.redo_action();app.update();self.w=app.world;self.assertIn(new,self.w.narrative['quests'][self.q]['topics'])
        dlg=EditDialog(panel,'topics',self.q+':'+self.t);dlg.vars['name'].set('Renamed');dlg.save();app.update();self.assertEqual(self.w.narrative['quests'][self.q]['topics'][self.t]['choices'],[self.a,self.b,new])
