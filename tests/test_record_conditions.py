import unittest,time
from unittest.mock import patch
from core import record,group,z,P,U,walk,fields,node_count,Master,World,export
from records import Index,Patch,editable_fields
from ftt.records.record_lists import dumps
from ftt.records.record_conditions import decode,encode,validate,FUNCTIONS
from ftt.projects.project_records import prepare,LOCAL_BASE,draft
import test_record_phase3 as phase3
import test_record_equipment as equipment
from test_records import plugin

class ConditionsTests(unittest.TestCase):
    def fixture(self,cls):
        f=cls();f.setUp();self.addCleanup(f.doCleanups);return f
    def extend(self,f,typ,recs):
        head=next(walk(f.base.read_bytes()));body=f.base.read_bytes()[24+len(head.raw):]+group(0,typ,*recs)
        f.base.write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,node_count(body),0x1000))],1)+body);f.idx=Index([f.base]);f.m=Master(f.base)
    def test_codec_and_validation(self):
        checks=[[14,44,'>=',50,'Player',True],[80,None,'>=',10,'Subject',False],[74,('falloutnv.esm',0x203),'>',0.25,'Subject',False]]
        b=encode(checks,{'falloutnv.esm':0});self.assertEqual(b[0][1],P('<B3xfIIIII',0x61,50.,14,44,0,2,0x14));self.assertEqual(decode([x[1] for x in b]),[[14,44,'>=',50.,'Player',True],[80,None,'>=',10.,'Subject',False],[74,'00000203','>',.25,'Subject',False]])
        for bad in ([[80,None,'=',1,'Subject',True]],[[80,None,'=',float('nan'),'Subject',False]],[[999,None,'=',1,'Subject',False]],[[14,'Strength','=',1,'Subject',False]]):self.assertRaises(ValueError,validate,bad)
        self.assertRaises(ValueError,decode,[P('<B3xfIIIII',4,0.,80,0,0,0,0)])
    def test_recipe_project_reference_and_skill(self):
        f=self.fixture(phase3.Phase3Tests);p=Patch();p.new_global('NewGate',1);local=p.data['edits'][0]['local'];checks=[[74,f'project:{local:06X}','>=',1,'Subject',False],[14,44,'>=',50,'Player',False]]
        p.stage(f.idx,f.row(0x207),{'conditions':dumps(checks),'DATA.skill':'44','DATA.level':'30'});w=prepare(f.w,f.m,f.idx,p);path=f.root/'conditions.ftt';w.save(path);out=f.root/'conditions.esp';export(World.load(path),f.m,out);rs={r.typ:r for r in walk(out.read_bytes()) if r.typ in ('GLOB','RCPE')};parts=list(fields(rs['RCPE'].data()));self.assertEqual([k for k,b in parts][:5],['EDID','FULL','CTDA','CTDA','DATA']);self.assertEqual(U('<I',parts[2][1],12)[0],rs['GLOB'].id);self.assertEqual(U('<iI',dict(parts)['DATA']),(44,30));self.assertEqual(rs['GLOB'].id&0xffffff,LOCAL_BASE+local)
        q=draft(w.record_registry);q.data['edits'].pop(0);self.assertRaises(ValueError,prepare,w,f.m,f.idx,q)
        self.assertRaises(ValueError,Patch().stage,f.idx,f.row(0x207),{'conditions':dumps([[74,'00000200','=',1,'Subject',False]])})
    def test_dlc_reference(self):
        f=self.fixture(phase3.Phase3Tests);dlc=plugin(f.root/'DeadMoney.esm',['FalloutNV.esm'],[group(0,'GLOB',record('GLOB',0x01000200,[('EDID',z('DLCGate')),('FNAM',b'f'),('FLTV',P('<f',1.))]))]);idx=Index([f.base,dlc]);p=Patch();p.stage(idx,f.row(0x207),{'conditions':dumps([[74,'deadmoney.esm:000200','=',1,'Subject',False]])});_,blob,ctx=p.build(idx);self.assertEqual(ctx,('falloutnv.esm','deadmoney.esm'));r=next(r for r in walk(blob) if r.typ=='RCPE');self.assertEqual(U('<I',r.fields()['CTDA'],12)[0],0x01000200)
    def test_effect_conditions_reorder_and_preserve(self):
        f=self.fixture(equipment.EquipmentTests);c=P('<B3xfIIIII',0x60,25.,14,16,0,2,0x14);unknown=P('<B3xfIIIII',0,1.,999,0,0,0,0)
        parts=[('EDID',z('MultiAid')),('FULL',z('Multi')),('EFID',P('<I',0x206)),('EFIT',P('<IIIIi',10,0,5,0,16)),('CTDA',c),('EFID',P('<I',0x207)),('EFIT',P('<IIIIi',1,0,1,0,12))]
        self.extend(f,'ALCH',[record('ALCH',0x220,parts),record('ALCH',0x221,[('EDID',z('UnknownAid'))]+parts[1:4]+[('CTDA',unknown)])]);r=f.rec(0x220);import json;rows=json.loads(editable_fields(r)['effects']);self.assertEqual(rows[0][6],[[14,16,'>=',25.,'Player',False]]);self.assertEqual(len(rows[1]),6);p=Patch();p.stage(f.idx,f.row(0x220),{'effects':dumps(list(reversed(rows)))});_,blob,_=p.build(f.idx);r=next(r for r in walk(blob) if r.typ=='ALCH');self.assertEqual(list(fields(r.data()))[2:],parts[5:]+parts[2:5]);self.assertNotIn('effects',editable_fields(f.rec(0x221)));p=Patch();p.stage(f.idx,f.row(0x221),{'FULL':'Rename'});_,blob,_=p.build(f.idx);self.assertEqual(next(r for r in walk(blob) if r.typ=='ALCH').fields()['CTDA'],unknown)
    def test_unknown_recipe_preserved(self):
        f=self.fixture(phase3.Phase3Tests);c=P('<B3xfIIIII',4,1.,80,0,0,0,0);parts=[('EDID',z('OtherRecipe')),('CTDA',c),('DATA',P('<iIII',44,10,0,0))];self.extend(f,'RCPE',[record('RCPE',0x220,parts)]);r=f.idx.read(f.row(0x220));self.assertNotIn('conditions',editable_fields(r));p=Patch();p.stage(f.idx,f.row(0x220),{'DATA.level':'35'});_,blob,_=p.build(f.idx);self.assertEqual(next(r for r in walk(blob) if r.typ=='RCPE').fields()['CTDA'],c)
    def test_gui_recipe(self):
        f=self.fixture(phase3.Phase3Tests)
        from app import App
        from dlc import load_data
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):app=App(f.root/'settings.json')
        self.addCleanup(app.destroy);app.game_master=load_data(f.root);studio=app.open_records();deadline=time.monotonic()+5
        while studio.busy and time.monotonic()<deadline:app.update();time.sleep(.02)
        self.assertFalse(studio.busy);props=studio.properties;props.show(studio.index.by_key['falloutnv.esm',0x207]);props.choose_list('conditions');d=props.model_picker;app.update();d.fn.set('Actor value');d.refresh(44);d.value.set('50');d.run.set('Player');d.add();self.assertEqual(d.rows,[[14,44,'>=',50.,'Player',False]]);d.commit();props.commit();self.assertEqual(app.world.record_registry['patch']['edits'][0]['changes']['conditions'],dumps([[14,44,'>=',50.,'Player',False]]));studio.close()
    def test_gui_effect(self):
        f=self.fixture(equipment.EquipmentTests)
        from app import App
        from dlc import load_data
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):app=App(f.root/'settings.json')
        self.addCleanup(app.destroy);app.game_master=load_data(f.root);studio=app.open_records();deadline=time.monotonic()+5
        while studio.busy and time.monotonic()<deadline:app.update();time.sleep(.02)
        self.assertFalse(studio.busy);props=studio.properties;props.show(studio.index.by_key['falloutnv.esm',0x208]);props.choose_list('effects');d=props.model_picker;app.update();d.contents.selection_set('0');d.edit_conditions();app.update();from ftt.records.record_condition_ui import ConditionEditor
        child=next(w for w in d.winfo_children() if isinstance(w,ConditionEditor));child.fn.set('Level');child.refresh();child.value.set('5');child.add();child.commit();self.assertEqual(d.rows[0][6],[[80,None,'>=',5.,'Subject',False]]);d.commit();props.commit();self.assertIn('effects',app.world.record_registry['patch']['edits'][0]['changes']);studio.close()
