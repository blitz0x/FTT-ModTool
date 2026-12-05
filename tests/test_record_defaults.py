import unittest,time
from unittest.mock import patch
from core import World,walk,fields,export,U,z,record
from records import Patch,editable_fields,modified
from ftt.records.record_defaults import PRESETS,row_for,edit_row
from ftt.projects.project_records import prepare,LOCAL_BASE
from ftt.records.record_management_ui import bulk_patch,source_conflicts
import test_record_schema as fixture
import test_project_records as project_fixture

class DefaultsTests(unittest.TestCase):
    def setUp(self):
        self.f=fixture.SchemaTests();self.f.setUp();self.addCleanup(self.f.doCleanups);self.idx=self.f.idx
    def create(self,p,typ,name,**changes):return p.stage(self.idx,row_for(typ),dict(EDID=name,**changes),True)
    def test_all_presets_export_without_template(self):
        p=Patch()
        for t in PRESETS:
            e=self.create(p,t,'Custom'+t);self.assertEqual(e['kind'],'new');self.assertNotIn('source',e);self.assertIn('EDID',editable_fields(self.idx.read(edit_row(self.idx,e))))
        _,blob,ctx=p.build(self.idx);recs=list(walk(blob))[1:];self.assertEqual(set(r.typ for r in recs),set(PRESETS));self.assertEqual(ctx,('falloutnv.esm',));self.assertEqual(source_conflicts(self.idx,p),[])
        self.assertEqual(len(self.idx.search('FTTBlank')),0)
    def test_project_references_and_update(self):
        p=Patch();g=self.create(p,'GLOB','Chance',FLTV='25');self.create(p,'FLST','Forms',entries='[["project:%06X"]]'%g['local']);self.create(p,'LVLI','Loot',LVLG='project:%06X'%g['local'],entries='[["falloutnv.esm:000800",2,3]]')
        _,b,ctx=p.build(self.idx);r={r.typ:r for r in list(walk(b))[1:]};self.assertEqual(U('<I',r['FLST'].fields()['LNAM'])[0],r['GLOB'].id);self.assertEqual(U('<I',r['LVLI'].fields()['LVLG'])[0],r['GLOB'].id);self.assertEqual(U('<h',r['LVLI'].fields()['LVLO'])[0],3)
        p.stage(self.idx,row_for('GLOB'),{'EDID':'Chance','FLTV':'30'},True,g['local']);self.assertEqual(p.data['edits'][-1]['local'],g['local']);self.assertEqual(len(p.data['edits']),3)
        with self.assertRaises(ValueError):self.create(p,'GLOB','Chance')
    def test_optional_insert_and_unchanged_preservation(self):
        r=next(walk(record('RCCT',123,[('EDID',z('Test'))])))
        self.assertIn('FULL',editable_fields(r));self.assertEqual(modified(r,{}),list(fields(r.data())))
        self.assertEqual(modified(r,{'FULL':'Food','DATA.subcategory':'1'}),[('EDID',z('Test')),('FULL',z('Food')),('DATA',b'\1')])
        r=next(walk(record('RCCT',123,[('EDID',z('Test')),('ZZZZ',b'bad')])))
        self.assertNotIn('FULL',editable_fields(r))
    def test_bulk_and_validation(self):
        p=Patch();a=self.create(p,'AMEF','CustomAmmoEffectA');b=self.create(p,'AMEF','CustomAmmoEffectB');q=bulk_patch(self.idx,p,[('project',a['local']),('project',b['local'])],'DATA.value','2.0');self.assertTrue(all(e['changes']['DATA.value']=='2.0' for e in q.data['edits']))
        with self.assertRaises(ValueError):p.stage(self.idx,row_for('LGTM'),{'EDID':'Bad','DATA.near':'20000'},True)
        with self.assertRaises(ValueError):row_for('RACE')
    def test_gui_creation_and_reopen(self):
        from app import App
        from test_records import gui_master
        from ftt.records.record_creation_ui import CreationWizard
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):app=App(self.f.root/'settings.json')
        self.addCleanup(app.destroy);app.game_master=gui_master(self.f.base);app.project=self.f.root/'Example.ftt';studio=app.open_records();deadline=time.monotonic()+8
        while studio.busy and time.monotonic()<deadline:app.update();time.sleep(.02)
        self.assertFalse(studio.busy);wizard=CreationWizard(studio);wizard.query.set('FLST');wizard.tree.selection_set('FLST');wizard.selection();self.assertFalse(wizard.blank.instate(['disabled']));wizard.create();p=studio.properties
        p.vars['EDID'].set('CustomForms');p.commit();self.assertEqual(len(studio.patch.data['edits']),1,p.notice.get());e=studio.patch.data['edits'][0];self.assertEqual(e['kind'],'new');studio.open_identity(('project',e['local']));self.assertEqual(p.vars['EDID'].get(),'CustomForms');studio.pin_current();self.assertEqual(len(studio.pinned),1);studio.close()

class FullProjectDefaultsTests(unittest.TestCase):
    def test_full_project_persistence(self):
        f=project_fixture.RegistryTests();f.setUp();self.addCleanup(f.doCleanups);p=Patch();a=p.stage(f.idx,row_for('GLOB'),{'EDID':'NewGlobal','FLTV':'15'},True);p.stage(f.idx,row_for('FLST'),{'EDID':'NewForms','entries':'[["project:%06X"]]'%a['local']},True);w=prepare(f.w,f.m,f.idx,p);path=f.root/'blank.ftt';w.save(path);w=World.load(path);w.validate();out=f.root/'blank.esp';export(w,f.m,out);r={r.typ:r for r in walk(out.read_bytes()) if r.typ in ('FLST','GLOB')};self.assertEqual(r['GLOB'].id&0xffffff,LOCAL_BASE+a['local']);self.assertEqual(U('<I',r['FLST'].fields()['LNAM'])[0],r['GLOB'].id)
    def test_blank_environment_and_actor_assignment(self):
        from interiors import new_cell
        from ftt.actors.actor_placement import BASE
        from core import P
        f=project_fixture.RegistryTests();f.setUp();self.addCleanup(f.doCleanups);p=Patch()
        lighting=p.stage(f.idx,row_for('LGTM'),{'EDID':'BlankLighting'},True);zone=p.stage(f.idx,row_for('ECZN'),{'EDID':'BlankZone'},True);actor=p.stage(f.idx,row_for('LVLC'),{'EDID':'BlankActorPool'},True)
        w=prepare(f.w,f.m,f.idx,p);w.environment={'encounter':zone['local']};c=new_cell(w,'Test Interior');w.interiors.append(c);c['environment']={'lighting':lighting['local']};w.objects=[{'slot':0,'base':BASE+actor['local'],'x':100,'y':100}];out=f.root/'assigned.esp';export(w,f.m,out);rs=list(walk(out.read_bytes()));lookup=lambda typ:next(r for r in rs if r.typ==typ)
        self.assertEqual(lookup('WRLD').fields()['XEZN'],P('<I',lookup('ECZN').id));self.assertTrue(any(r.typ=='CELL' and r.fields().get('LTMP')==P('<I',lookup('LGTM').id) for r in rs));self.assertTrue(any(r.typ=='REFR' and r.fields().get('NAME')==P('<I',lookup('LVLC').id) for r in rs))
