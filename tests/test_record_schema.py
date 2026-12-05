import tempfile, unittest, struct, time, copy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from core import record,group,z,P,walk,fields
from records import Index,Patch,editable_fields,modified
from ftt.records.record_schema import typed_properties,reference_options
from test_records import plugin,gui_master

class SchemaTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        self.base=plugin(self.root/'FalloutNV.esm',[],[
          group(0,'MISC',record('MISC',0x800,[('EDID',z('Junk')),('FULL',z('Junk')),('DATA',P('<if',4,1.5)),('ZZZZ',b'unknown')])),
          group(0,'WEAP',record('WEAP',0x801,[('EDID',z('TestWeapon')),('DATA',P('<iifhB',50,100,3.0,15,6)),('NAM0',P('<I',0x802))])),
          group(0,'AMMO',record('AMMO',0x802,[('EDID',z('AmmoA'))]),record('AMMO',0x803,[('EDID',z('AmmoB'))])),
          group(0,'NPC_',record('NPC_',0x804,[('EDID',z('NPC')),('FULL',z('NPC')),('ACBS',P('<IHHhHHHfhH',0x10000000,10,20,3,1,10,100,0.,0,0)),('DATA',P('<i7B',100,*([5]*7))),('RNAM',P('<I',0x805)),('NAM6',P('<f',1.0))])),
          group(0,'RACE',record('RACE',0x805,[('EDID',z('RaceA'))])),
          group(0,'ARMO',record('ARMO',0x806,[('EDID',z('Armor')),('DNAM',P('<hHf4s',123,1,4.0,b'ABCD'))])),
          group(0,'KEYM',record('KEYM',0x807,[('EDID',z('OddKey')),('DATA',b'bad')]))])
        self.dlc=plugin(self.root/'DeadMoney.esm',['FalloutNV.esm'],[group(0,'AMMO',record('AMMO',0x01000800,[('EDID',z('DLCAmmo'))]))]);self.idx=Index([self.base,self.dlc])
    def row(self,id):return self.idx.by_key['falloutnv.esm',id]
    def test_numeric_structure_and_unknown_preservation(self):
        p=Patch();p.stage(self.idx,self.row(0x800),{'DATA.value':'12','DATA.weight':'0.75'});p.stage(self.idx,self.row(0x801),{'DATA.damage':'45','DATA.clip':'10'});p.stage(self.idx,self.row(0x806),{'DNAM.dt':'12.5'});_,blob,_=p.build(self.idx);out={r.id:r.fields() for r in walk(blob)}
        self.assertEqual(out[0x800]['DATA'],P('<if',12,.75));self.assertEqual(out[0x800]['ZZZZ'],b'unknown');self.assertEqual(out[0x801]['DATA'],P('<iifhB',50,100,3.,45,10));self.assertEqual(out[0x806]['DNAM'],P('<hHf4s',123,1,12.5,b'ABCD'))
    def test_flags_preserve_other_bits(self):
        r=self.idx.read(self.row(0x804));out=dict(modified(r,{'ACBS.essential':'1','ACBS.respawn':'1','ACBS.speed':'125','DATA.strength':'7'}));self.assertEqual(struct.unpack_from('<I',out['ACBS'])[0],0x1000000a);self.assertEqual(struct.unpack_from('<H',out['ACBS'],14)[0],125);self.assertEqual(out['DATA'][4],7);self.assertEqual(out['DATA'][5:],r.fields()['DATA'][5:])
    def test_references_and_validation(self):
        row=self.row(0x801);spec=typed_properties(self.idx.read(row))['NAM0'];opts,n=reference_options(self.idx,row.source,spec);self.assertEqual(n,2);self.assertEqual({v for _,v in opts},{'00000802','00000803'});self.assertEqual(reference_options(self.idx,row.source,spec,'ammob')[1],1)
        for bad in ('01000800','00000804','DEADBEEF','wrong'):
            self.assertRaises(ValueError,Patch().stage,self.idx,row,{'NAM0':bad})
        p=Patch();p.stage(self.idx,row,{'NAM0':'00000803'});_,blob,ctx=p.build(self.idx);self.assertEqual(ctx,('falloutnv.esm',));self.assertEqual(next(r for r in walk(blob) if r.typ=='WEAP').fields()['NAM0'],P('<I',0x803))
        p.data['edits'][0]['changes']['NAM0']='00000804';self.assertRaises(ValueError,p.build,self.idx)
    def test_limits_and_shape(self):
        for id,key,value in [(0x800,'DATA.weight','nan'),(0x800,'DATA.value','-1'),(0x801,'DATA.clip','256'),(0x804,'DATA.strength','11'),(0x804,'RNAM','00000000')]:self.assertRaises(ValueError,Patch().stage,self.idx,self.row(id),{key:value})
        self.assertNotIn('DATA.value',editable_fields(self.idx.read(self.row(0x807))))
    def test_inline_edit_and_reset(self):
        from app import App
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=gui_master(self.base);d=a.open_records();deadline=time.monotonic()+5
        while d.busy and time.monotonic()<deadline:a.update();time.sleep(.02)
        self.assertFalse(d.busy);d.typ.set('MISC — Miscellaneous items');d.filter();d.table.selection_set('0');d.inspect();p=d.properties;self.assertIn('DATA.weight',p.vars);p.vars['DATA.weight'].set('bad');self.assertTrue(p.stage_btn.instate(['disabled']));p.vars['DATA.weight'].set('2.5');self.assertFalse(p.stage_btn.instate(['disabled']));p.commit();self.assertEqual(d.patch.data['edits'][0]['changes'],{'DATA.weight':'2.5'});self.assertEqual(p.vars['DATA.weight'].get(),'2.5');p.reset_all();p.commit();self.assertFalse(d.patch.data['edits']);d.undo();self.assertEqual(p.vars['DATA.weight'].get(),'2.5');d.close()
