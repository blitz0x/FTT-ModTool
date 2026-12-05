import os, time, threading, unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from ftt.records.record_index_service import RecordIndexService
from ftt.projects.project_characters import capture, key

class IndexServiceTests(unittest.TestCase):
    def test_reuse_and_invalidate(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'FalloutNV.esm';p.write_bytes(b'first');started=threading.Event();release=threading.Event()
            def index(paths):
                started.set();release.wait(3);return object()
            s=RecordIndexService()
            with patch('ftt.records.record_index_service.Index',side_effect=index) as mock:
                a=s.request([p]);self.assertTrue(started.wait(2));self.assertIs(a,s.request([p]));release.set();a.result(3);self.assertIs(a,s.request([p]));self.assertEqual(mock.call_count,1)
                p.write_bytes(b'new size');b=s.request([p]);self.assertIsNot(a,b);b.result(3);self.assertEqual(mock.call_count,2)
                c=s.request([p],force=True);self.assertIsNot(c,b);c.result(3);self.assertEqual(mock.call_count,3)
    def test_direct_open_waits_and_restores_saved_character(self):
        from app import App
        from core import World
        from ftt.projects.project_explorer import ProjectExplorer
        from records import Index
        from test_project_characters import ProjectCharacterTests
        f=ProjectCharacterTests();f.setUp();self.addCleanup(f.doCleanups)
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        try:
            a.world=World(size=1);a.game_master=f.m;f.c.shape_values={'Waist':-32};k=key(f.c);a.world.project_characters[k]=capture(f.c)
            started=threading.Event();release=threading.Event()
            def delayed(paths):
                started.set();release.wait(3);return Index(paths)
            with patch('ftt.records.record_index_service.Index',side_effect=delayed) as mock:
                a.prewarm_records();self.assertTrue(started.wait(2));e=a.workflows.explorer('Contents');e.select_tab('Contents');e.tree.selection_set('npc:'+k);e.edit_character();a.update();self.assertIsNone(a.direct_character_window);self.assertIn('automatically',e.char_status.get());release.set()
                end=time.monotonic()+8
                while a.direct_character_window is None and time.monotonic()<end:a.update();time.sleep(.02)
                w=a.direct_character_window;self.assertIsNotNone(w);self.assertEqual(w.character.shape_values['Waist'],-32);self.assertTrue(e.winfo_exists());self.assertIsNone(getattr(a,'record_window',None));self.assertEqual(mock.call_count,1)
                w.destroy();s=a.open_records();end=time.monotonic()+5
                while s.busy and time.monotonic()<end:a.update();time.sleep(.02)
                self.assertIs(s.index,a.record_index_service.future.result());self.assertEqual(mock.call_count,1);s.close()
        finally:a.destroy()
    def test_cancel_pending_open(self):
        from app import App
        from core import World
        from ftt.projects.project_explorer import ProjectExplorer
        from test_project_characters import ProjectCharacterTests
        f=ProjectCharacterTests();f.setUp();self.addCleanup(f.doCleanups)
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        try:
            a.world=World(size=1);a.game_master=f.m;k=key(f.c);a.world.project_characters[k]=capture(f.c)
            from concurrent.futures import Future
            future=Future()
            with patch.object(a.record_index_service,'request',return_value=future):
                e=a.workflows.explorer('Contents');e.tree.selection_set('npc:'+k);e.edit_character();a.update();self.assertIsNotNone(e.character_job);a.select_workflow('Characters');self.assertIsNone(e.character_job);future.set_result(f.idx)
                end=time.monotonic()+.2
                while time.monotonic()<end:a.update();time.sleep(.02)
                self.assertIsNone(a.direct_character_window)
        finally:a.destroy()
