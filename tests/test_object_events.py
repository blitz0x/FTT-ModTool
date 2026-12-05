import unittest,os,struct
from unittest.mock import patch
from core import Master,World,record,group,z,fid,walk,fields,export
from narrative import state,validate
from object_events import objects,update,compile_script
from ftt.narrative.quest_actions import parse_source
from ftt.gameplay.gameplay_studio import open_studio
import test_core

class ObjectEventTests(unittest.TestCase):
    def setUp(self):
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown);self.root=f.root
        p=f.m.path;p.write_bytes(p.read_bytes()+group(0,'MISC',record('MISC',15,[('EDID',z('Caps001'))])))
        self.m=Master(p);self.w=World(size=1);self.w.narrative=state(self.w);self.key=str(0x01801000)
        r=next(walk(record('ACTI',int(self.key),[('EDID',z('FTT_TestButton')),('FULL',z('Test button')),('MODL',z('test.nif'))])))
        self.w.custom_records[self.key]=dict(type='ACTI',origin='test:1',masters=['falloutnv.esm'],flags=0,version=r.version,raw=r.raw.hex());self.w.objects=[dict(slot=0,base=int(self.key),x=100,y=200)]
    def test_export(self):
        s=state(self.w);update(s,self.key,'OnActivate',parse_source('Player.AddItem Caps001 283',s));validate(self.w)
        d=s['object_events'][self.key];parts=dict(compile_script(d,s));self.assertIn(b'Begin OnActivate',parts['SCTX']);self.assertEqual(struct.unpack_from('<HHHIH',parts['SCDA'],4)[:3],(0x10,8,2));self.assertEqual(struct.unpack_from('<H',parts['SCDA'],14)[0],0)
        p=self.root/'Event.esp';export(self.w,self.m,p);rs=list(walk(p.read_bytes()));a=next(r for r in rs if r.typ=='ACTI');script=next(r for r in rs if r.typ=='SCPT');self.assertEqual(a.fields()['SCRI'],fid(script.id));self.assertEqual(script.fields()['SCDA'],parts['SCDA']);self.assertFalse(any(r.typ=='QUST' for r in rs));self.assertEqual([b for t,b in fields(script.data()) if t=='SCRO'],[fid(0x14),fid(15)])
        project=self.root/'Test.ftt';self.w.save(project);self.assertEqual(World.load(project).narrative,s)
        update(s,self.key,'OnActivate',[]);self.assertFalse(s.get('object_events'));export(self.w,self.m,p);self.assertFalse(any(r.typ=='SCPT' for r in walk(p.read_bytes())))
    def test_reject_inherited_and_missing(self):
        s=state(self.w);update(s,self.key,'OnActivate',parse_source('Player.AddItem Caps001 283',s));item=self.w.custom_records[self.key]
        r=next(walk(record('ACTI',int(self.key),[('EDID',z('FTT_TestButton')),('SCRI',fid(123))])))
        old=item['raw'];item['raw']=r.raw.hex();self.assertNotIn(self.key,objects(self.w));self.assertRaises(ValueError,validate,self.w);item['raw']=old;self.w.custom_records.clear();self.assertRaises(ValueError,validate,self.w)
    def test_graph(self):
        from app import App
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.m;s=open_studio(a);s.show('Script attachments');a.update();self.assertTrue(s.object_tree.exists(self.key));s.object_tree.selection_set(self.key);ed=s.open_object_events();g=ed.edit_graph();a.update();v=g.visual
        self.assertEqual(v.graph.nodes['start'][0],'Native event');self.assertIn('activated',v.graph.nodes['start'][1]);v.graph_add(v.graph.edges[0]);dlg=v.dialog;self.assertNotIn('Read player level (NVF)',v.available_forms);dlg.inputs['Quantity'].set('283');dlg.apply();a.update();self.assertIn('283',g.draft()[4]);g.save();ed.save();a.update();self.assertIn('OnActivate',state(a.world)['object_events'][self.key]['events']);self.assertFalse(ed.winfo_exists())
    def test_multiworld_and_dlc_dependency(self):
        from test_records import plugin
        from dlc import load_data,SLOTS
        from ftt.gameplay.script_inventory import register
        from multiworld import add,switch,remove
        path=plugin(self.root/'DeadMoney.esm',['FalloutNV.esm'],[group(0,'MISC',record('MISC',0x01000800,[('EDID',z('DMToken')),('FULL',z('Token'))]))])
        m=load_data(self.root);s=state(self.w);dm=(SLOTS['deadmoney.esm']<<24)|0x800;register(s,dm,m)
        # Put the activator in the non-primary exterior, with a DLC item action.
        w=add(self.w,'Second','FTT_Second',size=1);item=w.other_worlds['0']['custom_records'].pop(self.key);w.other_worlds['0']['objects']=[];w.custom_records[self.key]=item;w.objects=self.w.objects
        update(state(w),self.key,'OnActivate',parse_source('Player.AddItem DMToken 1',state(w)))
        self.assertRaises(ValueError,remove,w,w.world_slot);w=switch(w,0);p=self.root/'Multi.esp';export(w,m,p);rs=list(walk(p.read_bytes()));a=next(r for r in rs if r.typ=='ACTI');sc=next(r for r in rs if r.typ=='SCPT');self.assertEqual(a.fields()['SCRI'],fid(sc.id));self.assertIn(fid(0x01000800),[b for t,b in fields(sc.data()) if t=='SCRO']);self.assertEqual([b for t,b in fields(rs[0].data()) if t=='MAST'],[z('FalloutNV.esm'),z('DeadMoney.esm')])
    def test_npc_graph(self):
        import test_narrative
        from app import App
        f=test_narrative.NarrativeTests();f.setUp();self.addCleanup(f.doCleanups)
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        self.addCleanup(a.destroy);a.world=f.w;a.game_master=f.m;s=open_studio(a);s.show('Script attachments');a.update();s.actor_tree.selection_set(f.n);ed=s.open_actor_events();ed.tree.selection_set('OnDeath');g=ed.edit_graph();a.update();v=g.visual
        v.graph_add(v.graph.edges[0]);dlg=v.dialog;dlg.form.set('Set quest stage');dlg.build();dlg.inputs['Stage'].set('20');dlg.apply();self.assertTrue(g.dirty());self.assertFalse(a.publish_ready());g.save();self.assertTrue(ed.dirty());ed.save();self.assertTrue(a.publish_ready());self.assertEqual(state(a.world)['npcs'][f.n]['events']['OnDeath'][0]['index'],20)
