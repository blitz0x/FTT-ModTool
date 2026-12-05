import unittest,zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from core import World,Master,record,group,z,P,U,fid,walk,export_archive,export
from narrative import state,allocate,validate,condition
from multiworld import add,switch,STRIDE
from test_core import Tests as CoreFixture

class NarrativeTests(unittest.TestCase):
    def setUp(self):
        f=CoreFixture();f.setUp();self.addCleanup(f.tearDown);self.root=f.root
        p=f.m.path;p.write_bytes(p.read_bytes()+group(0,'NPC_',record('NPC_',0x777,[('EDID',z('VanillaActor')),('FULL',z('Actor')),('ACBS',b'\0'*24),('RNAM',fid(0x123)),('SCRI',fid(0x124)),('PKID',fid(0x125))])))
        self.m=Master(p);self.w=World(size=1);s=self.w.narrative=state(self.w);self.n=allocate(s);self.q=allocate(s);self.t=allocate(s)
        s['npcs'][self.n]=dict(edid='NVFMT_Merchant',name='Merchant',base=0x777,clone=True,placement=dict(world=0,cell=-1,x=100,y=200,z=8,angle=90))
        s['quests'][self.q]=dict(edid='NVFMT_TestQuest',name='Test quest',priority=50,start=True,stages=[dict(index=10,flag=0,text='Started'),dict(index=20,flag=1,text='Done')],objectives=[dict(index=10,text='Speak to merchant')],topics={self.t:dict(edid='NVFMT_Ask',name='What happened?',speaker=self.n,response='Hello.',stage=10,goodbye=False,once=True)})
    def test_export(self):
        p=self.root/'Story.zip';report=export_archive(self.w,self.m,p);self.assertTrue(report['plugin'].endswith('.esp'))
        with zipfile.ZipFile(p) as a:recs=list(walk(a.read(report['plugin'])))
        by={r.typ:r for r in recs};npc,actor,q,dial,info=(by[t] for t in ('NPC_','ACHR','QUST','DIAL','INFO'))
        self.assertEqual(actor.fields()['NAME'],fid(npc.id));self.assertNotIn('SCRI',npc.fields());self.assertNotIn('PKID',npc.fields());self.assertEqual(dial.fields()['QSTI'],fid(q.id));self.assertEqual(info.path[-1],(7,fid(dial.id)));self.assertEqual(info.fields()['ANAM'],fid(npc.id));self.assertEqual(info.fields()['NAM1'],z('Hello.'));self.assertEqual(info.fields()['CTDA'],condition(58,q.id,10));self.assertEqual(actor.path[-1][0],9)
    def test_switch_and_save(self):
        w=add(self.w,'Other','Other',size=1);self.assertEqual(w.narrative,self.w.narrative);w=switch(w,0);p=self.root/'project.json';w.save(p);self.assertEqual(World.load(p).narrative,w.narrative)
        p=self.root/'Multi.esp';export(w,self.m,p);self.assertEqual(sum(r.typ=='ACHR' for r in walk(p.read_bytes())),1)
    def test_reject_missing_speaker_and_atomic(self):
        p=self.root/'Story.esp';export(self.w,self.m,p);old=p.read_bytes();self.w.narrative['npcs'].clear()
        with self.assertRaisesRegex(ValueError,'speaker'):export(self.w,self.m,p)
        self.assertEqual(p.read_bytes(),old)
    def test_existing_actor(self):
        d=self.w.narrative['npcs'][self.n];d.update(clone=False,placement=None);p=self.root/'Story.esp';export(self.w,self.m,p);recs=list(walk(p.read_bytes()));self.assertFalse(any(r.typ in ('NPC_','ACHR') for r in recs));self.assertEqual(next(r for r in recs if r.typ=='INFO').fields()['ANAM'],fid(0x777))
    def test_interior_placement(self):
        # construct a generated interior using the same schema as the editor
        self.w.interiors=[dict(slot=0,name='Shop',edid='NVFMT_Shop',objects=[],spawn=[4096.,4096.,8.,0.],ambient=96)]
        self.w.narrative['npcs'][self.n]['placement']=dict(world=0,cell=0,x=4096,y=4096,z=8,angle=0)
        p=self.root/'Interior.esp';export(self.w,self.m,p);a=next(r for r in walk(p.read_bytes()) if r.typ=='ACHR');self.assertEqual(a.path[-2:],((6,fid(0x01004000)),(9,fid(0x01004000))))
    def test_ui_workflow(self):
        import os
        from unittest.mock import patch
        from app import App
        from workflows import NARRATIVE,HOME
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.m;a.select_workflow(NARRATIVE);a.update();panel=a.workflows.narrative_panel
        self.assertTrue(panel.trees['npcs'].exists(self.n));self.assertTrue(panel.trees['topics'].exists(self.q+':'+self.t));self.assertTrue(a.shell.world_export.winfo_ismapped())
        from narrative_ui import EditDialog
        dlg=EditDialog(panel,'topics',self.q+':'+self.t);dlg.vars['response'].delete('1.0','end');dlg.vars['response'].insert('1.0','Edited dialogue.');dlg.save();a.update();self.assertEqual(self.w.narrative['quests'][self.q]['topics'][self.t]['response'],'Edited dialogue.')
        a.select_workflow(HOME);a.update();e=a.workflows.home_explorer;self.assertTrue(e.story_tree.exists('topics:'+self.q+':'+self.t));e.select_tab('NPCs & Quests');e.story_tree.selection_set('topics:'+self.q+':'+self.t);e.open_story();a.update();self.assertEqual(a.workflows.narrative_panel.trees['topics'].selection(),(self.q+':'+self.t,))

    def test_accessibility_actions(self):
        import os
        from unittest.mock import patch
        from app import App
        from workflows import NARRATIVE
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.world=World(size=1);a.game_master=None;a.select_workflow(NARRATIVE);a.update();p=a.workflows.narrative_panel
        self.assertTrue(p.actions['npcs'][0].instate(['disabled']));self.assertIn('Load game data',p.hints['npcs'].get());self.assertTrue(p.actions['topics'][0].instate(['disabled']));self.assertIn('quest',p.hints['topics'].get());self.assertTrue(p.actions['quests'][0].instate(['!disabled']))
        self.assertTrue(p.actions['quests'][1].instate(['disabled']));self.assertTrue(p.actions['quests'][2].instate(['disabled']))
        a.world=self.w;a.game_master=self.m;p.refresh();a.update();self.assertTrue(p.actions['topics'][0].instate(['!disabled']));t=p.trees['quests'];t.selection_set(self.q);t.focus(self.q);p.update_actions('quests');self.assertTrue(p.actions['quests'][1].instate(['!disabled']));self.assertTrue(p.actions['quests'][2].instate(['!disabled']))
        with patch.object(p,'edit') as edit:p.actions['quests'][1].invoke();edit.assert_called_once_with('quests',self.q)
        t.selection_remove(self.q);p.update_actions('quests');self.assertTrue(p.actions['quests'][1].instate(['disabled']))
