import struct,unittest
from core import record,walk,z,fields,fid,export
from narrative import state
from object_events import update
from ftt.narrative.quest_actions import parse_source,compile_topic
from ftt.gameplay.script_references import bind,validate_interactions
from ftt.gameplay.visual_gameplay import identify,make_line,INTERACTION_FORMS,FORMS,READ_FORMS,prepare_node
import test_object_events

class InteractionTests(unittest.TestCase):
    def setUp(self):
        self.f=test_object_events.ObjectEventTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.w=self.f.w;self.s=state(self.w)
        base=0x01801001
        r=next(walk(record('DOOR',base,[('EDID',z('FTT_TestDoor')),('FULL',z('Test door')),('MODL',z('test.nif'))])))
        self.w.custom_records[str(base)]=dict(type='DOOR',origin='test:2',masters=['falloutnv.esm'],flags=0,version=r.version,raw=r.raw.hex())
        self.obj=dict(slot=1,base=base,x=300,y=400,offset=0,angle=0,scale=1);self.w.objects.append(self.obj);self.key=bind(self.obj)
    def test_roundtrip_and_export(self):
        k=self.key;src=f'If {k}.GetLocked > 0\n{k}.Unlock\n{k}.SetOpenState 1\nElse\n{k}.SetOpenState 0\n{k}.Lock 25\nEndIf\n{k}.Activate Player 0'
        rows=parse_source(src,self.s,attached=True);canonical,result=compile_topic({'actions':rows},self.s,attached=True)
        self.assertEqual(rows,parse_source(canonical,self.s,attached=True));self.assertEqual(result.refs,(k,0x14))
        pre=b'\x1c\x00\x01\x00'
        for opcode,n in [(0x1072,25),(0x10dd,1),(0x10dd,0)]:self.assertIn(pre+struct.pack('<HHHci',opcode,7,1,b'n',n),result.code)
        self.assertIn(pre+struct.pack('<HHH',0x1073,2,0),result.code)
        self.assertIn(pre+struct.pack('<HHHcHci',0x100d,10,2,b'r',2,b'n',0),result.code)
        update(self.s,self.f.key,'OnActivate',rows);validate_interactions(self.w,self.s,self.f.m)
        p=self.f.root/'Interactions.esp';export(self.w,self.f.m,p);rs=list(walk(p.read_bytes()));sc=next(r for r in rs if r.typ=='SCPT');r=next(r for r in rs if r.fields().get('EDID')==z(k));self.assertEqual([b for t,b in fields(sc.data()) if t=='SCRO'],[fid(r.id),fid(0x14)]);self.assertIn(result.code,sc.fields()['SCDA'])
    def test_invalid_arguments_and_subjects(self):
        k=self.key
        for src in ['Lock 25','Activate Player 0',f'{k}.Lock 300',f'{k}.SetOpenState 2',f'{k}.Activate Player 1',f'{k}.Activate', 'If Player.GetLocked == 1\nEndIf','If GetOpenState == 1\nEndIf']:
            with self.subTest(src=src),self.assertRaises(ValueError):parse_source(src,self.s,attached=True)
    def test_incompatible_target(self):
        k=bind(self.w.objects[0]);update(self.s,self.f.key,'OnActivate',parse_source(k+'.Lock 25',self.s,attached=True))
        with self.assertRaisesRegex(ValueError,'cannot target'):validate_interactions(self.w,self.s,self.f.m)
        with self.assertRaisesRegex(ValueError,'cannot target'):export(self.w,self.f.m,self.f.root/'bad.esp')
    def test_forms(self):
        for name in INTERACTION_FORMS:
            args=[{'Target':self.key,'Lock level':'25','Lock state':'1','Open state':'3','Comparison':'==','Item':'Caps001','Quantity':'10','Target attribute':'Health','Actor state':'0','Amount':'10','X offset':'0','Y offset':'0','Z offset':'32','Variable':'ReadResult'}[x] for x in FORMS[name][0]]
            line=make_line(name,args);self.assertEqual(identify(line),(name,args))
            if name in READ_FORMS:
                from ftt.gameplay.gameplay_studio import candidate_script
                decl,line=prepare_node(name,args,'',None);candidate_script(self.s,None,'Read','FTT_ReadTest',True,decl,line)
            else:parse_source(line+ ('\nEndIf' if name.startswith('If ') else ''),self.s)
    def test_picker_and_graph(self):
        import os
        from unittest.mock import patch
        from app import App
        from ftt.gameplay.gameplay_studio import open_studio
        from ftt.gameplay.script_reference_picker import ReferenceTargetPicker
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.f.m
        s=open_studio(a);s.show('Script attachments');a.update();s.object_tree.selection_set(self.f.key);ed=s.open_object_events();g=ed.edit_graph();a.update();v=g.visual
        v.graph_add(v.graph.edges[0]);dlg=v.dialog;dlg.form.set('Open target door / activator');dlg.build();dlg.pick_target();a.update();picker=next(x for x in dlg.winfo_children() if isinstance(x,ReferenceTargetPicker));self.assertEqual(len(picker.items),2);picker.destroy()
        dlg.form.set('Lock target');dlg.build();dlg.pick_target();a.update();picker=next(x for x in dlg.winfo_children() if isinstance(x,ReferenceTargetPicker));self.assertEqual(len(picker.items),1);picker.tree.selection_set('0');picker.choose();self.assertEqual(dlg.inputs['Target'].get(),self.key);dlg.inputs['Lock level'].set('25');dlg.apply();a.update();self.assertIn(self.key+'.Lock 25',g.draft()[4]);g.save();ed.save();a.update();self.assertEqual(state(a.world)['object_events'][self.f.key]['events']['OnActivate'][0]['command'],'Lock')
