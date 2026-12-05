import unittest,struct,os
from copy import deepcopy
from unittest.mock import patch
import test_narrative
from core import World,walk,fields,fid,export,record,group,z,P
from narrative import validate,state
from ftt.narrative.persistent_quests import update_script,compile_script
from ftt.narrative.quest_actions import parse_source,compile_topic
from ftt.narrative.quest_builder import build

class PersistentQuestTests(unittest.TestCase):
    def setUp(self):
        self.f=test_narrative.NarrativeTests();self.f.setUp();self.addCleanup(self.f.doCleanups);self.w=self.f.w;self.s=state(self.w);self.q=self.f.q;self.ed=self.s['quests'][self.q]['edid']
    def test_local_and_remote_bytes(self):
        update_script(self.s,self.q,'short Counter\nfloat Timer','Set Counter to Counter + 1\nSet Timer to 1.5')
        parts=dict(compile_script(self.q,self.s));code=parts['SCDA'];self.assertEqual(code[:4],bytes.fromhex('1d000000'));self.assertEqual(struct.unpack_from('<HHHI',code,4),(0x10,6,0,len(code)-14));self.assertEqual(code[-4:],bytes.fromhex('11000000'))
        expr=b' s\x01\x00 1 +';body=b's\x01\x00'+struct.pack('<H',len(expr))+expr
        self.assertEqual(code[14:14+4+len(body)],struct.pack('<HH',0x15,len(body))+body)
        row=parse_source(f'Set {self.ed}.Counter to {self.ed}.Counter + 1',self.s);src,result=compile_topic({'actions':row},self.s)
        self.assertEqual(result.refs,(self.q,));expr=b' r\x01\x00s\x01\x00 1 +';body=b'r\x01\x00s\x01\x00'+struct.pack('<H',len(expr))+expr
        self.assertEqual(result.code,struct.pack('<HH',0x15,len(body))+body)
        self.assertEqual(parse_source(src,self.s),row)
    def test_export_and_reopen(self):
        update_script(self.s,self.q,'short Counter\nfloat Timer',f'If Counter == 0\nSet Counter to 1\nSetStage {self.ed} 10\nEndIf')
        self.s['quests'][self.q]['topics'][self.f.t]['actions']=parse_source(f'Set {self.ed}.Timer to 2.5',self.s)
        p=self.f.root/'test.json';self.w.save(p);w=World.load(p);self.assertEqual(w.narrative,self.s)
        path=self.f.root/'test.esp';export(w,self.f.m,path);recs=list(walk(path.read_bytes()));q=next(r for r in recs if r.typ=='QUST');sc=next(r for r in recs if r.typ=='SCPT');self.assertEqual(q.fields()['SCRI'],fid(sc.id));self.assertEqual(sc.id,q.id+1);self.assertEqual(sc.fields()['SCRO'],fid(q.id));self.assertEqual(struct.unpack('<4sIIIHH',sc.fields()['SCHR'])[1:],(1,len(sc.fields()['SCDA']),2,1,1));self.assertEqual([struct.unpack('<I12xB7x',b) for t,b in fields(sc.data()) if t=='SLSD'],[(1,1),(2,0)]);self.assertEqual(next(r for r in recs if r.typ=='INFO').fields()['SCRO'],fid(q.id))
    def test_preserve_variable_slots_and_rollback(self):
        update_script(self.s,self.q,'short Counter','Set Counter to 1');before=deepcopy(self.s)
        for decl,src in [('float Counter',''),('short Other\nshort Counter',''),('short Counter','Set Missing to 1'),('short Counter\nshort Counter','')]:
            with self.subTest(decl=decl,src=src),self.assertRaises(ValueError):update_script(self.s,self.q,decl,src)
            self.assertEqual(self.s,before)
        update_script(self.s,self.q,'short Counter\nfloat Timer','');validate(self.w)
    def test_wizard_transaction_and_export(self):
        old=deepcopy(self.s);s,key=build(self.w,'A task',self.f.n,'Speak to the merchant.','Help?','Yes.','Done.','Thanks.',100);self.assertEqual(old,self.s);q=s['quests'][key];self.assertEqual([x['index'] for x in q['stages']],[10,100]);self.assertEqual([x['stage'] for x in q['topics'].values()],[0,10]);self.assertEqual(q['stages'][-1]['flag'],1);self.assertIn('GetStageDone',compile_topic(list(q['topics'].values())[1],s)[0]);self.w.narrative=s;validate(self.w);path=self.f.root/'wizard.esp';export(self.w,self.f.m,path);self.assertEqual(sum(r.typ=='QUST' for r in walk(path.read_bytes())),2)
    def test_dlc_slot_and_other_quest_variable(self):
        from dlc import load_data,SLOTS
        from narrative import allocate
        from core import export_archive
        import zipfile
        k=allocate(self.s);self.s['quests'][k]=dict(edid='OtherQuest',name='Other',priority=50,start=True,stages=[],objectives=[],topics={})
        update_script(self.s,k,'float Amount','')
        update_script(self.s,self.q,'short Counter','Set Counter to OtherQuest.Amount + 1')
        self.s['quests'][self.q]['topics'][self.f.t]['conditions']=[[dict(kind='Quest stage',ref=SLOTS['honesthearts.esm']<<24|0x997,op='=',value=10)]]
        h=[('HEDR',P('<fII',1.34,2,0x1000)),('MAST',z('FalloutNV.esm')),('DATA',P('<Q',0))]
        (self.f.root/'HonestHearts.esm').write_bytes(record('TES4',0,h,1)+group(0,'QUST',record('QUST',0x1000997,[('EDID',z('DLCQuest'))])))
        out=self.f.root/'script.zip';rep=export_archive(self.w,load_data(self.f.root),out)
        with zipfile.ZipFile(out) as a:recs=list(walk(a.read(rep['plugin'])))
        sc=next(r for r in recs if r.typ=='SCPT' and r.id==(0x02000000|int(self.q)+1));self.assertEqual(sc.fields()['SCRO'],fid(0x02000000|int(k)))
    def test_ui_guided_and_script(self):
        from app import App
        from workflows import NARRATIVE
        from ftt.narrative.quest_builder_ui import QuestBuilder,PersistentScriptEditor
        from ftt.narrative.dialogue_graph_ui import DialogueGraph
        from narrative_ui import EditDialog
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):app=App(self.f.root/'settings.json')
        self.addCleanup(app.destroy);app.world=self.w;app.game_master=self.f.m;app.select_workflow(NARRATIVE);app.update();panel=app.workflows.narrative_panel
        wizard=panel.edit('quests');self.assertIsInstance(wizard,QuestBuilder);wizard.fields['name'].set('Guided');wizard.save();app.update();key=panel.selected('quests');self.assertEqual(state(self.w)['quests'][key]['name'],'Guided');graph=next(x for x in panel.winfo_children() if isinstance(x,DialogueGraph));graph.destroy();ed=panel.persistent_script();self.assertIsInstance(ed,PersistentScriptEditor);ed.decl.insert('1.0','short Counter');ed.body.insert('1.0','Set Counter to 1');ed.save();app.update();self.assertEqual(state(self.w)['quests'][key]['script']['variables'][0]['name'],'Counter');dlg=EditDialog(panel,'quests',key);dlg.vars['name'].set('Renamed');dlg.stages_editor.index.set('50');dlg.stages_editor.text.set('Intermediate stage');dlg.stages_editor.add();self.assertTrue(any(r['index']==50 for r in dlg.stages_editor.value()));dlg.save();self.assertIn('script',state(self.w)['quests'][key]);self.assertTrue(any(r['index']==50 for r in state(self.w)['quests'][key]['stages']))
