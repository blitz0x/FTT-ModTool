import json, os, time, unittest
from concurrent.futures import Future
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from types import SimpleNamespace
from app import App
from startup_status import TERMINAL, TASKS, STATE_COLORS
from dlc import load_data

class StartupStatusTests(unittest.TestCase):
    def create(self, path):
        with patch.dict(os.environ, {'NVF_SOFTWARE':'1'}):
            app = App(path)
        self.addCleanup(app.destroy)
        return app

    def wait(self, app, check):
        deadline = time.monotonic()+5
        while not check() and time.monotonic()<deadline:
            app.update();time.sleep(.02)
        self.assertTrue(check())

    def test_no_data_and_reopen_details(self):
        with TemporaryDirectory() as d:
            app=self.create(Path(d)/'settings.json');m=app.loading
            self.assertEqual(m.tasks['master'][0],'Skipped')
            self.assertEqual(m.tasks['records'][0],'Skipped')
            self.assertTrue(all(t[0] in TERMINAL for t in m.tasks.values()))
            self.assertIn('complete',m.button_text.get())
            self.assertIsNone(m.window)
            m.show();app.update();self.assertTrue(m.window.winfo_exists())
            m.hide();self.assertIsNone(m.window)
            m.show();self.assertTrue(m.window.winfo_exists())

    def test_background_status_until_record_future_finishes(self):
        from test_core import Tests
        fixture=Tests();fixture.setUp();self.addCleanup(fixture.tearDown)
        config=fixture.root/'settings.json'
        config.write_text(json.dumps({'data_dir':str(fixture.root)}))
        pending=Future()
        with patch('ftt.records.record_index_service.RecordIndexService.request',return_value=pending):
            app=self.create(config);m=app.loading
            self.assertTrue(app.master_loading)
            self.assertTrue(m.window.winfo_exists());self.assertIsNone(m.window.grab_current())
            self.wait(app,lambda:m.tasks['records'][0]=='Loading')
            self.assertIn('NPC / record index',m.button_text.get())
            self.assertFalse(app.master_loading)
            self.assertIsNone(m.finished)
            pending.set_result(SimpleNamespace(rows=[1,2,3]))
            self.wait(app,lambda:m.tasks['records'][0]=='Done')
            self.assertEqual(m.tasks['records'][1],'3 records indexed.')
            self.assertIsNotNone(m.finished);self.assertIsNone(m.window)

    def test_index_failure_stays_visible(self):
        with TemporaryDirectory() as d:
            app=self.create(Path(d)/'settings.json');m=app.loading
            pending=Future();m.track_records(pending,2);m.show(automatic=True)
            pending.set_exception(ValueError('Invalid plugin'))
            self.wait(app,lambda:m.tasks['records'][0]=='Failed')
            self.assertIn('issues',m.button_text.get());self.assertIn('Invalid plugin',m.tasks['records'][1]);self.assertTrue(m.window.winfo_exists())

    def test_missing_saved_data(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'settings.json';p.write_text(json.dumps({'data_dir':str(Path(d)/'missing')}))
            app=self.create(p);m=app.loading
            self.assertEqual(m.tasks['master'][0],'Failed');self.assertIn('issues',m.button_text.get())

    def test_progress_reports_actual_files(self):
        from test_core import Tests
        fixture=Tests();fixture.setUp();self.addCleanup(fixture.tearDown)
        events=[];load_data(fixture.root,report=events.append)
        self.assertIn('Reading FalloutNV.esm base game records.',events)
        self.assertIn('Indexing locations: FalloutNV.esm',events)

    def test_segmented_status_and_return_to_project(self):
        with TemporaryDirectory() as d:
            app=self.create(Path(d)/'settings.json');m=app.loading
            pending=Future();m.track_records(pending,2);m.show();app.update()
            self.assertEqual(len(m.bar.find_withtag('segment')),len(TASKS))
            self.assertEqual(len(m.bar.find_withtag('activity')),1)
            self.assertIn('7 / 8',m.count.cget('text'))
            self.assertIn('Editor ready',m.hint.cget('text'))
            self.assertEqual(m.rows['records'][2].cget('background'),STATE_COLORS['Loading'])
            m.hide();self.assertIsNone(m.window);self.assertFalse(pending.cancelled())
            pending.set_exception(ValueError('Invalid plugin'));m.tick();m.show();app.update()
            self.assertEqual(m.rows['records'][2].cget('background'),STATE_COLORS['Failed'])
            self.assertEqual(len(m.bar.find_withtag('activity')),0)
            self.assertIn('8 / 8',m.count.cget('text'))
            self.assertIn('issues',m.hint.cget('text'))
