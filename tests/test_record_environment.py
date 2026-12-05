import unittest,time
from unittest.mock import patch
from core import record,group,z,P,U,walk,fields,node_count,World,Master,export
from records import Index,Patch,editable_fields,modified
from ftt.projects.project_records import prepare
from ftt.records.record_lists import dumps,parse,ENV_SPECS
import test_core
from test_records import plugin

class EnvironmentTests(unittest.TestCase):
    def setUp(self):
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown);self.root=f.root;self.base=f.m.path
        h=next(walk(self.base.read_bytes()));body=self.base.read_bytes()[24+len(h.raw):]
        def add(typ,*recs):return group(0,typ,*(record(typ,n,[('EDID',z(name))]+parts) for n,name,parts in recs))
        body+=add('LGTM',(0x300,'Lighting',[('DATA',b'\x01\x02\x03\xaa'+b'\0'*8+P('<ffii3f',10.,100.,0,0,1.,1000.,1.))]))
        body+=add('SOUN',(0x301,'WindSound',[('OBND',b'\0'*12),('FNAM',z('sound\\wind.wav')),('SNDX',P('<BBbBIhBB',2,10,-2,0,0x80000000,0,0,0))]))
        body+=add('WTHR',(0x302,'Weather',[('DNAM',z('sky\\cloud.dds')),('NAM0',b'\x10\x20\x30\xff'*60),('PNAM',b'\0'*96),('FNAM',P('<6f',0,100,0,100,1,1)),('DATA',b'\0'*15),('SNAM',P('<II',0x301,2)),('INAM',b'opaque')]))
        body+=add('CLMT',(0x303,'Climate',[('WLST',P('<IiI',0x302,100,0)),('TNAM',bytes([36,42,108,114,10,0]))]),(0x308,'GlobalClimate',[('WLST',P('<IiI',0x302,100,0x309)),('TNAM',bytes([36,42,108,114,10,0]))]))
        body+=add('GLOB',(0x309,'WeatherChance',[('FNAM',b'f'),('FLTV',P('<f',50))]))
        body+=add('ASPC',(0x304,'Acoustic',[('OBND',b'\0'*12)]+[('SNAM',P('<I',n)) for n in (0x301,0,0,0,0)]+[('WNAM',P('<I',2)),('ANAM',P('<I',4)),('INAM',P('<I',2))]))
        water=bytearray(196);water[0:16]=b'keep unknown1234';water[36:40]=P('<f',100.)
        body+=add('WATR',(0x305,'Water',[('ANAM',b'\x80'),('FNAM',b'\x80'),('DATA',P('<H',0)),('DNAM',bytes(water)),('SNAM',P('<I',0x301))]))
        body+=add('ECZN',(0x306,'Encounter',[('DATA',P('<IbbBB',0,-1,5,0x80,0xaa))]))
        body+=add('REGN',(0x307,'Region',[('RCLR',b'\x10\x20\x30\xaa'),('RPLI',P('<I',100)),('RPLD',P('<ff',1,2)),('RDAT',b'opaque'),('RDMP',z('Test region'))]))
        body+=add('MUSC',(0x310,'Music',[('FNAM',z('music\\ambient.mp3')),('ANAM',P('<f',1.))]))
        self.base.write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,node_count(body),0x1000))],1)+body);self.idx=Index([self.base]);self.m=Master(self.base)
    def row(self,n):return self.idx.by_key['falloutnv.esm',n]
    def rec(self,n):return self.idx.read(self.row(n))
    def token(self,e):return f"project:{e['local']:06X}"
    def test_colors_and_preservation(self):
        r=self.rec(0x300);self.assertEqual(editable_fields(r)['DATA.ambient'],'#010203');d=dict(modified(r,{'DATA.ambient':'#AABBCC','DATA.near':'20'}));self.assertEqual(d['DATA'][:4],b'\xaa\xbb\xcc\xaa');self.assertRaisesRegex(ValueError,'Fog near',modified,r,{'DATA.near':'200'});self.assertRaises(ValueError,modified,r,{'DATA.ambient':'red'})
        d=dict(modified(self.rec(0x302),{'NAM0.0_1':'#123456','DATA.wind':'32'}));self.assertEqual(d['NAM0'][4:8],b'\x12\x34\x56\xff');self.assertEqual(d['INAM'],b'opaque')
        d=dict(modified(self.rec(0x305),{'DNAM.shallow':'#009988','FNAM.reflect':'1'}));self.assertEqual(d['DNAM'][:16],b'keep unknown1234');self.assertEqual(d['DNAM'][40:43],b'\0\x99\x88');self.assertEqual(d['FNAM'],b'\x82')
        d=dict(modified(self.rec(0x306),{'DATA.never_reset':'1','DATA.level':'20'}));self.assertEqual(d['DATA'][5:],bytes((20,0x81,0xaa)))
        self.assertFalse(self.idx.editable(self.row(0x307),True));self.assertEqual(dict(modified(self.rec(0x307),{'RCLR.map':'#FFFFFF'}))['RDAT'],b'opaque');self.assertIn('ANAM.db',editable_fields(self.rec(0x310)))
    def test_full_project(self):
        p=Patch();snd=p.stage(self.idx,self.row(0x301),{'EDID':'ProjectWind','SNDX.4':'1'},True);weather=p.stage(self.idx,self.row(0x302),{'EDID':'ProjectWeather','weather_sounds':dumps([[self.token(snd),2]])},True);p.stage(self.idx,self.row(0x303),{'EDID':'ProjectClimate','weather_entries':dumps([[self.token(weather),80]])},True);p.stage(self.idx,self.row(0x304),{'EDID':'ProjectAcoustics','ambient_sounds':dumps([[self.token(snd),3],[self.token(snd),4]])},True);p.stage(self.idx,self.row(0x305),{'EDID':'ProjectWater','SNAM':self.token(snd)},True)
        w=prepare(World(size=1),self.m,self.idx,p);path=self.root/'env.ftt';w.save(path);out=self.root/'env.esp';export(World.load(path),self.m,out);rs={r.typ:r for r in walk(out.read_bytes()) if r.typ in ('SOUN','WTHR','CLMT','ASPC','WATR')};self.assertEqual(U('<I',rs['WTHR'].fields()['SNAM'])[0],rs['SOUN'].id);self.assertEqual(U('<IiI',rs['CLMT'].fields()['WLST']),(rs['WTHR'].id,80,0));self.assertEqual([U('<I',b)[0] for k,b in fields(rs['ASPC'].data()) if k=='SNAM'],[0,0,0,rs['SOUN'].id,rs['SOUN'].id]);self.assertEqual(U('<I',rs['WATR'].fields()['SNAM'])[0],rs['SOUN'].id)
    def test_protected_layout(self):
        self.assertNotIn('weather_entries',editable_fields(self.rec(0x308)));self.assertEqual(dict(modified(self.rec(0x308),{'TNAM.volatility':'25'}))['WLST'],P('<IiI',0x302,100,0x309));self.assertRaises(ValueError,parse,ENV_SPECS['ASPC'],dumps([['00000301',1],['00000301',1]]));self.assertRaises(ValueError,parse,ENV_SPECS['CLMT'],dumps([['00000302',101]]))
    def test_dlc(self):
        dlc=plugin(self.root/'DeadMoney.esm',['FalloutNV.esm'],[group(0,'WTHR',record('WTHR',0x01000300,[('EDID',z('DLCWeather'))]))]);idx=Index([self.base,dlc]);p=Patch();p.stage(idx,self.row(0x303),{'weather_entries':dumps([['deadmoney.esm:000300',100]])});_,blob,ctx=p.build(idx);r=next(r for r in walk(blob) if r.typ=='CLMT');self.assertEqual(ctx,('falloutnv.esm','deadmoney.esm'));self.assertEqual(U('<IiI',r.fields()['WLST']),(0x01000300,100,0))
    def test_gui(self):
        from app import App
        from dlc import load_data
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):app=App(self.root/'settings.json')
        self.addCleanup(app.destroy);app.game_master=load_data(self.root);studio=app.open_records();deadline=time.monotonic()+5
        while studio.busy and time.monotonic()<deadline:app.update();time.sleep(.02)
        self.assertFalse(studio.busy);props=studio.properties;props.show(studio.index.by_key['falloutnv.esm',0x300]);props.vars['DATA.ambient'].set('#AABBCC');props.commit();self.assertEqual(app.world.record_registry['patch']['edits'][0]['changes']['DATA.ambient'],'#AABBCC');props.show(studio.index.by_key['falloutnv.esm',0x303]);self.assertIn('weather_entries',props.vars)
        from ftt.records.record_list_ui import ReferenceListEditor
        p=props.specs['weather_entries'];d=ReferenceListEditor(props,studio,props.row,p,props.vars['weather_entries'].get(),props.vars['weather_entries'].set);d.contents.selection_set('0');d.qty.set('75');d.set_quantity();d.commit();props.commit();self.assertIn('75',app.world.record_registry['patch']['edits'][1]['changes']['weather_entries']);studio.close()
