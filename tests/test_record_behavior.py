import unittest,time
from unittest.mock import patch
from core import record,group,z,P,U,walk,fields,node_count,World,Master,export
from records import Index,Patch,editable_fields,modified
from ftt.projects.project_records import prepare
from ftt.records.record_lists import dumps
import test_core
from test_records import plugin

class BehaviorTests(unittest.TestCase):
    def setUp(self):
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown);self.root=f.root;self.base=f.m.path
        h=next(walk(self.base.read_bytes()));body=self.base.read_bytes()[24+len(h.raw):]
        def add(typ,*recs):return group(0,typ,*(record(typ,n,[('EDID',z(name))]+parts) for n,name,parts in recs))
        self.style=bytearray(64);self.style[36:40]=b'keep';self.style[40:44]=P('<I',0);self.style[4:8]=P('<f',.5)
        self.advanced=bytearray(92);self.advanced[2:4]=b'xx';self.advanced[80:82]=P('<H',0x8000)
        body+=add('CSTY',(0x300,'Style',[('CSSD',bytes(self.style)),('CSTD',bytes(self.advanced)),('CSAD',b'\0'*84)]),(0x307,'OpaqueStyle',[('CSSD',b'opaque')]))
        self.events=[('POBA',b''),('INAM',P('<I',0)),('SCHR',b'opaque'),('TNAM',P('<I',0))]
        common=[('PSDT',P('<bbBbi',-1,-1,0,-1,0)),('IDLF',b'\x00'),('IDLC',b'\0'*4),('IDLT',P('<f',0.)),('CNAM',P('<I',0x300))]+self.events
        body+=add('PACK',(0x301,'Sandbox',[('PKDT',P('<IBxHH2x',0x80000000,12,0,0x8000)),('PLDT',P('<IIi',3,0,128))]+common),(0x302,'Follow',[('PKDT',P('<IBxHH2x',0,1,0,0)),('PSDT',P('<bbBbi',-1,-1,0,-1,0)),('PTDT',P('<iiif',1,0x304,256,0.)),('IDLF',b'\0'),('CNAM',P('<I',0x300))]+self.events),(0x303,'Patrol',[('PKDT',P('<IBxHH2x',0,13,0,0)),('PSDT',P('<bbBbi',-1,-1,0,-1,0)),('CTDA',b'opaque'),('IDLF',b'\0'),('PKPT',b'\x01\xaa')]))
        body+=add('NPC_',(0x304,'Actor',[('ACBS',b'\0'*24),('AIDT',b'\0'*20),('ZNAM',P('<I',0x300))]))
        self.base.write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,node_count(body),0x1000))],1)+body);self.idx=Index([self.base]);self.m=Master(self.base)
    def row(self,n):return self.idx.by_key['falloutnv.esm',n]
    def rec(self,n):return self.idx.read(self.row(n))
    def token(self,e):return f"project:{e['local']:06X}"
    def test_type_specific(self):
        v=editable_fields(self.rec(0x301));self.assertIn('PKDT.no_eat',v);self.assertNotIn('PKDT.remain',v);self.assertNotIn('PLDT.reference',v);self.assertNotIn('PKDT.type',v)
        d=dict(modified(self.rec(0x301),{'PKDT.no_eat':'1','PKDT.run':'1','PSDT.day':'7','PSDT.hour':'8','PSDT.duration':'10','PLDT.distance':'512'}));self.assertEqual(U('<I',d['PKDT'])[0],0x80002000);self.assertEqual(U('<H',d['PKDT'],8)[0],0x8001);self.assertEqual(U('<bbBbi',d['PSDT']),(-1,7,0,8,10));self.assertEqual(U('<IIi',d['PLDT']),(3,0,512))
        self.assertIn('PTDT.reference',editable_fields(self.rec(0x302)));self.assertNotIn('PKDT.no_eat',editable_fields(self.rec(0x302)));self.assertNotIn('conditions',editable_fields(self.rec(0x303)));self.assertEqual(dict(modified(self.rec(0x303),{'PKPT.repeat':'0'}))['PKPT'],b'\0\xaa');self.assertEqual(dict(modified(self.rec(0x303),{'PKPT.repeat':'0'}))['CTDA'],b'opaque')
    def test_combat_preservation(self):
        d=dict(modified(self.rec(0x300),{'CSSD.cover_radius':'600','CSSD.weapons':'2','CSTD.dodge':'30','CSTD.flee':'1','CSAD.0':'1.5'}));self.assertEqual(U('<f',d['CSSD'])[0],600);self.assertEqual(d['CSSD'][36:40],b'keep');self.assertEqual(U('<I',d['CSSD'],40)[0],2);self.assertEqual(d['CSTD'][2:4],b'xx');self.assertEqual(U('<H',d['CSTD'],80)[0],0x8004);self.assertEqual(U('<f',d['CSAD'])[0],1.5);self.assertNotIn('CSSD.cover_radius',editable_fields(self.rec(0x307)));self.assertRaisesRegex(ValueError,'minimum',modified,self.rec(0x300),{'CSSD.wait_min':'5'})
    def test_full_project(self):
        p=Patch();style=p.stage(self.idx,self.row(0x300),{'EDID':'GuardStyle','CSSD.weapons':'2'},True);p.new_global('GuardEnabled',1);g=p.data['edits'][-1]
        pack=p.stage(self.idx,self.row(0x301),{'EDID':'GuardSchedule','CNAM':self.token(style),'conditions':dumps([[74,self.token(g),'=',1.,'Subject',False]])},True)
        p.stage(self.idx,self.row(0x304),{'ZNAM':self.token(style),'packages':dumps([[self.token(pack)]])});w=prepare(World(size=1),self.m,self.idx,p);path=self.root/'behavior.ftt';w.save(path);out=self.root/'behavior.esp';export(World.load(path),self.m,out);rs={r.typ:r for r in walk(out.read_bytes()) if r.typ in ('CSTY','PACK','NPC_','GLOB')};self.assertEqual(rs['NPC_'].fields()['PKID'],P('<I',rs['PACK'].id));self.assertEqual(rs['PACK'].fields()['CNAM'],P('<I',rs['CSTY'].id));parts=list(fields(rs['PACK'].data()));self.assertEqual(parts[-len(self.events):],self.events);i=next(i for i,(k,b) in enumerate(parts) if k=='CTDA');self.assertEqual(parts[i+1][0],'IDLF');self.assertEqual(U('<I',parts[i][1],12)[0],rs['GLOB'].id)
    def test_dlc_target(self):
        dlc=plugin(self.root/'DeadMoney.esm',['FalloutNV.esm'],[group(0,'NPC_',record('NPC_',0x01000300,[('EDID',z('DLCActor'))]))]);idx=Index([self.base,dlc]);p=Patch();p.stage(idx,self.row(0x302),{'PTDT.reference':'deadmoney.esm:000300','PTDT.distance':'350'});_,blob,ctx=p.build(idx);r=next(r for r in walk(blob) if r.typ=='PACK');self.assertEqual(ctx,('falloutnv.esm','deadmoney.esm'));self.assertEqual(U('<iiif',r.fields()['PTDT']),(1,0x01000300,350,0.));self.assertRaises(ValueError,Patch().stage,idx,self.row(0x302),{'PTDT.reference':'falloutnv.esm:000300'})
    def test_gui(self):
        from app import App
        from dlc import load_data
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):app=App(self.root/'settings.json')
        self.addCleanup(app.destroy);app.game_master=load_data(self.root);studio=app.open_records();deadline=time.monotonic()+5
        while studio.busy and time.monotonic()<deadline:app.update();time.sleep(.02)
        self.assertFalse(studio.busy);props=studio.properties;props.show(studio.index.by_key['falloutnv.esm',0x301]);self.assertIn('conditions',props.vars);props.vars['PSDT.hour'].set('8');props.vars['PSDT.duration'].set('6');props.commit();self.assertEqual(app.world.record_registry['patch']['edits'][0]['changes']['PSDT.hour'],'8');studio.close()
