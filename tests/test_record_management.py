import unittest,time,copy
from unittest.mock import patch
import test_record_schema as fixture
from records import Patch
from ftt.records.record_management_ui import comparison_rows,bulk_patch,bulk_candidates,common_fields

class ManagementTests(unittest.TestCase):
    def setUp(self):
        self.f=fixture.SchemaTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
    def test_bulk_atomic(self):
        f=self.f;p=Patch();a=p.stage(f.idx,f.row(0x800),{'EDID':'ItemOne','DATA.weight':'2'},True);b=p.stage(f.idx,f.row(0x800),{'EDID':'ItemTwo','DATA.weight':'3'},True)
        keys=[('project',a['local']),('project',b['local'])]
        before=copy.deepcopy(p.data)
        q=bulk_patch(f.idx,p,keys,'DATA.weight','4')
        self.assertEqual(p.data,before);self.assertEqual({e['changes']['DATA.weight'] for e in q.data['edits']},{'4'})
        self.assertEqual({e['local'] for e in q.data['edits']},{a['local'],b['local']})
        with self.assertRaises(ValueError):bulk_patch(f.idx,p,keys,'DATA.weight','-1')
        self.assertEqual(p.data,before)
        q=bulk_patch(f.idx,p,keys,'DATA.weight','1.5')
        self.assertTrue(all('DATA.weight' not in e['changes'] for e in q.data['edits']))
    def test_source_conflicts(self):
        from ftt.records.record_management_ui import source_conflicts
        f=self.f;p=Patch();e=p.stage(f.idx,f.row(0x800),{'DATA.weight':'2'})
        self.assertEqual(source_conflicts(f.idx,p),[])
        e['digest']='invalid';self.assertEqual(source_conflicts(f.idx,p)[0][2],'Source record data changed')
    def test_comparison(self):
        from ftt.records.record_schema import typed_properties
        f=self.f;spec=typed_properties(f.idx.read(f.row(0x800)))
        old={'DATA.weight':'1.5','DATA.value':'4'};saved={'DATA.weight':'2','DATA.value':'4'};now={'DATA.weight':'3','DATA.value':'4'}
        rows=comparison_rows(old,saved,now,spec,True)
        self.assertEqual(len(rows),1);self.assertEqual(rows[0][2:],('1.5','2','3','Unsaved'))
    def test_gui_compare_and_pin(self):
        from app import App
        from test_records import gui_master
        f=self.f
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):app=App(f.root/'settings.json')
        self.addCleanup(app.destroy);app.game_master=gui_master(f.base);app.project=f.root/'Example.ftt';studio=app.open_records()
        deadline=time.monotonic()+8
        while studio.busy and time.monotonic()<deadline:app.update();time.sleep(.02)
        self.assertFalse(studio.busy)
        key=('falloutnv.esm',0x800);studio.open_identity(key);p=studio.properties
        p.vars['DATA.weight'].set('2.5');p.commit()
        p.vars['DATA.weight'].set('3.5');studio.refresh_comparison()
        self.assertEqual(studio.compare_rows['DATA.weight'][1:],('1.5','2.5','3.5','Unsaved'))
        studio.compare_tree.selection_set('DATA.weight');studio.revert_selected(True);self.assertEqual(p.vars['DATA.weight'].get(),'2.5')
        studio.refresh_comparison();studio.compare_tree.selection_set('DATA.weight');studio.revert_selected(False);self.assertEqual(p.vars['DATA.weight'].get(),'1.5')
        studio.pin_current();app.update();studio.open_identity(('falloutnv.esm',0x801));studio.pin_current();app.update()
        self.assertEqual(len(studio.pinned),2)
        tab=next(t for t,k in studio.pinned.items() if k==key);studio.record_tabs.select(tab);studio.select_pin()
        self.assertEqual(p.row.identity,key);self.assertEqual(p.vars['DATA.weight'].get(),'1.5')
        p.vars['DATA.weight'].set('2.5');studio.refresh_graph();self.assertTrue(studio.graph_canvas.find_all())
        self.assertTrue(studio.save());self.assertIn(str(app.project),studio.saved_pins)
        studio.close()
        studio=app.open_records();deadline=time.monotonic()+8
        while studio.busy and time.monotonic()<deadline:app.update();time.sleep(.02)
        self.assertFalse(studio.busy);self.assertEqual(set(studio.pinned.values()),{key,('falloutnv.esm',0x801)})
        studio.close()
