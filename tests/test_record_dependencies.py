import tempfile, unittest
from pathlib import Path
from core import record,group,z,P,walk,fields,U
from records import Index,Patch
from ftt.records.record_schema import typed_properties,reference_options
from test_records import plugin,gui_master

class DependencyTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        self.base=plugin(self.root/'FalloutNV.esm',[],[group(0,'WEAP',record('WEAP',0x800,[('EDID',z('Gun')),('NAM0',P('<I',0x801)),('DATA',P('<iifhB',1,2,3.,4,5))])),group(0,'AMMO',record('AMMO',0x801,[('EDID',z('BaseAmmo'))]))])
        self.a=plugin(self.root/'DeadMoney.esm',['FalloutNV.esm'],[group(0,'MISC',record('MISC',0x01000800,[('EDID',z('A')),('FULL',z('A')),('ZZZZ',P('<I',0x01000800))])),group(0,'AMMO',record('AMMO',0x01000801,[('EDID',z('AmmoA'))]))])
        self.b=plugin(self.root/'HonestHearts.esm',['FalloutNV.esm'],[group(0,'MISC',record('MISC',0x01000800,[('EDID',z('B')),('FULL',z('B')),('DATA',P('<if',4,1.)),('YNAM',P('<I',0x01000801)),('MODS',P('<II',1,4)+b'Mesh'+P('<Ii',0x01000802,0))])),group(0,'SOUN',record('SOUN',0x01000801,[('EDID',z('SoundB'))])),group(0,'TXST',record('TXST',0x01000802,[('EDID',z('TextureB'))]))])
        self.idx=Index([self.base,self.a,self.b]);self.gun=self.idx.by_key['falloutnv.esm',0x800];self.ar=self.idx.by_key['deadmoney.esm',0x01000800];self.br=self.idx.by_key['honesthearts.esm',0x01000800]
    def test_cross_reference_and_stable_identity(self):
        spec=typed_properties(self.idx.read(self.gun))['NAM0'];opts,n=reference_options(self.idx,self.gun.source,spec,cross=True);self.assertEqual(n,2);self.assertIn('deadmoney.esm:000801',{v for _,v in opts});p=Patch();p.stage(self.idx,self.gun,{'NAM0':'deadmoney.esm:000801'});_,blob,ctx=p.build(self.idx);self.assertEqual(ctx,('falloutnv.esm','deadmoney.esm'));self.assertEqual(next(r for r in walk(blob) if r.typ=='WEAP').fields()['NAM0'],P('<I',0x01000801));self.assertEqual(p.data['edits'][0]['changes']['NAM0'],'deadmoney.esm:000801');self.assertRaises(ValueError,p.build,Index([self.base,self.b]))
    def test_mixed_dlc_override_and_embedded_refs(self):
        p=Patch();p.stage(self.idx,self.ar,{'FULL':'A new'});p.stage(self.idx,self.br,{'FULL':'B new'});p.stage(self.idx,self.br,{'EDID':'CopyB'},True);_,blob,ctx=p.build(self.idx);self.assertEqual(ctx,('falloutnv.esm','deadmoney.esm','honesthearts.esm'));out={r.id:r.fields() for r in walk(blob)};self.assertEqual(out[0x01000800]['ZZZZ'],P('<I',0x01000800));self.assertEqual(out[0x02000800]['YNAM'],P('<I',0x02000801));self.assertEqual(out[0x02000800]['MODS'][-8:],P('<Ii',0x02000802,0));self.assertEqual(out[0x03000800]['YNAM'],P('<I',0x02000801))
    def test_cross_reference_from_opaque_record_preserves_bytes(self):
        # An opaque source can retain its prefix while a typed reference points outside it.
        c=plugin(self.root/'Opaque.esp',['FalloutNV.esm'],[group(0,'WEAP',record('WEAP',0x800,[('EDID',z('Gun')),('NAM0',P('<I',0x801)),('ZZZZ',P('<I',0x01000804))])),group(0,'MISC',record('MISC',0x01000804,[('EDID',z('OpaqueItem'))]))]);idx=Index([self.base,self.a,self.b,c]);p=Patch();p.stage(idx,idx.by_key['opaque.esp',0x800],{'NAM0':'deadmoney.esm:000801'});_,blob,ctx=p.build(idx);self.assertEqual(ctx,('falloutnv.esm','opaque.esp','deadmoney.esm'));r=next(r for r in walk(blob) if r.typ=='WEAP');self.assertEqual(r.fields()['NAM0'],P('<I',0x02000801));self.assertEqual(r.fields()['ZZZZ'],P('<I',0x01000804))
    def test_transitive_dependency(self):
        c=plugin(self.root/'AmmoMod.esp',['FalloutNV.esm','HonestHearts.esm'],[group(0,'AMMO',record('AMMO',0x02000803,[('EDID',z('ExtraAmmo'))]))]);idx=Index([self.base,self.a,self.b,c]);p=Patch();p.stage(idx,self.gun,{'NAM0':'ammomod.esp:000803'});_,blob,ctx=p.build(idx);self.assertEqual(ctx,('falloutnv.esm','honesthearts.esm','ammomod.esp'));self.assertEqual(next(r for r in walk(blob) if r.typ=='WEAP').fields()['NAM0'],P('<I',0x02000803))
    def test_wrong_type_and_missing_external(self):
        for v in ('deadmoney.esm:000800','missing.esp:000801','honesthearts.esm:000803'):
            self.assertRaises(ValueError,Patch().stage,self.idx,self.gun,{'NAM0':v})
    def test_no_unused_masters_and_legacy(self):
        p=Patch();p.stage(self.idx,self.gun,{'NAM0':'00000801','DATA.damage':'12'});_,blob,ctx=p.build(self.idx);self.assertEqual(ctx,('falloutnv.esm',));self.assertEqual(next(r for r in walk(blob) if r.typ=='WEAP').fields()['NAM0'],P('<I',0x801))

    def test_gui_cross_reference_and_summary(self):
        import time
        from types import SimpleNamespace
        from unittest.mock import patch
        from app import App
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=gui_master(self.base);d=a.open_records();deadline=time.monotonic()+5
        while d.busy and time.monotonic()<deadline:a.update();time.sleep(.02)
        self.assertFalse(d.busy);d.typ.set('WEAP');d.filter();d.table.selection_set('0');d.inspect();p=d.properties;p.vars['NAM0'].set('deadmoney.esm:000801');self.assertIn('Adds master',p.notice.get());self.assertFalse(p.stage_btn.instate(['disabled']));p.commit();self.assertIn('DeadMoney.esm',d.master_summary.get());d.undo();self.assertIn('no staged edits',d.master_summary.get());d.close()
