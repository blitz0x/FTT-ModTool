import unittest
from core import P,U,record,group,z,fields,walk,Master,World,export
from records import Index,Patch,editable_fields
from narrative import empty_script
from ftt.projects.project_records import prepare,LOCAL_BASE
from ftt.records.record_lists import dumps
from test_core import Tests as CoreFixture

class OriginalNarrativeTests(unittest.TestCase):
    def setUp(self):
        f=CoreFixture();f.setUp();self.addCleanup(f.tearDown);self.root=f.root;self.base=f.m.path
        self.old=P('<B3xfIIIII',0,1.,80,0,0,0,0)
        self.unknown=P('<B3xfIIIII',0,1.,999,0,0,0,0)
        self.q=[('EDID',z('ExistingQuest')),('FULL',z('Old Quest')),('DATA',P('<BB2xf',1,20,5.)),('CTDA',self.old),('INDX',P('<h',10)),('QSDT',b'\0'),('CTDA',self.unknown),('CNAM',z('Journal 1')),*empty_script(),('INDX',P('<h',20)),('QSDT',b'\1'),('CNAM',z('Journal 2')),*empty_script(),('QOBJ',P('<i',10)),('NNAM',z('Objective'))]
        self.info=[('DATA',bytes(4)),('QSTI',P('<I',0x300)),('TRDT',bytes(12)+b'\1'+bytes(11)),('NAM1',z('First line')),('NAM2',z('Direction')),('TRDT',bytes(12)+b'\2'+bytes(11)),('NAM1',z('Second line')),('NAM2',z('Direction 2')),('CTDA',self.old),*empty_script(),('NEXT',b''),*empty_script(),('RNAM',z('Prompt'))]
        dial=record('DIAL',0x301,[('EDID',z('ExistingTopic')),('QSTI',P('<I',0x300)),('FULL',z('Old topic')),('PNAM',P('<f',20.)),('DATA',bytes(2))])
        self.base.write_bytes(self.base.read_bytes()+group(0,'QUST',record('QUST',0x300,self.q))+group(0,'DIAL',dial,group(7,0x301,record('INFO',0x302,self.info),record('INFO',0x303,[(k,self.unknown if k=='CTDA' else b) for k,b in self.info]))))
        self.idx=Index([self.base]);self.m=Master(self.base)
    def row(self,n):return self.idx.by_key['falloutnv.esm',n]
    def test_scoped_quest_edits_and_condition(self):
        p=Patch();r=self.idx.read(self.row(0x300));self.assertIn('conditions',editable_fields(r));p.stage(self.idx,self.row(0x300),{'DATA.priority':'50','DATA.repeat_topics':'1','menu.CNAM.2':'New journal','menu.NNAM.1':'New objective','conditions':dumps([[80,None,'>=',5,'Player',False]])});_,blob,_=p.build(self.idx);q=next(r for r in walk(blob) if r.typ=='QUST');parts=list(fields(q.data()));self.assertEqual(q.fields()['DATA'],P('<BB2xf',5,50,5.));self.assertEqual([b for k,b in parts if k=='CNAM'],[z('Journal 1'),z('New journal')]);self.assertEqual(q.fields()['NNAM'],z('New objective'));self.assertEqual([b for k,b in parts if k=='CTDA'],[P('<B3xfIIIII',0x60,5.,80,0,0,2,0x14),self.unknown]);self.assertEqual([b for k,b in parts if k=='SCDA'],[b'',b''])
    def test_response_text_conditions_group_and_full_publish(self):
        p=Patch();p.new_global('DialogueGate',1);local=p.data['edits'][0]['local'];p.stage(self.idx,self.row(0x301),{'FULL':'New topic','DATA.top_level':'1'});p.stage(self.idx,self.row(0x302),{'menu.NAM1.2':'New second line','menu.RNAM.1':'New prompt','DATA.say_once':'1','conditions':dumps([[74,f'project:{local:06X}','=',1,'Subject',False]])});w=prepare(World(size=1),self.m,self.idx,p);path=self.root/'narrative.ftt';w.save(path);out=self.root/'narrative.esp';export(World.load(path),self.m,out);rs={r.id:r for r in walk(out.read_bytes()) if r.id};info=rs[0x302];self.assertEqual(info.path,((0,b'DIAL'),(7,P('<I',0x301))));self.assertEqual([b for k,b in fields(info.data()) if k=='NAM1'],[z('First line'),z('New second line')]);self.assertEqual(info.fields()['RNAM'],z('New prompt'));self.assertEqual(info.fields()['DATA'],P('<BBH',0,0,4));self.assertEqual(U('<I',info.fields()['CTDA'],12)[0],0x01000000|LOCAL_BASE+local);self.assertNotIn(0x303,rs);self.assertEqual(rs[0x301].fields()['FULL'],z('New topic'))
    def test_unsupported_conditions_and_parent_protection(self):
        r=self.idx.read(self.row(0x303));self.assertNotIn('conditions',editable_fields(r));p=Patch();p.stage(self.idx,self.row(0x303),{'menu.NAM1.1':'Text only'});_,blob,_=p.build(self.idx);info=next(r for r in walk(blob) if r.typ=='INFO');self.assertEqual(info.fields()['CTDA'],self.unknown);self.assertEqual(info.path[-1],(7,P('<I',0x301)));p.data['edits'][0]['parent']=['falloutnv.esm',0x999];self.assertRaises(ValueError,p.build,self.idx);self.assertFalse(self.idx.editable(self.row(0x303),True))
    def test_dlc_response_parent_group(self):
        from test_records import plugin
        from dlc import load_data
        # A DLC-owned topic and response, with source-local parent index 01.
        dp=plugin(self.root/'DeadMoney.esm',['FalloutNV.esm'],[group(0,'DIAL',record('DIAL',0x01000310,[('EDID',z('DLCDialogue')),('FULL',z('DLC topic')),('PNAM',P('<f',20.)),('DATA',bytes(2))]),group(7,0x01000310,record('INFO',0x01000311,self.info)))])
        idx=Index([self.base,dp]);m=load_data(self.root);p=Patch();row=idx.by_key['deadmoney.esm',0x01000311];p.stage(idx,row,{'menu.NAM1.1':'DLC subtitle'});w=prepare(World(size=1),m,idx,p);from multiworld import add
        w=add(w,'Second','SecondWorld');out=self.root/'dlc_narrative.esp';export(w,m,out);r=next(r for r in walk(out.read_bytes()) if r.typ=='INFO');self.assertEqual(r.id,0x01000311);self.assertEqual(r.path[-1],(7,P('<I',0x01000310)));self.assertEqual(next(b for k,b in fields(r.data()) if k=='NAM1'),z('DLC subtitle'))
    def test_search_and_gui(self):
        import time
        from unittest.mock import patch
        from app import App
        from ftt.records.record_ui import browse_records
        self.assertEqual({r.id for r in browse_records(self.idx,'ExistingTopic','Narrative')},{0x301,0x302,0x303})
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):app=App(self.root/'settings.json')
        self.addCleanup(app.destroy);app.game_master=self.m;studio=app.open_records();studio.typ.set('Narrative');deadline=time.monotonic()+5
        while studio.busy and time.monotonic()<deadline:app.update();time.sleep(.02)
        self.assertFalse(studio.busy);self.assertEqual(studio.typ.get(),'Narrative');props=studio.properties;props.show(studio.index.by_key['falloutnv.esm',0x302]);props.vars['menu.NAM1.1'].set('Changed line');props.commit();self.assertEqual(app.world.record_registry['patch']['edits'][0]['changes'],{'menu.NAM1.1':'Changed line'});studio.close()

