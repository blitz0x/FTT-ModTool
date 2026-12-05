import unittest
from pathlib import Path
from copy import deepcopy
from core import World,walk,export,export_archive,U,z
from records import Index,Patch
from ftt.projects.project_records import prepare,draft,LOCAL_BASE
from multiworld import add,switch
from test_core import Tests

class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.fixture=Tests();self.fixture.setUp();self.addCleanup(self.fixture.tearDown)
        self.m=self.fixture.m;self.root=self.fixture.root;self.idx=Index([self.m.path]);self.w=World(size=1)
    def commit(self,p,w=None):return prepare(w or self.w,self.m,self.idx,p)
    def test_project_global_export_and_reopen(self):
        p=Patch();p.new_global('ExampleGlobal',5);w=self.commit(p)
        path=self.root/'example.ftt';w.save(path);w=World.load(path);w.validate()
        out=self.root/'Example.esp';report=export(w,self.m,out);r=next(r for r in walk(out.read_bytes()) if r.typ=='GLOB')
        self.assertEqual(r.id,0x01000000|LOCAL_BASE|0x800);self.assertEqual(U('<f',r.fields()['FLTV'])[0],5);self.assertEqual(report['project_records'],1)
        p=draft(w.record_registry);p.data['edits'][0]['value']=8;w=self.commit(p,w);export(w,self.m,out)
        r2=next(r for r in walk(out.read_bytes()) if r.typ=='GLOB');self.assertEqual(r.id,r2.id);self.assertEqual(U('<f',r2.fields()['FLTV'])[0],8)
        report=export_archive(w,self.m,self.root/'Example.zip');self.assertEqual(report['project_records'],1)
    def test_shared_objects_update_and_delete_guard(self):
        p=Patch();r=self.idx.by_key['falloutnv.esm',0x101];e=p.stage(self.idx,r,{'EDID':'ProjectRock'},True);w=self.commit(p)
        key=next(iter(w.custom_records));w=add(w,'Second','SecondWorld');self.assertIn(key,w.custom_records)
        w.objects=[{'slot':0,'base':int(key),'x':100,'y':100}];w=switch(w,0);p=draft(w.record_registry);p.stage(self.idx,r,{'EDID':'ProjectRock','MODL':'new.nif'},True,e['local']);w=self.commit(p,w)
        self.assertEqual(w.custom_records[key],w.other_worlds['1']['custom_records'][key]);out=self.root/'World.esp';export(w,self.m,out)
        matches=[r for r in walk(out.read_bytes()) if r.typ=='STAT'];self.assertEqual(len(matches),1);self.assertEqual(matches[0].fields()['MODL'],z('new.nif'))
        before=deepcopy(w.record_registry);p=draft(w.record_registry);p.data['edits'].clear()
        with self.assertRaisesRegex(ValueError,'still placed'):self.commit(p,w)
        self.assertEqual(w.record_registry,before)
    def test_override_and_conflict(self):
        p=Patch();r=self.idx.by_key['falloutnv.esm',0x101];p.stage(self.idx,r,{'MODL':'other.nif'});w=self.commit(p);out=self.root/'Override.esp';export(w,self.m,out)
        self.assertEqual(next(r for r in walk(out.read_bytes()) if r.id==0x101).fields()['MODL'],z('other.nif'))
    def test_new_project_has_no_records(self):
        p=Patch();p.new_global('One',1);w=self.commit(p);self.assertFalse(World(size=1).record_registry);self.assertTrue(w.record_registry)

class AmmoSchemaTests(unittest.TestCase):
    def test_numeric_ammo_and_opaque_data(self):
        from core import record,walk,P
        from records import modified,editable_fields
        r=next(walk(record('AMMO',0x123,[('EDID',z('Ammo')),('DATA',P('<fB3s i B',1.,2,b'XYZ',5,10)),('DAT2',P('<IIfIf',1,0x234,.1,0x345,25.))])))
        self.assertIn('DATA.speed',editable_fields(r))
        parts=dict(modified(r,{'DATA.value':'12','DAT2.weight':'0.5'}))
        self.assertEqual(parts['DATA'],P('<fB3s i B',1.,2,b'XYZ',12,10))
        self.assertEqual(parts['DAT2'],P('<IIfIf',1,0x234,.5,0x345,25.))
        with self.assertRaises(ValueError):modified(r,{'DATA.value':'-1'})
