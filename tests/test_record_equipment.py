import unittest,time
from unittest.mock import patch
from core import record,group,z,P,U,walk,fields,node_count,World,Master,export
from records import Index,Patch,editable_fields,modified
from ftt.records.record_lists import dumps
from ftt.projects.project_records import prepare,LOCAL_BASE,draft
from test_core import Tests as CoreFixture
from test_records import plugin

class EquipmentTests(unittest.TestCase):
    def setUp(self):
        f=CoreFixture();f.setUp();self.addCleanup(f.tearDown);self.root=f.root;self.base=f.m.path
        head=next(walk(self.base.read_bytes()));body=self.base.read_bytes()[24+len(head.raw):]
        d=bytearray(204);d[12]=32;d[24:28]=b'KEEP';d[36:40]=P('<I',0x210);d[56:60]=P('<I',0x80000000)
        body+=group(0,'WEAP',record('WEAP',0x200,[('EDID',z('Weapon')),('MODL',z('old.nif')),('WMI1',P('<I',0x204)),('DATA',P('<iifhB',100,50,2.,10,3)),('DNAM',bytes(d)),('CRDT',P('<H2xfB3xI',10,1.,0,0))]),record('WEAP',0x201,[('EDID',z('ShortWeapon')),('DNAM',b'\0'*128)]))
        body+=group(0,'ARMO',record('ARMO',0x202,[('EDID',z('Armor')),('MODL',z('male.nif')),('MOD3',z('female.nif')),('BMDT',P('<IB3s',0x80000004,0x20,b'abc')),('DATA',P('<iif',25,100,5.)),('DNAM',P('<hHf4s',150,0,2.,b'keep'))]))
        body+=group(0,'AMMO',record('AMMO',0x203,[('EDID',z('Ammo')),('DATA',P('<fB3xiB',1.,1,1,1)),('DAT2',P('<IIfIf',1,0x210,.1,0,0.)),('RCIL',P('<I',0x205))]),record('AMMO',0x209,[('EDID',z('EmptyAmmo'))]))
        body+=group(0,'IMOD',record('IMOD',0x204,[('EDID',z('Mod')),('DESC',z('Old description')),('DATA',P('<If',25,.1))]))
        body+=group(0,'AMEF',record('AMEF',0x205,[('EDID',z('AmmoEffect')),('DATA',P('<IIf',0,1,1.))]))
        body+=group(0,'MGEF',record('MGEF',0x206,[('EDID',z('RestoreHealth')),('FULL',z('Restore health'))]),record('MGEF',0x207,[('EDID',z('RestoreAP')),('FULL',z('Restore AP'))]))
        a=[('FULL',z('Aid')),('DATA',P('<f',.5)),('ENIT',P('<iB3xIfI',10,2,0,0.,0)),('EFID',P('<I',0x206)),('EFIT',P('<IIIIi',10,0,5,0,16))]
        body+=group(0,'ALCH',record('ALCH',0x208,[('EDID',z('Aid'))]+a),record('ALCH',0x20a,[('EDID',z('ConditionalAid'))]+a+[('CTDA',b'\0'*28)]),record('ALCH',0x20b,[('EDID',z('MalformedAid'))]+a[:-1]))
        body+=group(0,'PROJ',record('PROJ',0x210,[('EDID',z('Projectile'))]))
        self.base.write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,node_count(body),0x1000))],1)+body);self.idx=Index([self.base]);self.m=Master(self.base);self.w=World(size=1)
    def row(self,n):return self.idx.by_key['falloutnv.esm',n]
    def rec(self,n):return self.idx.read(self.row(n))
    def test_weapon_offsets(self):
        r=self.rec(0x200);parts=dict(modified(r,{'DNAM.automatic':'1','DNAM.npc_ammo':'1','DNAM.fire_rate':'2.5','DNAM.strength_req':'7','DNAM.skill_req':'60','DNAM.mod1_effect':'2','DNAM.mod1_a':'4','DNAM.mod1_b':'6','CRDT.damage':'23'}));expected=bytearray(r.fields()['DNAM'])
        for off,fmt,val in [(12,'B',0x22),(56,'I',0x80000002),(64,'f',2.5),(168,'I',7),(200,'I',60),(140,'I',2),(152,'f',4),(184,'f',6)]:b=P('<'+fmt,val);expected[off:off+len(b)]=b
        self.assertEqual(parts['DNAM'],bytes(expected));self.assertEqual(U('<H',parts['CRDT'])[0],23);self.assertNotIn('DNAM.fire_rate',editable_fields(self.rec(0x201)))
    def test_armor_and_text(self):
        r=self.rec(0x202);self.assertEqual(editable_fields(r)['DNAM.dr'],'1.5');p=dict(modified(r,{'DNAM.dr':'12.34','BMDT.slot_0':'1','BMDT.heavy':'1','DATA.health':'250','MOD3':'new.nif'}));self.assertEqual(U('<h',p['DNAM'])[0],1234);self.assertEqual(p['DNAM'][2:],r.fields()['DNAM'][2:]);self.assertEqual(p['BMDT'],P('<IB3s',0x80000005,0xa0,b'abc'));self.assertEqual(p['MOD3'],z('new.nif'));self.assertRaises(ValueError,modified,r,{'MOD3':'../bad.nif'})
    def test_full_project_references(self):
        p=Patch();ef=p.stage(self.idx,self.row(0x205),{'EDID':'NewEffect','DATA.type':'2','DATA.operation':'1','DATA.value':'0.75'},True);mod=p.stage(self.idx,self.row(0x204),{'EDID':'NewMod','DESC':'New description','DATA.value':'50'},True);p.stage(self.idx,self.row(0x203),{'EDID':'NewAmmo','ammo_effects':dumps([[f"project:{ef['local']:06X}"]])},True);p.stage(self.idx,self.row(0x200),{'WMI1':f"project:{mod['local']:06X}"});p.stage(self.idx,self.row(0x208),{'effects':dumps([['00000207',5,0,10,0,12],['00000206',8,0,4,0,16]]),'ENIT.medicine':'1','ENIT.value':'30'});w=prepare(self.w,self.m,self.idx,p);saved=self.root/'equipment.ftt';w.save(saved);w=World.load(saved);out=self.root/'equipment.esp';export(w,self.m,out);rs={r.typ:r for r in walk(out.read_bytes()) if r.typ in ('AMEF','AMMO','WEAP','IMOD','ALCH')};self.assertEqual(rs['AMEF'].id&0xffffff,LOCAL_BASE+ef['local']);self.assertEqual(rs['AMMO'].fields()['RCIL'],P('<I',rs['AMEF'].id));self.assertEqual(rs['WEAP'].fields()['WMI1'],P('<I',rs['IMOD'].id));self.assertEqual(rs['AMEF'].fields()['DATA'],P('<IIf',2,1,.75));self.assertEqual([(k,b) for k,b in fields(rs['ALCH'].data()) if k in ('EFID','EFIT')],[('EFID',P('<I',0x207)),('EFIT',P('<IIIIi',5,0,10,0,12)),('EFID',P('<I',0x206)),('EFIT',P('<IIIIi',8,0,4,0,16))]);self.assertEqual(rs['ALCH'].fields()['ENIT'][4],6)
        q=draft(w.record_registry);q.data['edits']=[e for e in q.data['edits'] if e.get('local')!=ef['local']];self.assertRaises(ValueError,prepare,w,self.m,self.idx,q)
    def test_effect_layout_validation(self):
        self.assertNotIn('effects',editable_fields(self.rec(0x20a)));self.assertNotIn('effects',editable_fields(self.rec(0x20b)))
        for changes in ({'effects':'[]'},{'effects':dumps([['00000206',-1,0,1,0,16]])},{'effects':dumps([['00000206',1,0,1,3,16]])},{'effects':dumps([['00000200',1,0,1,0,16]])}):self.assertRaises(ValueError,Patch().stage,self.idx,self.row(0x208),changes)
        self.assertRaises(ValueError,Patch().stage,self.idx,self.row(0x205),{'DATA.operation':'9'});p=Patch();p.stage(self.idx,self.row(0x209),{'ammo_effects':dumps([['00000205']])});_,blob,_=p.build(self.idx);self.assertEqual(next(r for r in walk(blob) if r.typ=='AMMO').fields()['RCIL'],P('<I',0x205))
    def test_compound_dlc_refs(self):
        dlc=plugin(self.root/'DeadMoney.esm',['FalloutNV.esm'],[group(0,'PROJ',record('PROJ',0x01000210,[('EDID',z('DLCProjectile'))]))]);idx=Index([self.base,dlc]);p=Patch();p.stage(idx,self.row(0x203),{'DAT2.projectile':'deadmoney.esm:000210'});p.stage(idx,self.row(0x200),{'DNAM.projectile':'deadmoney.esm:000210'});_,blob,ctx=p.build(idx);self.assertEqual(ctx,('falloutnv.esm','deadmoney.esm'));rs={r.typ:r for r in walk(blob)};self.assertEqual(U('<I',rs['AMMO'].fields()['DAT2'],4)[0],0x01000210);self.assertEqual(U('<I',rs['WEAP'].fields()['DNAM'],36)[0],0x01000210)
    def test_gui_effect_and_preview(self):
        from app import App
        from dlc import load_data
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):app=App(self.root/'settings.json')
        self.addCleanup(app.destroy);app.game_master=load_data(self.root);studio=app.open_records();deadline=time.monotonic()+5
        while studio.busy and time.monotonic()<deadline:app.update();time.sleep(.02)
        self.assertFalse(studio.busy);props=studio.properties;props.show(studio.index.by_key['falloutnv.esm',0x208]);props.choose_list('effects');d=props.model_picker;app.update();d.q.set('Restore AP');d.refresh();d.available.selection_set('0');d.effect_vars[0].set('25');d.effect_vars[2].set('10');d.effect_vars[4].set('12');d.add();self.assertEqual(d.rows[-1][1:],[25,0,10,0,12]);d.commit();props.commit();self.assertEqual(app.world.record_registry['patch']['edits'][0]['changes']['effects'],dumps([['00000206',10,0,5,0,16],['falloutnv.esm:000207',25,0,10,0,12]]));row=studio.index.by_key['falloutnv.esm',0x202];studio.selected=row;props.show(row);props.vars['MOD3'].set('changed.nif');studio.refresh_preview_models();studio.preview_choice.set('Female equipped model');self.assertEqual(studio.preview_row().model,'changed.nif');props.vars['MOD3'].set('female.nif');studio.close()
