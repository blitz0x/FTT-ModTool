import unittest,time,json
from unittest.mock import patch
from core import record,group,z,P,U,walk,fields,node_count,World,Master,export
from records import Index,Patch,editable_fields,modified
from ftt.records.record_lists import dumps
from ftt.projects.project_records import prepare,draft,LOCAL_BASE
import test_record_equipment as equipment
from test_records import plugin

class ProgressionTests(unittest.TestCase):
    def setUp(self):
        f=equipment.EquipmentTests();f.setUp();self.addCleanup(f.doCleanups);self.root=f.root;self.base=f.base
        h=next(walk(self.base.read_bytes()));body=self.base.read_bytes()[24+len(h.raw):]
        data=bytearray(72);data[:4]=P('<I',0x80000010);data[68:72]=P('<i',16)
        body+=group(0,'MGEF',record('MGEF',0x230,[('EDID',z('NewBase')),('FULL',z('Base effect')),('DESC',z('Effect')),('DATA',bytes(data))]),record('MGEF',0x231,[('EDID',z('ScriptEffect')),('DATA',bytes(data[:64])+P('<Ii',1,16))]))
        eff=[('EFID',P('<I',0x230)),('EFIT',P('<IIIIi',5,0,0,0,16))]
        body+=group(0,'SPEL',record('SPEL',0x232,[('EDID',z('AbilityTemplate')),('FULL',z('Ability')),('SPIT',P('<IIIB3x',4,0,0,0))]+eff))
        body+=group(0,'ENCH',record('ENCH',0x233,[('EDID',z('EnchTemplate')),('ENIT',P('<IIIB3x',3,0,0,0))]+eff))
        pre=[('FULL',z('Perk')),('DESC',z('Description')),('DATA',bytes((0,1,2,1,0)))]
        grant=[('PRKE',bytes((1,1,5))),('DATA',P('<I',0x232)),('PRKF',b'')]
        self.complex=[('PRKE',bytes((2,1,5))),('DATA',b'\x00\x01\x00'),('PRKC',b'\x00'),('CTDA',P('<B3xfIIIII',0,1.,80,0,0,0,0)),('EPFT',b'\x01'),('EPFD',P('<f',1.5)),('PRKF',b'')]
        body+=group(0,'PERK',record('PERK',0x234,[('EDID',z('PerkTemplate'))]+pre+grant),record('PERK',0x235,[('EDID',z('ComplexPerk'))]+pre+self.complex),record('PERK',0x236,[('EDID',z('EmptyPerk'))]+pre))
        self.base.write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,node_count(body),0x1000))],1)+body);self.idx=Index([self.base]);self.m=Master(self.base)
    def row(self,n):return self.idx.by_key['falloutnv.esm',n]
    def rec(self,n):return self.idx.read(self.row(n))
    def test_fields_and_ranks(self):
        v=editable_fields(self.rec(0x234));self.assertEqual(v['DATA.ranks'],'2');self.assertEqual(json.loads(v['abilities']),[['00000232',2,5]])
        self.assertRaises(ValueError,modified,self.rec(0x234),{'DATA.ranks':'1'})
        self.assertRaises(ValueError,modified,self.rec(0x234),{'abilities':dumps([['00000232',3,0]])})
        parts=modified(self.rec(0x234),{'DATA.trait':'1','DATA.ranks':'3'});self.assertEqual([b for k,b in parts if k=='DATA'],[bytes((1,1,3,1,0)),P('<I',0x232)])
        self.assertNotIn('DATA.actor_value',editable_fields(self.rec(0x231)))
        p=dict(modified(self.rec(0x230),{'DATA.recover':'1','DATA.actor_value':'13'}));self.assertEqual(U('<I',p['DATA'])[0],0x80000012);self.assertEqual(U('<i',p['DATA'],68)[0],13)
    def test_complex_preservation(self):
        r=self.rec(0x235);self.assertNotIn('abilities',editable_fields(r));self.assertIn('conditions',editable_fields(r));p=Patch();p.stage(self.idx,self.row(0x235),{'conditions':dumps([[80,None,'>=',5,'Player',False]]),'DATA.min_level':'5'});_,blob,_=p.build(self.idx);parts=list(fields(next(r for r in walk(blob) if r.typ=='PERK').data()));self.assertEqual(parts[-len(self.complex):],self.complex);self.assertEqual(parts[3][0],'CTDA');self.assertEqual(parts[4][1],bytes((0,5,2,1,0)))
    def test_project_chain(self):
        p=Patch();base=p.stage(self.idx,self.row(0x230),{'EDID':'FTTCarryEffect','DATA.actor_value':'13','DATA.recover':'1'},True);abil=p.stage(self.idx,self.row(0x232),{'EDID':'FTTCarryAbility','effects':dumps([[f"project:{base['local']:06X}",20,0,0,0,13]])},True);perk=p.stage(self.idx,self.row(0x236),{'EDID':'FTTCarryPerk','DATA.ranks':'2','DATA.trait':'1','abilities':dumps([[f"project:{abil['local']:06X}",2,7]]),'conditions':dumps([[80,None,'>=',5,'Player',False]])},True);p.stage(self.idx,self.row(0x233),{'effects':dumps([[f"project:{base['local']:06X}",5,0,0,0,13]])});w=prepare(World(size=1),self.m,self.idx,p);path=self.root/'perk.ftt';w.save(path);out=self.root/'perk.esp';export(World.load(path),self.m,out);rs={r.typ:r for r in walk(out.read_bytes()) if r.typ in ('MGEF','SPEL','PERK','ENCH')};self.assertEqual(rs['MGEF'].id&0xffffff,LOCAL_BASE+base['local']);self.assertEqual(rs['SPEL'].fields()['EFID'],P('<I',rs['MGEF'].id));self.assertEqual(rs['ENCH'].fields()['EFID'],P('<I',rs['MGEF'].id));parts=list(fields(rs['PERK'].data()));self.assertEqual(parts[-3:],[('PRKE',bytes((1,1,7))),('DATA',P('<I',rs['SPEL'].id)),('PRKF',b'')]);self.assertEqual(rs['PERK'].id&0xffffff,LOCAL_BASE+perk['local']);q=draft(w.record_registry);q.data['edits']=[e for e in q.data['edits'] if e.get('local')!=abil['local']];self.assertRaises(ValueError,prepare,w,self.m,self.idx,q)
    def test_dlc_grant(self):
        dlc=plugin(self.root/'DeadMoney.esm',['FalloutNV.esm'],[group(0,'SPEL',record('SPEL',0x01000200,[('EDID',z('DLCAbility'))]))]);idx=Index([self.base,dlc]);p=Patch();p.stage(idx,self.row(0x236),{'abilities':dumps([['deadmoney.esm:000200',1,0]])});_,blob,ctx=p.build(idx);self.assertEqual(ctx,('falloutnv.esm','deadmoney.esm'));self.assertEqual(next(r for r in walk(blob) if r.typ=='PERK').fields()['DATA'],P('<I',0x01000200))
    def test_gui_perk(self):
        from app import App
        from dlc import load_data
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):app=App(self.root/'settings.json')
        self.addCleanup(app.destroy);app.game_master=load_data(self.root);studio=app.open_records();deadline=time.monotonic()+5
        while studio.busy and time.monotonic()<deadline:app.update();time.sleep(.02)
        self.assertFalse(studio.busy);props=studio.properties;props.show(studio.index.by_key['falloutnv.esm',0x236]);props.choose_list('abilities');d=props.model_picker;app.update();d.q.set('AbilityTemplate');d.refresh();d.available.selection_set('0');d.qty.set('2');d.level.set('9');d.add();self.assertEqual(d.rows,[['falloutnv.esm:000232',2,9]]);d.commit();props.commit();self.assertEqual(app.world.record_registry['patch']['edits'][0]['changes']['abilities'],dumps([['falloutnv.esm:000232',2,9]]));studio.close()
