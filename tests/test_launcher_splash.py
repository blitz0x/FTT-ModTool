import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from startup_bridge import StartupBridge, ENV
from diagnostic_launcher import launch


class LauncherSplashTests(unittest.TestCase):
    def test_bridge_snapshot_and_handoff(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'startup-progress.json'
            bridge=StartupBridge(path)
            bridge.report({'graphics':['Loading','OpenGL',1,None]})
            self.assertEqual(bridge.read(),{'graphics':['Loading','OpenGL']})
            self.assertFalse(bridge.ready())
            bridge.finish()
            self.assertTrue(StartupBridge(path).ready())
            self.assertIsNone(bridge.path)

    def test_launcher_paints_before_spawn_and_handoff(self):
        from launcher_splash import LauncherSplash
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)
            splash=LauncherSplash()
            try:
                self.assertTrue(splash.status.window.winfo_ismapped())
                self.assertIn('importing',splash.status.tasks['settings'][1])
                # Simulate a long startup stage followed by a ready editor that
                # stays alive. The supervisor must dismiss its splash before exit.
                code = '''import time, os
from pathlib import Path
from startup_bridge import StartupBridge
bridge=StartupBridge.from_environment()
bridge.report({'graphics':['Loading','Initializing test graphics',None,None]})
time.sleep(.65)
bridge.finish()
time.sleep(.4)
Path(os.environ['NVF_DIAGNOSTIC_SESSION'],'clean_exit').touch()
'''
                observed=[]
                original=splash.close
                def close():
                    if splash.root is not None:
                        observed.append((splash.status.tasks['graphics'][:2], (path/'startup-progress.ready').exists(), (path/'clean_exit').exists()))
                    original()
                with patch.object(splash,'close',side_effect=close):
                    self.assertEqual(launch(path,[sys.executable,'-c',code],splash=splash),0)
                self.assertEqual(observed,[(['Loading','Initializing test graphics'],True,False)])
                self.assertIsNone(splash.root)
            finally:splash.close()

    def test_editor_signals_handoff_after_initialization(self):
        from app import App
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'startup-progress.json'
            with patch.dict(os.environ,{ENV:str(path),'NVF_SOFTWARE':'1'}):
                app=App(Path(d)/'settings.json')
            try:
                app.update()
                self.assertTrue(StartupBridge(path).ready())
                self.assertTrue(app.winfo_ismapped())
                self.assertIsNone(app.loading.window)
                self.assertIn('complete',app.loading.button_text.get())
                self.assertEqual(json.loads(path.read_text())['records'][0],'Skipped')
                self.assertIsNone(app.loading.bridge.path)
            finally:app.destroy()

    def test_supervisor_closes_on_early_child_exit(self):
        from launcher_splash import LauncherSplash
        with tempfile.TemporaryDirectory() as d:
            splash=LauncherSplash()
            try:
                self.assertEqual(launch(Path(d),[sys.executable,'-c','raise SystemExit(4)'],splash=splash),1)
                self.assertIsNone(splash.root)
            finally:splash.close()
