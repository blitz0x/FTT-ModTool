import unittest,struct,os
from copy import deepcopy
from unittest.mock import patch
from core import walk,export,World,fid,fields
from narrative import state,allocate,validate
from ftt.actors.npc_events import update,compile_script
from ftt.narrative.quest_actions import parse_source
from ftt.narrative.quest_builder import build
import test_narrative

class EventTests(unittest.TestCase):
    def setUp(self):
        f=self.f=test_narrative.NarrativeTests();f.setUp();self.addCleanup(f.doCleanups);self.w=f.w;self.s=state(f.w);self.ed=self.s['quests'][f.q]['edid']
    def test_multiple_blocks_and_references(self):
        f=self.f;k=allocate(self.s);q=deepcopy(self.s['quests'][f.q]);q.update(edid='OtherQuest',topics={});self.s['quests'][k]=q
        update(self.s,f.n,'OnLoad',parse_source(f'SetStage {self.ed} 10',self.s));update(self.s,f.n,'OnDeath',parse_source('SetStage OtherQuest 20',self.s));p=compile_script(f.n,self.s);d=dict(p);code=d['SCDA'];self.assertEqual(code[:4],b'\x1d\0\0\0');self.assertEqual(struct.unpack_from('<HHHI',code,4),(16,6,21,18));second=14+18;self.assertEqual(struct.unpack_from('<HHHIH',code,second),(16,8,10,18,0));self.assertEqual(code[second+12:second+12+14],bytes.fromhex('39100a0002007202006e14000000'));self.assertEqual([b for t,b in p if t=='SCRO'],[f.q,k]);self.assertEqual(struct.unpack('<4sIIIHH',d['SCHR'])[1:],(2,len(code),0,0,1))
        path=f.root/'event.esp';export(self.w,f.m,path);rs=list(walk(path.read_bytes()));npc=next(r for r in rs if r.typ=='NPC_');sc=next(r for r in rs if r.typ=='SCPT');self.assertEqual(npc.fields()['SCRI'],fid(sc.id));self.assertEqual([b for t,b in fields(sc.data()) if t=='SCRO'],[fid(0x01000000|int(f.q)),fid(0x01000000|int(k))]);self.assertEqual(sc.fields()['SCDA'],code)
        pth=f.root/'event.json';self.w.save(pth);self.assertEqual(World.load(pth).narrative,self.s)
    def test_clear_keeps_id_and_reject_original(self):
        f=self.f;rows=parse_source(f'SetStage {self.ed} 10',self.s);update(self.s,f.n,'OnDeath',rows);sid=self.s['npcs'][f.n]['event_script_id'];update(self.s,f.n,'OnDeath',[]);self.assertNotIn('events',self.s['npcs'][f.n]);update(self.s,f.n,'OnLoad',rows);self.assertEqual(self.s['npcs'][f.n]['event_script_id'],sid);before=deepcopy(self.s)
        with self.assertRaises(ValueError):update(self.s,f.n,'OnDeath',[{'kind':'bad'}])
        self.assertEqual(self.s,before);self.s['npcs'][f.n].update(clone=False,placement=None)
        with self.assertRaises(ValueError):validate(self.w)
    def test_wizard_death(self):
        f=self.f;n=allocate(self.s);self.s['npcs'][n]=dict(self.s['npcs'][f.n],edid='Target',name='Target');before=deepcopy(self.s);s,k=build(self.w,'Task',f.n,'Defeat target','Help?','Yes.','Done.','Thanks.',20,death_target=n);self.assertEqual(self.s,before);q=s['quests'][k];self.assertEqual([r['index'] for r in q['stages']],[10,20,100]);self.assertEqual([r['stage'] for r in q['topics'].values()],[0,20]);self.assertEqual(q['script']['variables'],[{'type':'short','name':'TargetDead'}]);self.assertIn('OnDeath',s['npcs'][n]['events']);self.w.narrative=s;validate(self.w);p=f.root/'death.esp';export(self.w,f.m,p);self.assertEqual(sum(r.typ=='SCPT' for r in walk(p.read_bytes())),2)
    def test_event_ui(self):
        from app import App
        from workflows import NARRATIVE
        f=self.f
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):app=App(f.root/'settings.json')
        self.addCleanup(app.destroy);app.world=self.w;app.game_master=f.m;app.select_workflow(NARRATIVE);app.update();panel=app.workflows.narrative_panel;panel.trees['npcs'].selection_set(f.n);panel.update_actions('npcs');self.assertTrue(panel.event_button.instate(['!disabled']));ed=panel.edit_events();ae=ed.edit();ae.add();ae.save();ed.save();self.assertIn('OnDeath',state(self.w)['npcs'][f.n]['events'])
    def test_appearance_bundle_preserves_current_event_script(self):
        from test_project_npc_characters import IndependentNPCs
        from ftt.projects.project_characters import capture
        from ftt.projects.project_npc_characters import key
        import zipfile
        from core import export_archive
        f=IndependentNPCs();f.setUp();self.addCleanup(f.doCleanups);n=f.ids[0];c=f.character(n);c.replace(next(r for r in c.resources if r.editable),f.f.raw);f.w.project_characters[key(n)]=capture(c)
        s=state(f.w);q=allocate(s);s['quests'][q]=dict(edid='EventQuest',name='Quest',priority=50,start=True,stages=[dict(index=10,flag=0,text='Started')],objectives=[],topics={})
        update(s,n,'OnDeath',parse_source('SetStage EventQuest 10',s));out=f.f.root/'event.zip';rep=export_archive(f.w,f.f.m,out)
        with zipfile.ZipFile(out) as a:rs=list(walk(a.read(rep['plugin'])))
        npc=next(r for r in rs if r.typ=='NPC_' and r.id&0xffffff==int(n));sc=next(r for r in rs if r.typ=='SCPT');self.assertEqual(npc.fields()['SCRI'],fid(sc.id))
