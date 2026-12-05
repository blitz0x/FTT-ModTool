import os,struct,unittest
from copy import deepcopy
from unittest.mock import patch
from core import export,walk,fields,fid,PERSIST,World
from narrative import state,validate
from object_events import update
from ftt.narrative.quest_actions import parse_source,compile_topic
from ftt.gameplay.script_references import bind,index,ids
from ftt.construction.construction import copies,group_copies
from ftt.gameplay.visual_gameplay import identify,make_line
import test_object_events

class CrossObjectTests(unittest.TestCase):
    def setUp(self):
        self.f=test_object_events.ObjectEventTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.w=self.f.w;self.s=state(self.w)
        self.target=dict(slot=1,base=int(self.f.key),x=300,y=400,offset=0,angle=0,scale=1)
        self.w.objects.append(self.target);self.key=bind(self.target)
    def attach(self):
        src=f'If {self.key}.GetScale < 1.5\n{self.key}.SetScale 2\nElse\n{self.key}.SetScale 1\nEndIf'
        rows=parse_source(src,self.s,attached=True);update(self.s,self.f.key,'OnActivate',rows);return rows
    def test_export_and_identity(self):
        rows=self.attach();self.target['x']=500;validate(self.w)
        src,result=compile_topic({'actions':rows},self.s,attached=True);self.assertEqual(result.refs,(self.key,));self.assertEqual(parse_source(src,self.s,attached=True),rows)
        self.assertIn(b'\x1c\x00\x01\x00'+struct.pack('<HHHcd',0x113c,11,1,b'z',2.),result.code)
        p=self.f.root/'Cross.esp';export(self.w,self.f.m,p);rs=list(walk(p.read_bytes()));r=next(r for r in rs if r.fields().get('EDID')==self.key.encode()+b'\0');sc=next(r for r in rs if r.typ=='SCPT')
        self.assertEqual(r.id,0x01003001);self.assertTrue(r.flags&PERSIST);self.assertEqual(r.path[-2:],((6,fid(0x01000801)),(8,fid(0x01000801))));self.assertEqual([b for t,b in fields(sc.data()) if t=='SCRO'],[fid(r.id)])
        self.assertEqual(next(r for r in rs if r.typ=='REFR' and r.id==0x01003000).flags&PERSIST,0)
        p=self.f.root/'Cross.ftt';self.w.save(p);validate(World.load(p));self.assertIn(self.key,index(World.load(p)))
    def test_delete_and_slot_reuse(self):
        self.attach();self.w.objects.remove(self.target);self.w.objects.append({k:v for k,v in self.target.items() if k!='script_uid'})
        with self.assertRaisesRegex(ValueError,'removed or excluded'):validate(self.w)
    def test_copy_is_independent(self):
        for new in (copies(self.w,self.target,1,10,0,0),group_copies(self.w,[self.target],1,10,0,0)):
            self.assertNotIn('script_uid',new[0]);self.assertNotEqual(bind(new[0]),self.key)
    def test_multiple_worlds_and_interior(self):
        from multiworld import add,switch,STRIDE
        from interiors import new_cell
        self.attach();self.w.objects.remove(self.target)
        w=add(self.w,'Second','FTT_Second',size=1);self.target['base']=0x101;c=new_cell(w,'Test room');w.interiors.append(c);c['objects'].append(self.target)
        w=switch(w,0);p=self.f.root/'Multi.esp';export(w,self.f.m,p);rs=list(walk(p.read_bytes()));r=next(r for r in rs if r.fields().get('EDID')==self.key.encode()+b'\0');sc=next(r for r in rs if r.typ=='SCPT')
        self.assertEqual(r.id,0x01010001+STRIDE);self.assertEqual([b for t,b in fields(sc.data()) if t=='SCRO'],[fid(r.id)]);self.assertTrue(r.flags&PERSIST)
        w.export_exclusions=['location:1:0'];from export_selection import plan
        self.assertTrue(any('removed or excluded' in e for e in plan(w,self.f.m)[2]))
    def test_graph_picker(self):
        from app import App
        from ftt.gameplay.gameplay_studio import open_studio
        from ftt.gameplay.script_reference_picker import ReferenceTargetPicker
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.f.m;s=open_studio(a);s.show('Script attachments');a.update();s.object_tree.selection_set(self.f.key);ed=s.open_object_events();g=ed.edit_graph();a.update();v=g.visual
        v.graph_add(v.graph.edges[0]);dlg=v.dialog;dlg.form.set('Set target scale');dlg.build();dlg.pick_target();a.update();picker=next(x for x in dlg.winfo_children() if isinstance(x,ReferenceTargetPicker));picker.tree.selection_set('1');picker.choose();self.assertEqual(dlg.inputs['Target'].get(),self.key);dlg.inputs['Scale'].set('2');dlg.apply();a.update();self.assertIn(self.key+'.SetScale 2',g.draft()[4]);g.save();ed.save();a.update();self.assertEqual(state(a.world)['object_events'][self.f.key]['events']['OnActivate'][0]['subject'],self.key)
    def test_background_compilation(self):
        from ftt.gameplay.gameplay_studio import candidate_script
        q,k=candidate_script(self.s,None,'Cross target','FTT_Gameplay_Cross',True,'',self.key+'.Disable');self.w.narrative=q;validate(self.w);p=self.f.root/'Quest.esp';export(self.w,self.f.m,p);rs=list(walk(p.read_bytes()));sc=next(r for r in rs if r.typ=='SCPT');self.assertIn(fid(0x01003001),[b for t,b in fields(sc.data()) if t=='SCRO'])

    def test_picker_assigns_identity_and_blocks_deletion(self):
        from app import App
        from ftt.gameplay.script_reference_picker import ReferenceTargetPicker
        from ftt.gameplay.script_references import require_not_targeted,asset_name
        self.target.pop('script_uid');out=[]
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.f.m
        picker=ReferenceTargetPicker(a,a,out.append);a.update();self.assertEqual(asset_name(self.w,self.f.m,0,self.target),'Test button');picker.tree.selection_set('1');picker.choose();self.assertEqual(out,[self.target['script_uid']]);self.key=out[0]
        self.attach();self.assertRaises(ValueError,require_not_targeted,self.w,[self.target])
        require_not_targeted(self.w,[self.w.objects[0]])
        update(self.s,self.f.key,'OnActivate',[]);require_not_targeted(self.w,[self.target])
