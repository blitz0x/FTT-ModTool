import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from diagnostic_launcher import launch
from diagnostics import run, sample, log

class DiagnosticsTests(unittest.TestCase):
    def test_normal_exit(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            code='import os,pathlib; pathlib.Path(os.environ["NVF_DIAGNOSTIC_SESSION"],"clean_exit").write_text("normal") ; print("hello")'
            self.assertEqual(launch(p,[sys.executable,'-c',code]),0)
            report=json.loads((p/'exit.json').read_text());self.assertTrue(report['clean_app_exit']);self.assertFalse(report['abnormal_or_unconfirmed']);self.assertIn('hello',(p/'console.log').read_text())
    def test_abrupt_exit(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);self.assertEqual(launch(p,[sys.executable,'-c','import os; os._exit(17)']),1)
            report=json.loads((p/'exit.json').read_text());self.assertEqual(report['exit_hex'],'0x00000011');self.assertTrue(report['abnormal_or_unconfirmed']);self.assertFalse(report['clean_app_exit'])
    def test_startup_exception_logged(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{'NVF_DIAGNOSTIC_SESSION':d}):
            def fail():raise ValueError('startup test')
            with self.assertRaises(ValueError):run(fail)
            p=Path(d);self.assertIn('startup test',(p/'events.log').read_text());self.assertFalse((p/'clean_exit').exists())
    def test_normal_runtime_and_sample(self):
        class FakeApp:
            def after(self,ms,fn):return 'timer'
            def after_cancel(self,timer):pass
            def mainloop(self):
                self.report_callback_exception(ValueError,ValueError('callback test'),None)
                self.first=sample('diag-test');self.second=sample('diag-test')
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'NVF_DIAGNOSTIC_SESSION':d}):
            app=FakeApp();run(lambda:app)
            p=Path(d);self.assertTrue(app.first);self.assertFalse(app.second);self.assertIn('callback test',(p/'events.log').read_text());self.assertTrue((p/'clean_exit').exists());self.assertTrue((p/'faults.log').exists())
    def test_watchdog_writes_thread_snapshot(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'NVF_DIAGNOSTIC_SESSION':d}):
            import faulthandler,time
            original=faulthandler.dump_traceback_later
            def quick(timeout,**kw):original(.05,**kw)
            class FakeApp:
                def after(self,ms,fn):return 'timer'
                def after_cancel(self,timer):pass
                def mainloop(self):time.sleep(.15)
            with patch('diagnostics.faulthandler.dump_traceback_later',side_effect=quick):run(FakeApp)
            self.assertIn('Timeout', (Path(d)/'faults.log').read_text())
    @unittest.skipIf(sys.platform=='win32','Linux signal-based test; real Windows faults require Windows')
    def test_fatal_fault_trace_and_supervisor(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);code='from diagnostics import run; import os,signal; run(lambda: os.kill(os.getpid(),signal.SIGSEGV))'
            # Disable core files for the intentionally crashing child.
            code='import resource; resource.setrlimit(resource.RLIMIT_CORE,(0,0)); '+code
            self.assertEqual(launch(p,[sys.executable,'-c',code]),1)
            self.assertIn('Segmentation fault',(p/'faults.log').read_text());self.assertTrue(json.loads((p/'exit.json').read_text())['abnormal_or_unconfirmed'])
