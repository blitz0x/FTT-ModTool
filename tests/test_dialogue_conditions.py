import unittest,zipfile,os
from unittest.mock import patch
from copy import deepcopy
from core import Master,World,P,U,group,record,z,walk,fields,export,export_archive,string
from narrative import allocate,validate
from ftt.narrative.dialogue_conditions import AV,parts,INVERT
from ftt.actors.npc_factions import FLAGS
from dlc import SLOTS,load_data
import test_narrative

def check(kind,ref,op,value):return dict(kind=kind,ref=ref,op=op,value=value)

class Conditions(unittest.TestCase):
    def setUp(self):
        f=test_narrative.NarrativeTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f;self.w=f.w;self.s=self.w.narrative;self.topic=self.s['quests'][f.q]['topics'][f.t];self.m=f.m;self.root=f.root
        p=self.m.path;p.write_bytes(p.read_bytes()+group(0,'MISC',record('MISC',0x999,[('EDID',z('Parcel')),('FULL',z('Parcel'))]))+group(0,'REPU',record('REPU',0x998,[('EDID',z('ReputationTest')),('FULL',z('Reputation test'))]))+group(0,'QUST',record('QUST',0x997,[('EDID',z('OriginalQuest')),('FULL',z('Original quest'))])))
        self.m=Master(p)
    def get_checks(self,recs):return [U('<B3xfIIIII',b) for k,b in fields(next(r for r in recs if r.typ=='INFO').data()) if k=='CTDA']
    def test_native_and_or(self):
        f=allocate(self.s);self.s['factions']={f:dict(edid='TestFaction',name='Test faction',ranks=[dict(rank=0,male='Member',female='Member')],relations=[],**{k:False for k in FLAGS})}
        self.topic['conditions']=[[check('Skill / SPECIAL','Speech','>=',50),check('Skill / SPECIAL','Charisma','>=',7)],[check('Inventory item',0x999,'>=',2)],[check('Faction membership',f,'=',1)],[check('Quest stage',self.f.q,'>=',10)],[check('Quest stage',0x997,'<',50)],[check('Fame',0x998,'>=',12)],[check('Infamy',0x998,'<',4)],[check('Player level',None,'>=',5)]]
        p=self.root/'test.json';self.w.save(p);w=World.load(p);self.assertEqual(w.narrative,self.s);out=self.root/'test.esp';export(w,self.m,out);checks=self.get_checks(list(walk(out.read_bytes())))
        self.assertEqual(checks,[(0,1.,72,0x1000000|int(self.f.n),0,0,0),(0,10.,58,0x1000000|int(self.f.q),0,0,0),(0x61,50.,14,43,0,2,0x14),(0x60,7.,14,8,0,2,0x14),(0x60,2.,47,0x999,0,2,0x14),(0,1.,71,0x1000000|int(f),0,2,0x14),(0x60,10.,58,0x1000000|int(self.f.q),0,0,0),(0x80,50.,58,0x997,0,0,0),(0x60,12.,573,0x998,1,0,0),(0x80,4.,573,0x998,0,0,0),(0x60,5.,80,0,0,2,0x14)])
        self.assertEqual(AV['Guns'],41);self.assertEqual(AV['Survival'],44);self.assertEqual(AV['Unarmed'],45)
    def test_dlc_only_and_multiworld(self):
        from multiworld import add
        h=[('HEDR',P('<fII',1.34,4,0x1000)),('MAST',z('FalloutNV.esm')),('DATA',P('<Q',0))]
        p=self.root/'HonestHearts.esm';p.write_bytes(record('TES4',0,h,1)+group(0,'REPU',record('REPU',0x1000998,[('EDID',z('DLCRep'))]))+group(0,'QUST',record('QUST',0x1000997,[('EDID',z('DLCQuest'))])))
        m=load_data(self.root);slot=SLOTS['honesthearts.esm'];self.topic['conditions']=[[check('Fame',slot<<24|0x998,'>=',10)],[check('Quest stage',slot<<24|0x997,'=',10)]]
        w=add(self.w,'Second','Second',1);out=self.root/'test.zip';rep=export_archive(w,m,out)
        with zipfile.ZipFile(out) as a:recs=list(walk(a.read(rep['plugin'])))
        self.assertEqual([string(b) for k,b in fields(recs[0].data()) if k=='MAST'],['FalloutNV.esm','HonestHearts.esm']);self.assertEqual(self.get_checks(recs)[-2:],[(0x60,10.,573,0x1000998,1,0,0),(0,10.,58,0x1000997,0,0,0)])
        old=out.read_bytes();p.unlink()
        with self.assertRaises(ValueError):export_archive(w,load_data(self.root),out)
        self.assertEqual(out.read_bytes(),old)
    def test_invalid(self):
        for groups in ([[]],[[check('Skill / SPECIAL','Speech','>=',101)]],[[check('Faction membership','bad','=',1)]],[[check('Quest stage',self.f.q,'=',99)]],[[check('Inventory item',0x999,'?',1)]]):
            self.topic['conditions']=groups
            with self.assertRaises(ValueError):validate(self.w)
        self.topic['conditions']=[[check('Inventory item',0x998,'>=',1)]]
        with self.assertRaisesRegex(ValueError,'Missing Inventory item'):export(self.w,self.m,self.root/'bad.esp')
    def test_ui_graph_and_legacy(self):
        from app import App
        from workflows import NARRATIVE
        from ftt.narrative.dialogue_graph_ui import DialogueGraph
        from ftt.narrative.dialogue_conditions_ui import ConditionEditor
        from narrative_ui import EditDialog
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):app=App(self.root/'prefs.json')
        self.addCleanup(app.destroy);app.world=self.w;app.game_master=self.m;app.select_workflow(NARRATIVE);app.update();panel=app.workflows.narrative_panel
        graph=DialogueGraph(panel,self.f.q,self.f.t);app.update();graph.add_node(False);child=graph.current;graph.edit_conditions();app.update();ed=next(x for x in graph.winfo_children() if isinstance(x,ConditionEditor));ed.ref.set('Speech');ed.value.set('50');ed.add(False);app.update();ed.save();app.update();self.assertEqual(graph.topics[child]['conditions'],[[check('Skill / SPECIAL','Speech','>=',50)]])
        graph.opposite_branch();other=graph.current;self.assertEqual(graph.topics[other]['conditions'],[[check('Skill / SPECIAL','Speech','<',50)]]);self.assertEqual(graph.topics[self.f.t]['choices'],[child,other]);graph.save();app.update();self.assertIn(other,self.w.narrative['quests'][self.f.q]['topics']);app.undo_action();app.update();self.assertNotIn(other,app.world.narrative['quests'][self.f.q]['topics']);app.redo_action();app.update()
        dlg=EditDialog(panel,'topics',self.f.q+':'+child);dlg.vars['name'].set('Speech option');dlg.save();app.update();self.assertEqual(app.world.narrative['quests'][self.f.q]['topics'][child]['conditions'],[[check('Skill / SPECIAL','Speech','>=',50)]])
