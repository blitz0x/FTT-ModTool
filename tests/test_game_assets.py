import unittest, time
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace
from ftt.records.record_ui import browse_records, RecordStudio, DEFAULT_SCOPE, ALL_SCOPE, PAGE
from records import Index
from core import group, record, z
from test_records import RecordTests, plugin
from test_meshes import fixture_nif

class BrowseTests(unittest.TestCase):
    def setUp(self):
        f=RecordTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f
    def test_default_all_sources_and_scope(self):
        idx=self.f.idx
        rows=browse_records(idx);self.assertEqual(len(rows),2);self.assertTrue(all(r.typ=='MISC' for r in rows));self.assertEqual(len(browse_records(idx,scope=ALL_SCOPE)),4)
        self.assertEqual(len(browse_records(idx,scope='All types')),4)
        self.assertEqual(len(browse_records(idx,query='0x01000803')),1)
        self.assertEqual(len(browse_records(idx,source='FalloutNV.esm')),0)
        self.assertEqual(len(browse_records(idx,source='FalloutNV.esm',winning=False)),1)
        self.assertEqual(len(browse_records(idx,query='DLC name')),1)
    def test_window_results_pagination_and_preview(self):
        f=self.f;path=f.base;path.write_bytes(path.read_bytes()+group(0,'STAT',b''.join(record('STAT',0x1000+i,[('EDID',z(f'Object{i:03}')),('MODL',z('sample.nif'))]) for i in range(125))))
        (f.root/'meshes').mkdir();(f.root/'meshes'/'sample.nif').write_bytes(fixture_nif())
        from app import App
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        self.addCleanup(a.destroy);errors=[];a.report_callback_exception=lambda *e:errors.append(e)
        a.game_master=SimpleNamespace(path=path,entries={});d=RecordStudio(a);d.geometry('890x580');end=time.monotonic()+5
        while d.busy and time.monotonic()<end:a.update();time.sleep(.02)
        self.assertFalse(d.busy);self.assertEqual(d.typ.get(),DEFAULT_SCOPE);self.assertGreater(len(d.results),PAGE);self.assertEqual(len(d.table.get_children()),PAGE);self.assertTrue(d.next_btn.winfo_ismapped());self.assertFalse(d.next_btn.instate(['disabled']));d.next_btn.invoke();a.update();self.assertGreater(d.page,0);self.assertTrue(d.next_btn.instate(['disabled']));d.clear_filters();d.query.set('Object001');d.filter();d.table.selection_set('0');d.inspect();a.update()
        self.assertIn('Object001',d.detail.get());self.assertFalse(d.retexture_btn.instate(['disabled']));end=time.monotonic()+5
        while d.model_visual.preview.mesh is None and time.monotonic()<end:a.update();time.sleep(.02)
        self.assertIsNotNone(d.model_visual.preview.mesh);d.workspace.select(d.changes_tab);a.update();d.focus_search();self.assertEqual(d.workspace.index(d.workspace.select()),0);self.assertFalse(errors);d.close()
