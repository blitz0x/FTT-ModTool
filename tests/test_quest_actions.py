import unittest,os,zipfile
from copy import deepcopy
from unittest.mock import patch
from core import P,U,World,export,export_archive,walk,fields,fid,record,group,z
from narrative import allocate,validate
from ftt.narrative.quest_actions import source,pending,script_parts,ready,compile_topic,parse_source
import test_narrative

class QuestActions(unittest.TestCase):
    def setUp(self):
        f=test_narrative.NarrativeTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f;self.w=f.w;self.s=self.w.narrative;self.topic=self.s['quests'][f.q]['topics'][f.t]
        self.topic['actions']=[dict(kind='Set stage',quest=f.q,index=20),dict(kind='Complete objective',quest=f.q,index=10)]
    def test_native_bytes_and_publish(self):
        f=self.f;validate(self.w);self.assertEqual(pending(self.s),[])
        # Native statement framing and tagged values, literal fixtures independent of emitter.
        expected=bytes.fromhex('39 10 0a 00 02 00 72 01 00 6e 14 00 00 00 a2 11 0f 00 03 00 72 01 00 6e 0a 00 00 00 6e 01 00 00 00')
        src,c=compile_topic(self.topic,self.s);self.assertEqual(c.code,expected);self.assertEqual(c.refs,(f.q,));self.assertEqual(U('<IIIHH',c.header,4),(1,len(expected),0,0,1))
        out=f.root/'play.esp';export(self.w,f.m,out);info=next(r for r in walk(out.read_bytes()) if r.typ=='INFO');parts=list(fields(info.data()));end=parts[next(i for i,(k,b) in enumerate(parts) if k=='NEXT')+1:];d=dict(end)
        self.assertEqual(d['SCDA'],expected);self.assertEqual(d['SCRO'],fid(0x1000000|int(f.q)));self.assertEqual(d['SCTX'].decode(),src.replace('\n','\r\n'));self.assertEqual(d['SCHR'],c.header)
        self.topic['actions'][0]['index']=999;old=out.read_bytes()
        with self.assertRaisesRegex(ValueError,'index does not exist'):export(self.w,f.m,out)
        self.assertEqual(out.read_bytes(),old)
    def test_legacy_cache_ignored_and_recompile(self):
        f=self.f;self.topic['compiled_actions']={'source':'stale','header':'bad','code':'010203','refs':[]}
        path=f.root/'story.json';self.w.save(path);w=World.load(path);self.assertEqual(w.narrative,self.s)
        p=f.root/'story.zip';report=export_archive(w,f.m,p)
        with zipfile.ZipFile(p) as a:info=next(r for r in walk(a.read(report['plugin'])) if r.typ=='INFO')
        self.assertEqual(info.fields()['SCDA'],compile_topic(self.topic,self.s)[1].code);self.assertNotEqual(info.fields()['SCDA'],b'\x01\x02\x03')
        d=w.narrative['quests'][f.q]['topics'][f.t];d['actions'][0]['index']=10;self.assertTrue(ready(d,w.narrative));self.assertNotEqual(compile_topic(d,w.narrative)[1].code,info.fields()['SCDA'])
        d['actions']=[];self.assertEqual(dict(script_parts(d,w.narrative,int))['SCDA'],b'')
    def test_all_opcodes_multiple_references(self):
        f=self.f;k=allocate(self.s);self.s['quests'][k]=dict(edid='OtherQuest',name='Other',priority=50,start=False,stages=[],objectives=[],topics={})
        self.topic['actions']=[dict(kind=kind,quest=(k if kind in ('Start quest','Stop quest') else f.q),index=(None if kind in ('Start quest','Stop quest') else 10)) for kind in ('Start quest','Set stage','Show objective','Hide objective','Complete objective','Reopen objective','Stop quest')]
        src,r=compile_topic(self.topic,self.s);self.assertEqual(r.refs,(k,f.q));self.assertEqual(r.code,bytes.fromhex('36 10 05 00 01 00 72 01 00 39 10 0a 00 02 00 72 02 00 6e 0a 00 00 00 a3 11 0f 00 03 00 72 02 00 6e 0a 00 00 00 6e 01 00 00 00 a3 11 0f 00 03 00 72 02 00 6e 0a 00 00 00 6e 00 00 00 00 a2 11 0f 00 03 00 72 02 00 6e 0a 00 00 00 6e 01 00 00 00 a2 11 0f 00 03 00 72 02 00 6e 0a 00 00 00 6e 00 00 00 00 37 10 05 00 01 00 72 01 00'))
        self.assertEqual(parse_source(src.lower()+' ; done',self.s),self.topic['actions'])
        parts=script_parts(self.topic,self.s,lambda key:0x04000000|int(key));self.assertEqual([b for t,b in parts if t=='SCRO'],[fid(0x04000000|int(k)),fid(0x04000000|int(f.q))])
    def test_manual_source_validation(self):
        f=self.f;ed=self.s['quests'][f.q]['edid'];self.assertEqual(parse_source(f'; hi\nSetStage {ed}, 20\nSetObjectiveCompleted {ed} 10 1',self.s),self.topic['actions'])
        for text in (f'If GetStage {ed}',f'SetStage {ed} 999',f'SetStage {ed} 10 extra',f'SetObjectiveDisplayed {ed} 10 2','StartQuest missing',f'SetStage {ed} -1',f'SetStage {ed} 1.5'):
            with self.subTest(text=text),self.assertRaisesRegex(ValueError,'Line 1:'):parse_source(text,self.s)
    def test_dlc_multiworld_actual_export(self):
        from dlc import load_data,SLOTS
        from multiworld import add
        f=self.f;h=[('HEDR',P('<fII',1.34,2,0x1000)),('MAST',z('FalloutNV.esm')),('DATA',P('<Q',0))]
        (f.root/'HonestHearts.esm').write_bytes(record('TES4',0,h,1)+group(0,'QUST',record('QUST',0x1000997,[('EDID',z('DLCQuest'))])))
        self.topic['conditions']=[[dict(kind='Quest stage',ref=SLOTS['honesthearts.esm']<<24|0x997,op='=',value=10)]]
        w=add(self.w,'Second','Second',1);out=f.root/'multi.zip';rep=export_archive(w,load_data(f.root),out)
        with zipfile.ZipFile(out) as a:recs=list(walk(a.read(rep['plugin'])))
        q=next(r for r in recs if r.typ=='QUST');info=next(r for r in recs if r.typ=='INFO')
        self.assertEqual(q.id,0x02000000|int(f.q));self.assertEqual(info.fields()['SCRO'],fid(q.id));self.assertEqual(info.fields()['SCDA'],compile_topic(self.topic,self.s)[1].code)
    def test_validate_action_targets(self):
        f=self.f
        for row in [dict(kind='Set stage',quest=f.q,index=999),dict(kind='Show objective',quest='missing',index=10),dict(kind='Start quest',quest=f.q,index=1)]:
            self.topic['actions']=[row]
            with self.assertRaises(ValueError):validate(self.w)
    def test_cross_quest_start(self):
        key=allocate(self.s);self.s['quests'][key]=dict(edid='OtherQuest',name='Other',priority=50,start=False,stages=[],objectives=[],topics={});self.topic['actions']=[dict(kind='Start quest',quest=key,index=None)];validate(self.w);self.assertEqual(source(self.topic,self.s),'StartQuest OtherQuest')
    def test_ui(self):
        from app import App
        from workflows import NARRATIVE
        from ftt.narrative.dialogue_graph_ui import DialogueGraph
        from ftt.narrative.quest_actions_ui import ActionEditor,CompilationWindow,SourceEditor
        f=self.f
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):app=App(f.root/'settings.json')
        self.addCleanup(app.destroy);app.world=self.w;app.game_master=f.m;app.select_workflow(NARRATIVE);app.update();panel=app.workflows.narrative_panel
        graph=DialogueGraph(panel,f.q,f.t);app.update();graph.edit_actions();app.update();ed=next(x for x in graph.winfo_children() if isinstance(x,ActionEditor));ed.kind.set('Show objective');ed.targets();ed.add();src=ed.edit_source();app.update();self.assertIsInstance(src,SourceEditor);self.assertEqual(len(src.check()),3);src.apply();ed.save();app.update();graph.save();app.update();self.assertEqual(len(self.w.narrative['quests'][f.q]['topics'][f.t]['actions']),3)
        cw=CompilationWindow(panel);app.update();self.assertEqual(len(cw.items),1);self.assertIn('SetObjectiveDisplayed',cw.selected_source());cw.destroy()