class StageActionsTests(unittest.TestCase):
    def setUp(self):
        import test_narrative
        f=test_narrative.NarrativeTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f
    def test_native_stage_action_and_project_item(self):
        from ftt.gameplay.script_inventory import register,PROJECT_BASE,all_used
        from ftt.records.record_defaults import row_for
        from narrative import validate
        from ftt.projects.project_records import draft
        f=self.f;f.m.path.write_bytes(f.m.path.read_bytes()+group(0,'MISC',record('MISC',0x330,[('EDID',z('SupplyTemplate')),('FULL',z('Supply')),('DATA',P('<if',10,1.))])))
        m=Master(f.m.path);idx=Index([m.path]);p=Patch();local=p.stage(idx,idx.by_key['falloutnv.esm',0x330],{'EDID':'FTTStageSupply'},True)['local'];w=prepare(f.w,m,idx,p);s=w.narrative;n=PROJECT_BASE+local;register(s,n,m,w);row=s['quests'][f.q]['stages'][0];row['actions']=[dict(kind='Give item',item=n,count=2)];validate(w);self.assertIn(n,all_used(s));path=f.root/'stage.ftt';w.save(path);out=f.root/'stage.esp';export(World.load(path),m,out);rs=list(walk(out.read_bytes()));q=next(r for r in rs if r.typ=='QUST');item=next(r for r in rs if r.typ=='MISC' and r.fields()['EDID']==z('FTTStageSupply'));self.assertIn(P('<I',item.id),[b for k,b in fields(q.data()) if k=='SCRO']);self.assertTrue(any(b for k,b in fields(q.data()) if k=='SCDA'));p=draft(w.record_registry);p.data['edits'].clear();self.assertRaises(ValueError,prepare,w,m,idx,p)
    def test_stage_editor_gui(self):
        from app import App
        from unittest.mock import patch
        from workflows import NARRATIVE
        from narrative_ui import EditDialog
        f=self.f
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):app=App(f.root/'settings.json')
        self.addCleanup(app.destroy);app.world=f.w;app.game_master=f.m;app.select_workflow(NARRATIVE);app.update();d=EditDialog(app.workflows.narrative_panel,'quests',f.q);d.stages_editor.tree.selection_set('10');ed=d.stage_actions();ed.kind.set('Show objective');ed.targets();ed.add();ed.save();d.save();app.update();self.assertEqual(app.world.narrative['quests'][f.q]['stages'][0]['actions'],[dict(kind='Show objective',quest=f.q,index=10)])
