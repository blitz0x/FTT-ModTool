import unittest,time
from unittest.mock import patch
from core import record,group,z,P,U,walk,fields,node_count,World,Master,export
from records import Index,Patch,editable_fields,modified
from ftt.records.record_lists import dumps
from ftt.projects.project_records import prepare,draft,LOCAL_BASE
import test_core
from test_records import plugin

class ActorRecordTests(unittest.TestCase):
    def setUp(self):
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown);self.root=f.root;self.base=f.m.path
        h=next(walk(self.base.read_bytes()));body=self.base.read_bytes()[24+len(h.raw):]
        def add(typ,*recs):return group(0,typ,*(record(typ,n,[('EDID',z(name))]+parts) for n,name,parts in recs))
        self.opaque=[('NAM0',b''),('MNAM',b''),('INDX',P('<I',0)),('MODL',z('head.nif')),('FGGS',b'opaque')]
        body+=add('VTYP',(0x300,'Voice',[]));body+=add('HAIR',(0x301,'Hair',[]));body+=add('SPEL',(0x302,'ActorEffect',[]));body+=add('PACK',(0x303,'ExistingPatrol',[]),(0x304,'ExistingSleep',[]))
        body+=add('FACT',(0x305,'BaseFaction',[('FULL',z('Faction')),('DATA',b'\x80\x40\0\0'),('RNAM',P('<i',0)),('MNAM',z('Member')),('FNAM',z('Member')),('RNAM',P('<i',1)),('MNAM',z('Officer')),('FNAM',z('Officer'))]),(0x306,'OtherFaction',[('DATA',b'\0'*4)]))
        body+=add('CLAS',(0x307,'BaseClass',[('FULL',z('Class')),('DESC',z('Description')),('DATA',P('<iiiiIIbB2x',32,34,35,-1,0x80,0,7,50)),('ATTR',bytes([5]*7))]))
        body+=add('RACE',(0x308,'BaseRace',[('FULL',z('Race')),('DESC',z('Description')),('DATA',P('<14b2x4fI',*([-1,0]*7),1.,1.,1.,1.,0x80)),('VTCK',P('<II',0x300,0x300)),('DNAM',P('<II',0x301,0x301)),('CNAM',b'\x01\x02')]+self.opaque))
        acbs=P('<IHHhHHHfhH',0x80,100,0,1250,1,30,100,0.,0,0)
        aidt=P('<BBBBB3xIbBbBi',0,2,50,50,0,0,7,50,1,0,512)
        body+=add('NPC_',(0x309,'BaseNPC',[('ACBS',acbs),('RNAM',P('<I',0x308)),('EAMT',P('<H',0)),('AIDT',aidt),('CNAM',P('<I',0x307)),('DATA',P('<i7B',100,*([5]*7))),('DNAM',bytes([20]*28))]))
        creature=[('EAMT',P('<H',0)),('ACBS',P('<IHHhHHHfhH',0,100,0,5,1,30,100,0.,0,0)),('AIDT',aidt),('DATA',P('<BBBBh2xh7B',0,50,0,20,100,15,*([5]*7))),('RNAM',b'\x01'),('BNAM',P('<f',1.))]
        body+=add('CREA',(0x30A,'BaseCreature',creature),(0x30D,'ProtectedCreature',[('ACBS',acbs),('SNAM',P('<Ib3s',0x305,1,b'abc')),('AIDT',aidt),('DATA',b'opaque')]))
        body+=add('LVLN',(0x30B,'NPCPool',[('LVLD',b'\x00'),('LVLF',b'\x80'),('LVLO',P('<h2xIh2x',1,0x309,1))]))
        body+=add('LVLC',(0x30C,'CreaturePool',[('LVLD',b'\x00'),('LVLF',b'\x80'),('LVLO',P('<h2xIh2x',1,0x30A,1))]),(0x30E,'OwnedPool',[('LVLO',P('<h2xIh2x',1,0x30A,1)),('COED',b'\0'*12)]))
        self.base.write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,node_count(body),0x1000))],1)+body);self.idx=Index([self.base]);self.m=Master(self.base)
    def row(self,n):return self.idx.by_key['falloutnv.esm',n]
    def rec(self,n):return self.idx.read(self.row(n))
    def token(self,e):return f"project:{e['local']:06X}"
    def test_fields(self):
        npc=self.rec(0x309);v=editable_fields(npc);self.assertNotIn('ACBS.level',v);self.assertEqual(v['ACBS.level_mult'],'1.25');self.assertEqual(v['AIDT.teaches'],'7');self.assertEqual(v['DNAM.guns'],'20')
        parts=dict(modified(npc,{'ACBS.level_mult':'1.75','AIDT.aggression':'3','AIDT.teaches':'12','DNAM.guns':'70'}));self.assertEqual(U('<h',parts['ACBS'],8)[0],1750);self.assertEqual(parts['AIDT'][12],12);self.assertEqual(parts['DNAM'][9],70);self.assertEqual(parts['DNAM'][23],20)
        creature=self.rec(0x30A);self.assertEqual(editable_fields(creature)['ACBS.level'],'5');self.assertNotIn('ACBS.level_mult',editable_fields(creature));self.assertEqual(U('<h',dict(modified(creature,{'DATA.damage':'25'}))['DATA'],8)[0],25)
        self.assertRaises(ValueError,modified,npc,{'AIDT.teaches':'44'})
    def test_race_and_class(self):
        r=self.rec(0x308);v=editable_fields(r);self.assertNotIn('MODL',v);self.assertEqual(v['DATA.male_height'],'1.0');parts=modified(r,{'DATA.male_height':'1.15','DATA.skill1':'44','DATA.boost1':'10','DATA.playable':'1'});d=dict(parts)['DATA'];self.assertEqual(U('<bb',d),(44,10));self.assertAlmostEqual(U('<f',d,16)[0],1.15);self.assertEqual(U('<I',d,32)[0],0x81);self.assertEqual(parts[-len(self.opaque):],self.opaque)
        d=dict(modified(self.rec(0x307),{'DATA.tag1':'44','DATA.teaches':'12','ATTR.luck':'8'}));self.assertEqual(U('<i',d['DATA'])[0],44);self.assertEqual(d['DATA'][24],12);self.assertEqual(d['ATTR'][-1],8)
    def test_full_project(self):
        p=Patch();f=p.stage(self.idx,self.row(0x305),{'EDID':'CustomFaction','DATA.crime':'1','relations':dumps([['00000306',-10,1]])},True);c=p.stage(self.idx,self.row(0x307),{'EDID':'CustomClass','DATA.tag1':'44'},True);r=p.stage(self.idx,self.row(0x308),{'EDID':'CustomRace','DATA.male_height':'1.2'},True)
        p.stage(self.idx,self.row(0x309),{'RNAM':self.token(r),'CNAM':self.token(c),'memberships':dumps([[self.token(f),1]]),'packages':dumps([['00000304'],['00000303']]),'actor_effects':dumps([['00000302']])});a=p.stage(self.idx,self.row(0x30A),{'EDID':'CustomCreature','DATA.damage':'30','memberships':dumps([[self.token(f),0]]),'actor_effects':dumps([['00000302']])},True)
        p.stage(self.idx,self.row(0x30B),{'EDID':'CustomNPCPool','LVLF.each':'1','entries':dumps([['00000309',1,5]])},True);p.stage(self.idx,self.row(0x30C),{'EDID':'CustomCreaturePool','entries':dumps([[self.token(a),2,10]])},True)
        w=prepare(World(size=1),self.m,self.idx,p);path=self.root/'actor.ftt';w.save(path);out=self.root/'actor.esp';export(World.load(path),self.m,out);rs={r.typ:r for r in walk(out.read_bytes()) if r.typ in ('FACT','CLAS','RACE','NPC_','CREA','LVLN','LVLC')}
        self.assertEqual(rs['FACT'].fields()['XNAM'],P('<IiI',0x306,-10,1));self.assertEqual(rs['FACT'].fields()['DATA'],b'\x80\x41\0\0');self.assertEqual(rs['NPC_'].fields()['RNAM'],P('<I',rs['RACE'].id));self.assertEqual(rs['NPC_'].fields()['CNAM'],P('<I',rs['CLAS'].id));self.assertEqual(rs['NPC_'].fields()['SNAM'],P('<Ib3x',rs['FACT'].id,1));self.assertEqual([U('<I',b)[0] for k,b in fields(rs['NPC_'].data()) if k=='PKID'],[0x304,0x303]);self.assertEqual(rs['CREA'].fields()['SNAM'],P('<Ib3x',rs['FACT'].id,0));self.assertEqual(rs['CREA'].fields()['SPLO'],P('<I',0x302));self.assertEqual(rs['LVLC'].fields()['LVLO'],P('<h2xIh2x',10,rs['CREA'].id,2));self.assertEqual(rs['LVLN'].fields()['LVLF'],b'\x82');self.assertEqual(rs['CREA'].id&0xffffff,LOCAL_BASE+a['local']);q=draft(w.record_registry);q.data['edits']=[e for e in q.data['edits'] if e.get('local')!=f['local']];self.assertRaises(ValueError,prepare,w,self.m,self.idx,q)
    def test_cycle_and_protected(self):
        p=Patch();a=p.stage(self.idx,self.row(0x30C),{'EDID':'PoolA'},True);b=p.stage(self.idx,self.row(0x30C),{'EDID':'PoolB','entries':dumps([[self.token(a),1,1]])},True);p.stage(self.idx,self.row(0x30C),{'EDID':'PoolA','entries':dumps([[self.token(b),1,1]])},True,a['local']);self.assertRaisesRegex(ValueError,'Recursive leveled loot',p.build,self.idx)
        self.assertNotIn('entries',editable_fields(self.rec(0x30E)));self.assertNotIn('memberships',editable_fields(self.rec(0x30D)));self.assertNotIn('DATA.damage',editable_fields(self.rec(0x30D)));self.assertNotIn('LVLF.use_all',editable_fields(self.rec(0x30C)))
        self.assertRaises(ValueError,Patch().stage,self.idx,self.row(0x30B),{'entries':dumps([['0000030A',1,1]])});self.assertRaises(ValueError,Patch().stage,self.idx,self.row(0x309),{'memberships':dumps([['00000305',128]])})
    def test_dlc_refs(self):
        dlc=plugin(self.root/'DeadMoney.esm',['FalloutNV.esm'],[group(0,'FACT',record('FACT',0x01000300,[('EDID',z('DLCFaction')),('DATA',b'\0'*4)])),group(0,'VTYP',record('VTYP',0x01000301,[('EDID',z('DLCVoice'))]))]);idx=Index([self.base,dlc]);p=Patch();p.stage(idx,self.row(0x305),{'relations':dumps([['deadmoney.esm:000300',15,2]])});p.stage(idx,self.row(0x308),{'VTCK.female':'deadmoney.esm:000301'});_,blob,ctx=p.build(idx);self.assertEqual(ctx,('falloutnv.esm','deadmoney.esm'));rs={r.typ:r for r in walk(blob)};self.assertEqual(rs['FACT'].fields()['XNAM'],P('<IiI',0x01000300,15,2));self.assertEqual(rs['RACE'].fields()['VTCK'],P('<II',0x300,0x01000301))
    def test_gui_relations(self):
        from app import App
        from dlc import load_data
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):app=App(self.root/'settings.json')
        self.addCleanup(app.destroy);app.game_master=load_data(self.root);studio=app.open_records();deadline=time.monotonic()+5
        while studio.busy and time.monotonic()<deadline:app.update();time.sleep(.02)
        self.assertFalse(studio.busy);props=studio.properties;props.show(studio.index.by_key['falloutnv.esm',0x305]);props.choose_list('relations');d=props.model_picker;app.update();d.q.set('OtherFaction');d.refresh();d.available.selection_set('0');d.qty.set('-20');d.reaction.set('Enemy');d.add();self.assertEqual(d.rows,[['falloutnv.esm:000306',-20,1]]);d.commit();props.commit();self.assertEqual(app.world.record_registry['patch']['edits'][0]['changes']['relations'],dumps([['falloutnv.esm:000306',-20,1]]));studio.close()
