"""Regression coverage for final performance and read-only verification work."""
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch, Mock
from background_publish import run_project_check, PublishCancelled, PublishControl
from core import World


class CheckWorkerTests(unittest.TestCase):
    def test_detached_verification_and_responsive_ui(self):
        import tkinter as tk
        root=tk.Tk();self.addCleanup(root.destroy)
        root.world=World(size=1);root.game_master=object();seen=[]
        root.world.objects.append({'slot':0,'x':100})
        main=threading.get_ident()
        def check(w,m):
            self.assertNotEqual(threading.get_ident(),main)
            self.assertIs(m,root.game_master)
            self.assertIsNot(w,root.world)
            w.objects[0]['x']=999
            time.sleep(.12)
            return w.objects[0]['x']
        root.after(15,lambda:seen.append(root.world.objects[0]['x']))
        self.assertEqual(run_project_check(root,root,'Check',check),999)
        self.assertEqual(seen,[100]);self.assertEqual(root.world.objects[0]['x'],100)
        self.assertFalse(root._publish_busy)
    def test_cancel_read_only_verification_discards_result(self):
        import tkinter as tk
        root=tk.Tk();self.addCleanup(root.destroy);root.world=World(size=1);root.game_master=None
        def cancel():
            dialogs=[x for x in root.winfo_children() if isinstance(x,tk.Toplevel)]
            if dialogs:dialogs[0].winfo_children()[0].winfo_children()[-1].invoke()
        root.after(30,cancel)
        def check(w,m):time.sleep(.15);return 'must not be returned'
        with self.assertRaises(PublishCancelled):run_project_check(root,root,'Check',check)
        self.assertFalse(root._publish_busy)
    def test_home_installed_check_runs_off_main_thread(self):
        from test_home_explorer import HomeExplorerTests
        f=HomeExplorerTests();f.setUp();self.addCleanup(f.doCleanups)
        a=f.a;panel=a.workflows.home_explorer;main=threading.get_ident()
        def inspect(w,c):
            self.assertNotEqual(threading.get_ident(),main)
            self.assertIsNot(w,a.world)
            return 'test installation verified'
        with patch('ftt.characters.character_exclusion.inspect_install',side_effect=inspect),patch('ftt.projects.project_explorer.messagebox.showwarning') as message:
            panel.check_export_selection();self.assertIn('test installation verified',message.call_args.args[1])
    def test_launch_cancel_before_process(self):
        from test_mo2_resources import ResourcePublishTests
        f=ResourcePublishTests();f.setUp();self.addCleanup(f.doCleanups)
        f.publish();f.c.activate(f.w)
        control=PublishControl();original=control.stage
        def stage(label,commit=False):
            if commit:control.cancel()
            original(label,commit)
        with patch.object(control,'stage',side_effect=stage),patch('mo2.subprocess.Popen') as launch:
            with self.assertRaises(PublishCancelled):f.c.launch(f.w,f.f.m,control=control)
            launch.assert_not_called()

class IdleRosterTests(unittest.TestCase):
    def test_unchanged_narrative_does_not_clone_on_each_refresh(self):
        from test_narrative_responsiveness import WizardTests
        f=WizardTests();f.setUp();self.addCleanup(f.doCleanups)
        p=f.panel;p.refresh()
        with patch('narrative_ui.deepcopy',side_effect=AssertionError('idle copy')):
            p.refresh();p.refresh()
        f.a.world.narrative['quests'][f.f.q]['name']='Changed in place'
        p.refresh();self.assertEqual(p.trees['quests'].item(f.f.q,'text'),'Changed in place')
    def test_background_poll_throttles_idle_refresh(self):
        import queue
        from app import App
        a=SimpleNamespace(events=queue.Queue(),loading=Mock(),after=Mock(),poll=Mock(),_finish_narrative_autosave=Mock(),workflows=SimpleNamespace(active='Home',refresh=Mock()))
        with patch('app.time.monotonic',return_value=10):
            App.poll.__wrapped__(a);App.poll.__wrapped__(a)
        a.workflows.refresh.assert_called_once()
        with patch('app.time.monotonic',return_value=11):
            a._publish_busy=True;App.poll.__wrapped__(a)
        a.workflows.refresh.assert_called_once()
        with patch('app.time.monotonic',return_value=12):
            a._publish_busy=False;App.poll.__wrapped__(a)
        self.assertEqual(a.workflows.refresh.call_count,2)
