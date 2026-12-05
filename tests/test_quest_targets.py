import unittest
from copy import deepcopy
from core import Master,World,record,group,z,P,U,walk,fields,export,fid,PERSIST
from ftt.narrative.quest_builder import build
from ftt.narrative.quest_actions import compile_topic,parse_source
from interiors import new_cell
import test_narrative

class QuestTargetTests(unittest.TestCase):
    def setUp(self):
        f=self.f=test_narrative.NarrativeTests();f.setUp();self.addCleanup(f.doCleanups);self.w=f.w
        p=f.m.path;p.write_bytes(p.read_bytes()+group(0,'MISC',record('MISC',0x999,[('EDID',z('Parcel')),('FULL',z('Parcel')),('MODL',z('clutter\\parcel.nif')),('OBND',bytes(12)),('DATA',P('<if',5,1.))])+record('MISC',0x998,[('EDID',z('Reward')),('FULL',z('Reward'))])))
        self.m=Master(p)
    def make(self,**kw):return build(self.w,'New task',self.f.n,'Do task','Help?','Yes.','Done.','Thanks.',master=self.m,**kw)
    def publish(self,s):
        self.w.narrative=s;p=self.f.root/'saved.json';self.w.save(p);self.assertEqual(World.load(p).narrative,s);p=self.f.root/'quest.esp';export(self.w,self.m,p);return {r.id:r for r in walk(p.read_bytes())}
    def test_visit_and_persistent_markers(self):
        c=new_cell(self.w,'Destination');self.w.interiors.append(c)
        s,k=self.make(visit_target=['interior',0,c['slot']],markers=True)
        q=s['quests'][k];src,res=compile_topic(q['script'],s,k);self.assertIn('Player.GetInCell '+c['edid'],src);self.assertIn(bytes.fromhex('4310'),res.code);self.assertEqual(parse_source(src,s,k),q['script']['actions'])
        recs=self.publish(s);quest=recs[0x1000000|int(k)];targets=[U('<I',b)[0] for t,b in fields(quest.data()) if t=='QSTA'];self.assertEqual(targets,[0x01004100,0x1000000|int(self.f.n)+1]);
        for n in targets:self.assertTrue(recs[n].flags&PERSIST);self.assertEqual(recs[n].path[-1][0],8)
        sc=recs[0x1000000|int(k)+1];self.assertIn(fid(0x01004000),[b for t,b in fields(sc.data()) if t=='SCRO'])
    def test_custom_delivery_and_multiple_rewards(self):
        s,k=self.make(item_mode='Deliver supplied items',task_item=0x999,custom_item_name='Secret package',rewards=[(0x998,2),(0x999,3)],markers=True)
        item=next(iter(s['quest_items']));q=s['quests'][k];end=list(q['topics'].values())[-1];self.assertEqual(end['conditions'][0][0]['ref'],item);src,res=compile_topic(end,s);self.assertEqual(parse_source(src,s),end['actions']);self.assertIn('Player.AddItem Reward 2',src);self.assertIn('Player.AddItem Parcel 3',src)
        recs=self.publish(s);r=recs[0x1000000|int(item)];self.assertEqual(r.typ,'MISC');self.assertEqual(r.fields()['FULL'],z('Secret package'));self.assertEqual(r.fields()['MODL'],z('clutter\\parcel.nif'))
        info=next(r for r in recs.values() if r.typ=='INFO' and r.fields()['NAM1']==z('Thanks.'));self.assertIn(fid(r.id),[b for t,b in fields(info.data()) if t=='SCRO']);self.assertTrue(any(U('<I',b,12)[0]==r.id for t,b in fields(info.data()) if t=='CTDA'))
    def test_invalid_visit_and_template(self):
        with self.assertRaises(ValueError):self.make(visit_target=['interior',0,12])
        with self.assertRaises(ValueError):self.make(item_mode='Deliver supplied items',task_item=0x998,custom_item_name='Invalid')
    def test_deleted_marker_rejected(self):
        s,k=self.make(markers=True);self.w.narrative=s;s['npcs'][self.f.n]['placement']=None
        from narrative import validate
        with self.assertRaises(ValueError):validate(self.w)
    def test_original_interior_visit_and_npc_marker(self):
        self.w.narrative['npcs'][self.f.n]['placement']=dict(world=-1,cell=0x103,x=100,y=100,z=10,angle=0)
        s,k=self.make(visit_target=['original',0x103],markers=True);recs=self.publish(s)
        self.assertIn(fid(0x103),[b for t,b in fields(recs[0x1000000|int(k)+1].data()) if t=='SCRO'])
        actor=recs[0x1000000|int(self.f.n)+1];self.assertTrue(actor.flags&PERSIST);self.assertEqual(actor.path[-2:],((6,fid(0x103)),(8,fid(0x103))))
    def test_multiworld_visit_and_marker(self):
        from multiworld import add,STRIDE,worlds
        self.w=add(self.w,'Second','Second',size=1);v=worlds(self.w)[1];self.assertIs(v,self.w);c=new_cell(v,'Room');v.interiors.append(c)
        s,k=self.make(visit_target=['interior',1,c['slot']],markers=True);recs=self.publish(s)
        self.assertIn(fid(0x01004000+STRIDE),[b for t,b in fields(recs[0x1000000|int(k)+1].data()) if t=='SCRO']);self.assertTrue(recs[0x01004100+STRIDE].flags&PERSIST)
    def test_wizard_visit_and_marker_editor(self):
        import os
        from unittest.mock import patch
        from app import App
        from workflows import NARRATIVE
        from ftt.narrative.dialogue_graph_ui import DialogueGraph
        from narrative_ui import EditDialog
        self.w.interiors.append(new_cell(self.w,'Room'))
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):app=App(self.f.root/'prefs.json')
        self.addCleanup(app.destroy);app.world=self.w;app.game_master=self.m;app.select_workflow(NARRATIVE);app.update();panel=app.workflows.narrative_panel
        wizard=panel.edit('quests');wizard.fields['name'].set('Visit room');wizard.fields['target'].set('Visit interior');wizard.fields['destination'].set(next(iter(wizard.destinations)));wizard.rewards.append((0x998,2));wizard.save();app.update()
        key=panel.selected('quests');q=self.w.narrative['quests'][key];self.assertIn('script',q);self.assertTrue(q['objectives'][0]['targets']);graph=next(x for x in panel.winfo_children() if isinstance(x,DialogueGraph));graph.destroy();dlg=EditDialog(panel,'quests',key);widget=dlg.objectives_editor;widget.tree.selection_set('10');widget.select();self.assertTrue(widget.marker_list.curselection());widget.marker_list.selection_clear(0,'end');widget.update_selected();dlg.save();app.update();self.assertEqual(next(r for r in self.w.narrative['quests'][key]['objectives'] if r['index']==10)['targets'],[])
