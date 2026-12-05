"""Regression for Tkinter root hierarchy collision after loading FalloutNV.esm."""
import time
import zipfile
import unittest
from unittest.mock import patch
from app import App
import test_core

class GuiRegression(unittest.TestCase):
    def test_load_master_and_dispatch_events(self):
        fixture = test_core.Tests()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        app = App(fixture.root / "settings.json")
        app.select_workflow('World Builder',remember=False)
        self.addCleanup(app.destroy)
        errors = []
        app.report_callback_exception = lambda *args: errors.append(args)
        app.update()
        self.assertIsNone(app.master)
        self.assertIsNone(app.game_master)
        self.assertIs(app.canvas._root(), app)
        with patch('app.filedialog.askdirectory', return_value=str(fixture.root)):
            app.load_master()
        deadline = time.monotonic() + 5
        while app.game_master is None and time.monotonic() < deadline:
            app.update()
            time.sleep(.02)
        self.assertIsNotNone(app.game_master)
        self.assertIsNone(app.master)
        self.assertIs(app.canvas._root(), app)
        self.assertIs(app.nametowidget(str(app.canvas)), app.canvas)
        self.assertTrue(app.new_named_project('GUI regression',fixture.root))
        self.assertTrue(app.locations.create_exterior('Test exterior','TestExterior',1,42,0))
        app.update()
        self.assertTrue(app.canvas.winfo_ismapped())
        events = []
        app.canvas.bind('<<RegressionEvent>>', lambda event: events.append(event.widget))
        app.canvas.event_generate('<<RegressionEvent>>')
        app.update()
        self.assertEqual(events, [app.canvas])
        app.query.set('TestRock')
        app.update()
        self.assertTrue(any(e.edid == 'TestRock' for e in app.asset_results))
        archive=fixture.root/'Test mod.zip'
        with patch('app.filedialog.asksaveasfilename',return_value=str(archive)) as dialog, patch('app.messagebox.showinfo') as success, patch('app.messagebox.showerror') as error:
            app.do_export()
            self.assertEqual(dialog.call_args.kwargs['defaultextension'],'.zip')
            error.assert_not_called(); success.assert_called_once()
        with zipfile.ZipFile(archive) as zf:
            from multiworld import project_edid
            self.assertEqual(zf.namelist(),[project_edid(app.world)+'.esp'])
            from core import walk
            self.assertEqual(sum(r.typ=='WRLD' for r in walk(zf.read(zf.namelist()[0]))),1)
        self.assertTrue((fixture.root/'Test mod.zip.report.json').is_file())
        self.assertTrue((fixture.root/'Test mod.zip.README.txt').is_file())
        from portable_release import verify_report
        self.assertEqual(verify_report(archive),1)
        self.assertEqual(errors, [])

    def test_remember_master_across_restarts(self):
        fixture = test_core.Tests(); fixture.setUp()
        self.addCleanup(fixture.tearDown)
        config = fixture.root / 'user' / 'settings.json'
        def wait_for_master(app):
            deadline = time.monotonic() + 5
            while app.master_loading and time.monotonic() < deadline:
                app.update(); time.sleep(.02)
            self.assertIsNotNone(app.game_master)
            self.assertFalse(app.master_loading)
        first = App(config)
        try:
            with patch('app.filedialog.askdirectory', return_value=str(fixture.root)):
                first.load_master()
            wait_for_master(first)
            self.assertTrue(config.is_file())
        finally:
            first.destroy()
        with patch('app.filedialog.askdirectory') as dialog:
            second = App(config)
            try:
                wait_for_master(second)
                self.assertEqual(second.game_master.path, fixture.m.path)
                dialog.assert_not_called()
                self.assertTrue(all(not b.instate(['disabled']) for b in second.master_buttons))
            finally:
                second.destroy()
        fixture.m.path.unlink()
        third = App(config)
        try:
            self.assertIsNone(third.game_master)
            self.assertFalse(third.master_loading)
            self.assertIn('missing', third.master_status.get())
        finally:
            third.destroy()

    def test_corrupt_settings_and_failed_master(self):
        fixture = test_core.Tests(); fixture.setUp()
        self.addCleanup(fixture.tearDown)
        config = fixture.root / 'settings.json'
        config.write_text('not json')
        app = App(config)
        try:
            self.assertFalse(app.master_loading)
            bad = fixture.root / 'bad.esm'; bad.write_bytes(b'bad')
            with patch('app.messagebox.showerror') as error:
                app.start_master_load(bad)
                deadline = time.monotonic() + 5
                while app.master_loading and time.monotonic() < deadline:
                    app.update(); time.sleep(.02)
                error.assert_called_once()
            self.assertIsNone(app.game_master)
            self.assertEqual(config.read_text(), 'not json')
        finally:
            app.destroy()

if __name__ == '__main__':
    unittest.main(verbosity=2)
