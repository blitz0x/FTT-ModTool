"""Rate-limit expensive checks and save attempts; preserve forced close durability."""
import unittest
from unittest.mock import Mock,patch
from types import SimpleNamespace
from pathlib import Path
from tempfile import TemporaryDirectory
from app import App
from session import DeferredSave,load_session
from core import World

class AutosaveIntervalTests(unittest.TestCase):
    def test_cooldown_precedes_full_change_check(self):
        a=SimpleNamespace(auto_timer=None,autosave_tick=Mock(),after=Mock(),_finish_narrative_autosave=Mock(),_start_narrative_autosave=Mock(),recovery_changed=Mock(return_value=True),_next_autosave_check=60)
        with patch('app.time.monotonic',return_value=59.9):App.autosave_tick(a)
        a.recovery_changed.assert_not_called();a._start_narrative_autosave.assert_not_called()
        with patch('app.time.monotonic',return_value=60):App.autosave_tick(a)
        a._start_narrative_autosave.assert_called_once();self.assertEqual(a._next_autosave_check,120)
        with patch('app.time.monotonic',return_value=61):App.autosave_tick(a)
        a.recovery_changed.assert_called_once()

    def test_studio_requests_coalesce_and_failure_retries(self):
        now=[0];owner=Mock();callback=Mock(side_effect=[False,True]);s=DeferredSave(owner,callback,lambda:now[0])
        for _ in range(100):s.request()
        owner.after.assert_called_once_with(60000,s.tick);callback.assert_not_called()
        now[0]=60;s.tick();callback.assert_called_once();self.assertEqual(s.due,120)
        now[0]=120;s.tick();self.assertEqual(callback.call_count,2);self.assertIsNone(s.job)
        s.request();s.flushed();self.assertIsNone(s.job);owner.after_cancel.assert_called_once()

    def test_close_flushes_changes_during_cooldown(self):
        with TemporaryDirectory() as tmp,patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):
            a=App(Path(tmp)/'settings.json')
            a.project=Path(tmp)/'project.nvfw.json';self.assertTrue(a.autosave())
            a.name.set('Latest edit');a.queue_project_autosave()
            with patch.object(a,'recovery_changed',side_effect=AssertionError('Premature change check')):
                a.after_cancel(a.auto_timer);a.autosave_tick()
            a.close()
            self.assertEqual(World.load(Path(tmp)/'project.nvfw.json').name,'Latest edit')
            self.assertEqual(load_session(Path(tmp)/'session.ftt')['world']['name'],'Latest edit')

    def test_worker_completion_restarts_minute(self):
        with TemporaryDirectory() as tmp,patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):
            a=App(Path(tmp)/'settings.json')
            try:
                a.name.set('First edit');a._next_autosave_check=0
                a.after_cancel(a.auto_timer);a.autosave_tick();a._finish_narrative_autosave(wait=True)
                self.assertEqual(load_session(a.session_path)['world']['name'],'First edit')
                a.name.set('Second edit');a.queue_project_autosave()
                with patch.object(a,'recovery_changed',side_effect=AssertionError('Premature change check')):
                    a.after_cancel(a.auto_timer);a.autosave_tick()
                self.assertEqual(load_session(a.session_path)['world']['name'],'First edit')
                self.assertTrue(a.autosave());self.assertEqual(load_session(a.session_path)['world']['name'],'Second edit')
            finally:a.destroy()
