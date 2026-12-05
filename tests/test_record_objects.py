import json,unittest,time
from unittest.mock import patch
from core import P,U,record,group,z,walk,fields,World,Master,export
from records import Index,Patch,editable_fields,modified
from ftt.records.record_defaults import row_for
from narrative import empty_script
from ftt.projects.project_records import prepare,draft
from test_core import Tests as CoreFixture

class ObjectRecordsTests(unittest.TestCase):
    def setUp(self):
        f=CoreFixture();f.setUp();self.addCleanup(f.tearDown);self.root=f.root;self.base=f.m.path
        def g(t,*items):return group(0,t,*(record(t,n,[('EDID',z(name))]+p) for n,name,p in items))
        body=g('TERM',(0x300,'TerminalTemplate',[('OBND',bytes(12)),('FULL',z('Terminal')),('MODL',z('terminal.nif')),('DESC',z('Welcome')),('SNAM',bytes(4)),('PNAM',bytes(4)),('DNAM',bytes((2,0,0,0))),('ITXT',z('Logs')),('RNAM',z('Original log')),('ANAM',b'\0'),*empty_script()]),(0x301,'ScriptedTerminal',[('OBND',bytes(12)),('DESC',z('Welcome')),('DNAM',bytes((2,0,0,0))),('ITXT',z('Scripted')),('RNAM',z('Result')),('ANAM',b'\0'),('SCHR',bytes(20)),('SCDA',b'opaque script'),('SCTX',b'opaque source'),('SCRO',P('<I',0x310))]))
        body+=g('GMST',(0x302,'fTestSetting',[('DATA',P('<f',1.25))]),(0x303,'iTestSetting',[('DATA',P('<i',-1))]),(0x304,'sTestSetting',[('DATA',z('Old string'))]),(0x305,'bTestSetting',[('DATA',P('<i',0))]))
        body+=g('NOTE',(0x306,'VoiceNote',[('OBND',bytes(12)),('FULL',z('Voice')),('DATA',b'\3'),('TNAM',P('<I',0x312)),('SNAM',P('<I',0x313))]),(0x307,'TextNote',[('OBND',bytes(12)),('FULL',z('Text')),('DATA',b'\1'),('TNAM',z('abc'))]))
        body+=g('EXPL',(0x308,'GameExplosion',[('OBND',bytes(12)),('DATA',bytes(52))]))
        proj=bytearray(84);proj[:4]=P('<HH',0x8000,1)
        body+=g('PROJ',(0x309,'GameProjectile',[('OBND',bytes(12)),('MODL',z('projectile.nif')),('DATA',bytes(proj)),('VNAM',P('<I',1))]))
        body+=g('ACTI',(0x310,'Switch',[('OBND',bytes(12)),('MODL',z('switch.nif')),('FULL',z('Switch')),('SNAM',bytes(4)),('XATO',z('Use'))]))
        body+=g('SOUN',(0x311,'Sound',[('OBND',bytes(12)),('FNAM',z('test.wav'))]))
        body+=g('MESG',(0x314,'ConditionalMessage',[('DESC',z('Choose')),('INAM',bytes(4)),('DNAM',P('<I',1)),('ITXT',z('First')),('CTDA',b'unsupported condition'),('ITXT',z('Second'))]))
        self.base.write_bytes(self.base.read_bytes()+body);self.idx=Index([self.base]);self.m=Master(self.base)
    def row(self,n):return self.idx.by_key['falloutnv.esm',n]
    def rec(self,n):return self.idx.read(self.row(n))
    def test_setting_and_note_unions(self):
        for n,key,value,expected in [(0x302,'DATA.value','2.5',P('<f',2.5)),(0x303,'DATA.value','-3',P('<i',-3)),(0x304,'DATA','New string',z('New string')),(0x305,'DATA.value','1',P('<i',1))]:
            self.assertEqual(dict(modified(self.rec(n),{key:value}))['DATA'],expected);self.assertFalse(self.idx.editable(self.row(n),True))
        self.assertNotIn('TNAM',__import__('ftt.records.record_schema', fromlist=["*"]).text_properties(self.rec(0x306)))
        self.assertEqual(__import__('ftt.records.record_schema', fromlist=["*"]).typed_properties(self.rec(0x306))['TNAM'].types,('DIAL',))
        self.assertEqual(dict(modified(self.rec(0x307),{'TNAM':'A\n'*500}))['TNAM'],z('A\n'*500))
        self.assertRaises(ValueError,modified,self.rec(0x303),{'DATA.value':'3.5'})
    def test_menus_and_preservation(self):
        r=self.rec(0x300);data=json.dumps([['Security','First line\nSecond line'],['Logs','Entry']]);p=modified(r,{'menu.terminal':data,'DNAM.unlocked':'1'});self.assertEqual([b for k,b in p if k=='ITXT'],[z('Security'),z('Logs')]);self.assertEqual([b for k,b in p if k=='SCDA'],[b'',b'']);self.assertEqual(dict(p)['DNAM'],bytes((2,2,0,0)))
        r=self.rec(0x301);self.assertNotIn('menu.terminal',editable_fields(r));before=list(fields(r.data()));after=modified(r,{'menu.ITXT.1':'Renamed','menu.RNAM.1':'New result'});self.assertEqual([(k,b) for k,b in before if k not in ('ITXT','RNAM')],[(k,b) for k,b in after if k not in ('ITXT','RNAM')]);self.assertNotIn('menu.buttons',editable_fields(self.rec(0x314)));self.assertEqual(dict(modified(self.rec(0x314),{'menu.ITXT.2':'Changed'}))['CTDA'],b'unsupported condition')
        self.assertRaises(ValueError,modified,self.rec(0x300),{'menu.terminal':'[["", "No label"]]'})
        r=self.idx.read(row_for('MESG'));self.assertRaises(ValueError,modified,r,{'menu.buttons':'Yes\nNo','DNAM.box':'0'},True);self.assertRaises(ValueError,modified,r,{'menu.buttons':'\n'.join(['Button']*11)},True)
    def test_full_project_placement_and_reference_relocation(self):
        p=Patch();token=lambda e:f"project:{e['local']:06X}"
        note=p.stage(self.idx,row_for('NOTE'),{'EDID':'MyNote','TNAM':'Welcome to the outpost'},True)
        p.stage(self.idx,row_for('MESG'),{'EDID':'MyMessage','menu.buttons':'Yes\nNo'},True)
        p.stage(self.idx,row_for('REPU'),{'EDID':'MyReputation','DATA.value':'100'},True)
        expl=p.stage(self.idx,self.row(0x308),{'EDID':'MyGameExplosion','DATA.damage':'10'},True)
        p.stage(self.idx,self.row(0x309),{'EDID':'MyGameProjectile','DATA.explosion':token(expl),'DATA.speed':'250'},True)
        sound=p.stage(self.idx,self.row(0x311),{'EDID':'MySound'},True)
        terminal=p.stage(self.idx,self.row(0x300),{'EDID':'MyTerminal','PNAM':token(note),'menu.terminal':json.dumps([['Welcome','Log']])},True)
        p.stage(self.idx,self.row(0x310),{'EDID':'MyActivator','SNAM':token(sound),'XATO':'Press switch'},True)
        p.stage(self.idx,self.row(0x302),{'DATA.value':'5'})
        w=prepare(World(size=1),self.m,self.idx,p);keys={item['type']:int(k) for k,item in w.custom_records.items()};self.assertIn('TERM',keys);self.assertIn('ACTI',keys)
        w.objects=[{'slot':i,'base':n,'x':100+i*100,'y':100} for i,n in enumerate(keys.values())];from interiors import new_cell
        c=new_cell(w,'Terminal room');w.interiors.append(c);c['objects']=[{'slot':0,'base':keys['TERM'],'x':100,'y':100,'offset':0,'scale':1,'angle':0}]
        path=self.root/'objects.ftt';w.save(path);w=World.load(path);from multiworld import add
        w=add(w,'Second','SecondWorld');w.validate();out=self.root/'objects.esp';export(w,self.m,out);rs=list(walk(out.read_bytes()));bytype={r.typ:r for r in rs if r.typ not in ('CELL','REFR','WRLD')}
        self.assertEqual(U('<I',bytype['TERM'].fields()['PNAM'])[0],bytype['NOTE'].id);self.assertEqual(U('<I',bytype['ACTI'].fields()['SNAM'])[0],bytype['SOUN'].id);self.assertEqual(U('<I',bytype['PROJ'].fields()['DATA'],36)[0],bytype['EXPL'].id);self.assertEqual(U('<H',bytype['PROJ'].fields()['DATA'])[0],0x8000)
        self.assertTrue(any(r.typ=='REFR' and r.fields().get('NAME')==P('<I',bytype['TERM'].id) for r in rs));self.assertEqual([b for k,b in fields(bytype['MESG'].data()) if k=='ITXT'],[z('Yes'),z('No')])
        from ftt.records.record_usage import report
        rows,_=report(w,self.m,self.idx,('project',note['local']));self.assertTrue(any(r[3]==('project',terminal['local']) for r in rows))
        p=draft(w.record_registry);p.data['edits']=[e for e in p.data['edits'] if e.get('local')!=note['local']]
        self.assertRaises(ValueError,prepare,w,self.m,self.idx,p)
    def test_optional_and_dlc_relocation(self):
        r=next(walk(record('TERM',123,[('EDID',z('Plain')),('OBND',bytes(12)),('DESC',z('Welcome')),('DNAM',bytes(4))])))
        self.assertIn('PNAM',editable_fields(r));out=modified(r,{'PNAM':'00000123','menu.terminal':json.dumps([['Read','Text']])});self.assertEqual([t for t,b in out],['EDID','OBND','DESC','PNAM','DNAM','ITXT','RNAM','ANAM','SCHR','SCDA','SCTX'])
        from test_records import plugin
        from dlc import load_data
        dlc=plugin(self.root/'DeadMoney.esm',['FalloutNV.esm'],[group(0,'SOUN',record('SOUN',0x01000300,[('EDID',z('DLCWind')),('OBND',bytes(12)),('FNAM',z('wind.wav'))]))]);idx=Index([self.base,dlc]);m=load_data(self.root);p=Patch()
        n=p.stage(idx,row_for('NOTE'),{'EDID':'DLCPassword','TNAM':'Password'},True);p.stage(idx,idx.by_key['falloutnv.esm',0x300],{'EDID':'DLCTerminal','PNAM':f"project:{n['local']:06X}",'SNAM':'deadmoney.esm:000300'},True)
        w=prepare(World(size=1),m,idx,p);out=self.root/'dlcobjects.esp';export(w,m,out);rs=list(walk(out.read_bytes()));terminal=next(r for r in rs if r.typ=='TERM');note=next(r for r in rs if r.typ=='NOTE');self.assertEqual(terminal.fields()['PNAM'],P('<I',note.id));self.assertEqual(terminal.fields()['SNAM'],P('<I',0x01000300));self.assertEqual(note.id>>24,2)
    def test_gui_terminal_menu(self):
        from app import App
        from test_records import gui_master
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):app=App(self.root/'settings.json')
        self.addCleanup(app.destroy);app.game_master=gui_master(self.base);studio=app.open_records();deadline=time.monotonic()+8
        while studio.busy and time.monotonic()<deadline:app.update();time.sleep(.02)
        self.assertFalse(studio.busy);props=studio.properties;props.show(studio.index.by_key['falloutnv.esm',0x300],True);props.vars['EDID'].set('CustomTerminal');props.choose_terminal_menu('menu.terminal');d=props.model_picker;d.add();d.label.set('Second log');d.text.insert('1.0','Test');d.commit();self.assertIn('Second log',props.vars['menu.terminal'].get());props.commit();self.assertTrue(app.world.record_registry);studio.close()
