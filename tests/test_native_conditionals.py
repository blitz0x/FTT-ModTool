import os,struct,unittest,zipfile
from copy import deepcopy
from unittest.mock import patch
from core import World,export,export_archive,walk,fields,fid
from narrative import allocate,validate
from ftt.narrative.quest_actions import compile_topic,parse_source,source,ready
import test_narrative

class NativeConditionals(unittest.TestCase):
    def setUp(self):
        f=test_narrative.NarrativeTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f;self.s=f.w.narrative;self.q=self.s['quests'][f.q];self.ed=self.q['edid'];self.topic=self.q['topics'][f.t]
    def put(self,src):
        self.topic['actions']=parse_source(src,self.s);return compile_topic(self.topic,self.s)[1]
    def statements(self,code):
        result=[];pos=0
        while pos<len(code):
            op,n=struct.unpack_from('<HH',code,pos);pos+=4;result.append((op,code[pos:pos+n]));pos+=n
        self.assertEqual(pos,len(code));return result
    def test_exact_fixture_and_publish(self):
        e=self.ed
        r=self.put(f'If GetStageDone {e} 20 == 0\nSetStage {e} 20\nRewardXP 100\nElse\nReturn\nEndIf')
        # Expression X/GetStageDone: reference 1, integer stage 20; 2 true statements, 1 else statement.
        expr=bytes.fromhex('20 58 3b 10 0a 00 02 00 72 01 00 6e 14 00 00 00 20 30 20 3d 3d')
        expected=(bytes.fromhex('16 00 19 00 02 00 15 00')+expr+
                  bytes.fromhex('39 10 0a 00 02 00 72 01 00 6e 14 00 00 00 77 11 07 00 01 00 6e 64 00 00 00 17 00 02 00 01 00 1e 00 00 00 19 00 00 00'))
        self.assertEqual(r.code,expected);self.assertEqual(r.refs,(self.f.q,))
        out=self.f.root/'script.esp';export(self.f.w,self.f.m,out);info=next(x for x in walk(out.read_bytes()) if x.typ=='INFO');parts=dict(list(fields(info.data()))[next(i for i,(k,b) in enumerate(fields(info.data())) if k=='NEXT')+1:]);self.assertEqual(parts['SCDA'],expected);self.assertEqual(parts['SCRO'],fid(0x01000000|int(self.f.q)))
    def test_nested_counts_and_precedence(self):
        e=self.ed;r=self.put(f'If GetStage {e} + 2 * 3 >= 10 && GetQuestRunning {e}\nIf (2 + 3) * -4 < 0\nReturn\nElseIf GetQuestCompleted {e}\nReturn\nElse\nCompleteAllObjectives {e}\nEndIf\nElse\nReturn\nEndIf')
        st=self.statements(r.code);self.assertEqual([op for op,b in st],[0x16,0x16,0x1e,0x18,0x1e,0x17,0x11ad,0x19,0x17,0x1e,0x19]);self.assertEqual([struct.unpack_from('<H',b)[0] for op,b in st if op in (0x16,0x17,0x18)],[7,1,1,1,1]);self.assertIn(b' 2 3 * + 10 >=',st[0][1]);self.assertTrue(st[1][1].endswith(b' 2 3 + 4 ~ * 0 <'));self.assertEqual(parse_source(source(self.topic,self.s),self.s),self.topic['actions'])
    def test_quest_rename_and_save_reopen(self):
        k=allocate(self.s);self.s['quests'][k]=dict(edid='AnotherQuest',name='Another',priority=50,start=False,stages=[],objectives=[],topics={});e=self.ed
        r=self.put(f'If GetQuestRunning AnotherQuest == 0\nStartQuest AnotherQuest\nElseIf GetObjectiveDisplayed {e} 10\nStopQuest {e}\nEndIf');self.assertEqual(r.refs,(k,self.f.q));self.s['quests'][k]['edid']='RenamedQuest';self.assertIn('RenamedQuest',source(self.topic,self.s));self.assertEqual(r,compile_topic(self.topic,self.s)[1]);p=self.f.root/'p.json';self.f.w.save(p);w=World.load(p);self.assertEqual(w.narrative,self.s);validate(w);self.assertEqual(compile_topic(w.narrative['quests'][self.f.q]['topics'][self.f.t],w.narrative)[1],r)
    def test_invalid_scripts(self):
        e=self.ed
        for text in ['Else','EndIf','Return 1',f'If GetStage {e}',f'If GetStageDone {e} 999\nEndIf',f'If GetObjectiveCompleted {e} 999\nEndIf',f'If GetStage {e} >=\nEndIf','If 1\nElse\nElse\nEndIf','If 1\nElse\nElseIf 1\nEndIf','If (1 + 2\nEndIf','If 2 ^ 3\nEndIf','RewardXP -1','RewardXP 0','RewardXP 2147483648','short counter','set counter to 1','If MissingVariable\nEndIf']:
            with self.subTest(text=text),self.assertRaisesRegex(ValueError,'Line '):parse_source(text,self.s)
    def test_dlc_remapping_and_atomic_failure(self):
        from core import P,record,group,z
        from dlc import load_data,SLOTS
        from multiworld import add
        f=self.f;h=[('HEDR',P('<fII',1.34,2,0x1000)),('MAST',z('FalloutNV.esm')),('DATA',P('<Q',0))];(f.root/'HonestHearts.esm').write_bytes(record('TES4',0,h,1)+group(0,'QUST',record('QUST',0x1000997,[('EDID',z('DLCQuest'))])))
        self.topic['conditions']=[[dict(kind='Quest stage',ref=SLOTS['honesthearts.esm']<<24|0x997,op='=',value=10)]];r=self.put(f'If GetStage {self.ed} == 10\nSetStage {self.ed} 20\nEndIf');w=add(f.w,'Second','Second',1);out=f.root/'multi.zip';m=load_data(f.root);rep=export_archive(w,m,out)
        with zipfile.ZipFile(out) as a:recs=list(walk(a.read(rep['plugin'])))
        q=next(x for x in recs if x.typ=='QUST');info=next(x for x in recs if x.typ=='INFO');self.assertEqual(info.fields()['SCRO'],fid(q.id));self.assertEqual(info.fields()['SCDA'],r.code)
        d=w.narrative['quests'][f.q]['topics'][f.t];d['actions'].pop();self.assertFalse(ready(d,w.narrative));before=out.read_bytes()
        with self.assertRaisesRegex(ValueError,'EndIf'):export_archive(w,m,out)
        self.assertEqual(before,out.read_bytes())
    def test_ui_advanced_source(self):
        from app import App
        from workflows import NARRATIVE
        from ftt.narrative.dialogue_graph_ui import DialogueGraph
        from ftt.narrative.quest_actions_ui import ActionEditor
        f=self.f
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):app=App(f.root/'settings.json')
        self.addCleanup(app.destroy);app.world=f.w;app.game_master=f.m;app.select_workflow(NARRATIVE);app.update();graph=DialogueGraph(app.workflows.narrative_panel,f.q,f.t);graph.edit_actions();app.update();ed=next(x for x in graph.winfo_children() if isinstance(x,ActionEditor));src=ed.edit_source();app.update();src.editor.delete('1.0','end');src.editor.insert('1.0',f'If GetStage {self.ed} == 10\nSetStage {self.ed} 20\nEndIf');self.assertEqual(len(src.check()),3);src.apply();self.assertTrue(ed.source_only());self.assertEqual(str(ed.add_button.cget('state')),'disabled');ed.save();graph.save();app.update();self.assertEqual(len(f.w.narrative['quests'][f.q]['topics'][f.t]['actions']),3)
