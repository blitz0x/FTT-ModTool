"""Progress UI placement and state regression checks (requires a display)."""
import tkinter as tk
import unittest
from background_publish import PublishProgress, run_job, PublishCancelled
from design_ui import configure_theme, WARNING


class ProgressUITests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.addCleanup(self.root.destroy)
        configure_theme(self.root)
        self.root.geometry('900x680+120+60')
        self.root.update()

    def test_center_uses_main_app_not_small_owner(self):
        owner = tk.Toplevel(self.root)
        owner.geometry('260x180+5+5'); self.root.update()
        view = PublishProgress(owner, 'Verifying published assets and launching…', lambda: None)
        self.root.update()
        d = view.dialog
        self.assertAlmostEqual(d.winfo_rootx()+d.winfo_width()/2,
                               self.root.winfo_rootx()+self.root.winfo_width()/2, delta=12)
        self.assertAlmostEqual(d.winfo_rooty()+d.winfo_height()/2,
                               self.root.winfo_rooty()+self.root.winfo_height()/2, delta=40)
        self.assertGreater(d.winfo_width(), 450)
        self.assertEqual(view.status.get(), 'Verifying published assets and launching…')
        self.assertFalse(view.button.instate(['disabled']))
        view.stage('Installing verified files — cancellation disabled…', True)
        self.root.update()
        self.assertTrue(view.button.instate(['disabled']))
        self.assertEqual(view.activity.cget('text'), 'Protected operation')
        self.assertEqual(view.bar.itemcget(view.segment,'fill'), WARNING)
        self.assertIn('Cancellation is disabled', view.hint.cget('text'))
        d.destroy()

    def test_cancellation_state_and_elapsed(self):
        view = PublishProgress(self.root,'Publishing project…',lambda: None)
        self.root.update(); view.started -= 67; view.tick()
        self.assertEqual(view.elapsed.cget('text'), 'Elapsed  01:07')
        self.assertGreater(view.bar.coords(view.segment)[2]-view.bar.coords(view.segment)[0], 50)
        view.cancelling()
        self.assertTrue(view.button.instate(['disabled']))
        self.assertIn('Cancellation requested', view.status.get())
        self.assertIn('safely',view.hint.cget('text'))
        view.dialog.destroy()

    def test_failed_worker_restores_previous_grab_and_close_handler(self):
        owner=tk.Toplevel(self.root);owner.update();owner.grab_set()
        owner.protocol('WM_DELETE_WINDOW',lambda: None)
        original=owner.protocol('WM_DELETE_WINDOW')
        def fail(control):
            control.stage('Checking files…')
            raise ValueError('test error')
        with self.assertRaisesRegex(ValueError,'test error'):
            run_job(owner,self.root,'Publishing project…',fail)
        self.assertFalse(self.root._publish_busy)
        self.assertIs(owner.grab_current(),owner)
        self.assertEqual(owner.protocol('WM_DELETE_WINDOW'),original)
