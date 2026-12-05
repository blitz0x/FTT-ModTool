import unittest,threading,time
from unittest.mock import patch
from background_publish import PublishControl,PublishCancelled,run_job
from test_mo2_resources import ResourcePublishTests

class PublishTests(unittest.TestCase):
    def test_cancel_preserves_installed_build(self):
        f=ResourcePublishTests();f.setUp();self.addCleanup(f.doCleanups);_,folder,_=f.publish();before=f.contents(folder);control=PublishControl();original=control.stage
        def stage(label,commit=False):
            if commit:control.cancel()
            original(label,commit)
        with patch.object(control,'stage',side_effect=stage):
            with self.assertRaises(PublishCancelled):f.c.publish(f.w,f.f.m,control=control)
        self.assertEqual(before,f.contents(folder))
    def test_commit_cannot_be_cancelled(self):
        control=PublishControl();control.stage('install',commit=True);self.assertFalse(control.cancel());control.stage('activate',commit=True)
    def test_worker_keeps_tk_timers_running(self):
        import tkinter as tk
        root=tk.Tk();self.addCleanup(root.destroy);main=threading.get_ident();ticks=[];root.after(10,lambda:ticks.append(threading.get_ident()))
        def work(control):
            control.stage('working');time.sleep(.12);return threading.get_ident()
        self.assertNotEqual(run_job(root,root,'Test',work),main);self.assertEqual(ticks,[main]);self.assertFalse(root._publish_busy)
