import tempfile,unittest
from pathlib import Path
from core import record,group,z,P,U,walk,fields,node_count,World,Master,export
from records import Index,Patch,editable_fields
from ftt.records.record_lists import dumps,spec_for
from ftt.projects.project_records import prepare,draft,LOCAL_BASE
from test_records import plugin
from test_core import Tests as CoreFixture

class RecordListTests(unittest.TestCase):
    def setUp(self):
        self.fixture=CoreFixture();self.fixture.setUp();self.addCleanup(self.fixture.tearDown)
        self.root=self.fixture.root;self.base=self.fixture.m.path
        head=next(walk(self.base.read_bytes()));body=self.base.read_bytes()[24+len(head.raw):]
        body+=group(0,'MISC',record('MISC',0x200,[('EDID',z('Item')),('FULL',z('Supply')),('DATA',P('<if',1,1.))]))
        body+=group(0,'FLST',record('FLST',0x201,[('EDID',z('List')),('LNAM',P('<I',0x200)),('LNAM',P('<I',0x101))]))
        body+=group(0,'CONT',record('CONT',0x202,[('EDID',z('Crate')),('OBND',b'\0'*12),('MODL',z('crate.nif')),('CNTO',P('<Ii',0x200,2)),('DATA',P('<Bf',2,0.)),('ZZZZ',b'keep')]),record('CONT',0x203,[('EDID',z('Owned')),('CNTO',P('<Ii',0x200,1)),('COED',b'\0'*12),('DATA',P('<Bf',0,0.))]))
        self.base.write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,node_count(body),0x1000))],1)+body)
        self.m=Master(self.base);self.idx=Index([self.base]);self.w=World(size=1)
    def row(self,n):return self.idx.by_key['falloutnv.esm',n]
    def test_order_and_empty(self):
        p=Patch();r=self.row(0x201);p.stage(self.idx,r,{'entries':dumps([['00000101'],['00000200'],['00000101']])});_,blob,_=p.build(self.idx)
        self.assertEqual([U('<I',b)[0] for k,b in fields(next(r for r in walk(blob) if r.typ=='FLST').data()) if k=='LNAM'],[0x101,0x200,0x101]);p.stage(self.idx,r,{'entries':'[]'});_,blob,_=p.build(self.idx);self.assertNotIn('LNAM',next(r for r in walk(blob) if r.typ=='FLST').fields())
    def test_project_link_and_container_export(self):
        p=Patch();item=p.stage(self.idx,self.row(0x200),{'EDID':'NewItem'},True);token=f"project:{item['local']:06X}"
        p.stage(self.idx,self.row(0x201),{'EDID':'NewList','entries':dumps([[token],['00000200']])},True)
        p.stage(self.idx,self.row(0x202),{'EDID':'NewCrate','entries':dumps([[token,7],['00000200',3]])},True)
        w=prepare(self.w,self.m,self.idx,p);path=self.root/'New.ftt';w.save(path);w=World.load(path);key=next(iter(w.custom_records));w.objects=[dict(slot=0,base=int(key),x=100,y=100)];out=self.root/'New.esp';export(w,self.m,out)
        rs={r.typ:r for r in walk(out.read_bytes()) if r.typ in ('MISC','FLST','CONT')};n=rs['MISC'].id;self.assertEqual(n&0xffffff,LOCAL_BASE+item['local']);self.assertEqual([U('<I',b)[0] for k,b in fields(rs['FLST'].data()) if k=='LNAM'],[n,0x200]);self.assertEqual([U('<Ii',b) for k,b in fields(rs['CONT'].data()) if k=='CNTO'],[(n,7),(0x200,3)]);self.assertEqual(rs['CONT'].fields()['ZZZZ'],b'keep')
        q=draft(w.record_registry);q.data['edits']=[e for e in q.data['edits'] if e.get('local')!=item['local']];self.assertRaisesRegex(ValueError,'Missing or incompatible project',prepare,w,self.m,self.idx,q)
    def test_invalid_and_ownership(self):
        r=self.row(0x202)
        for value in ('bad','[["00000200",0]]','[["00000201",2]]','[["project:000800",1]]'):
            with self.subTest(value=value):self.assertRaises(ValueError,Patch().stage,self.idx,r,{'entries':value})
        self.assertNotIn('entries',editable_fields(self.idx.read(self.row(0x203))))
    def test_dlc_ref(self):
        dlc=plugin(self.root/'DeadMoney.esm',['FalloutNV.esm'],[group(0,'MISC',record('MISC',0x01000200,[('EDID',z('DLCItem'))]))]);idx=Index([self.base,dlc]);p=Patch();p.stage(idx,self.row(0x202),{'entries':dumps([['deadmoney.esm:000200',2]])});_,blob,ctx=p.build(idx);self.assertEqual(ctx,('falloutnv.esm','deadmoney.esm'));self.assertEqual(next(r for r in walk(blob) if r.typ=='CONT').fields()['CNTO'],P('<Ii',0x01000200,2))
    def test_gui_edit_entries(self):
        import time
        from unittest.mock import patch
        from app import App
        from dlc import load_data
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):app=App(self.root/'settings.json')
        self.addCleanup(app.destroy);app.game_master=load_data(self.root);studio=app.open_records();deadline=time.monotonic()+5
        while studio.busy and time.monotonic()<deadline:app.update();time.sleep(.02)
        self.assertFalse(studio.busy);studio.typ.set('CONT');studio.filter();row=studio.index.by_key['falloutnv.esm',0x202];studio.properties.show(row);props=studio.properties
        props.choose_list('entries');d=props.model_picker;app.update();d.q.set('Supply');d.refresh();d.available.selection_set('0');d.qty.set('4');d.add();self.assertEqual(len(d.rows),2);d.move(-1);d.commit();self.assertFalse(props.stage_btn.instate(['disabled']));props.commit();self.assertEqual(app.world.record_registry['patch']['edits'][0]['changes']['entries'],dumps([['falloutnv.esm:000200',4],['00000200',2]]));studio.undo();self.assertFalse(app.world.record_registry);studio.close()
