import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from startup_paths import game_data_folder, recent_projects, remember_project, detected_game_folders
from instance_guard import session_lock
from preferences import update_settings
from setup_checklist import game_step

class OnboardingTests(unittest.TestCase):
    def test_game_root_and_data_detection(self):
        with TemporaryDirectory() as d:
            root=Path(d);data=root/'Data';data.mkdir();(data/'FalloutNV.esm').touch()
            self.assertEqual(game_data_folder(root),data.resolve())
            self.assertEqual(game_data_folder(data),data.resolve())
            self.assertIsNone(game_data_folder(root/'missing'))
            with patch('startup_paths.sys.platform','win32'),patch('startup_paths.windows_candidates',return_value=[root,data,root/'missing']):
                self.assertEqual(list(detected_game_folders()),[data.resolve()])
    def test_recent_order_limit_and_invalid_preferences(self):
        with TemporaryDirectory() as d:
            root=Path(d);settings=root/'settings.json';update_settings(settings,recent_projects=['',None,'\x00',123])
            self.assertEqual(recent_projects(settings),[])
            paths=[root/f'{i}.ftt' for i in range(10)]
            for p in paths:remember_project(settings,p)
            self.assertEqual(recent_projects(settings),paths[:1:-1])
            remember_project(settings,paths[4]);self.assertEqual(recent_projects(settings)[0],paths[4]);self.assertEqual(len(recent_projects(settings)),8)
    def test_lock_rejects_second_process_and_releases(self):
        with TemporaryDirectory() as d:
            lock=Path(d)/'editor.lock'
            code='from instance_guard import session_lock,AlreadyRunning\nimport sys\ntry:\n with session_lock(sys.argv[1]): pass\nexcept AlreadyRunning: sys.exit(3)'
            with session_lock(lock):self.assertEqual(subprocess.run([sys.executable,'-c',code,str(lock)]).returncode,3)
            self.assertEqual(subprocess.run([sys.executable,'-c',code,str(lock)]).returncode,0)
    def test_missing_dlc_is_review_not_disconnected(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'FalloutNV.esm';p.touch()
            state=game_step(SimpleNamespace(master_loading=False,game_master=SimpleNamespace(path=p,loaded_masters=['FalloutNV.esm'])))
            self.assertEqual(state.state,'Review');self.assertIn('DeadMoney.esm',state.detail)
    def test_recent_menu_and_recovery_keep_existing_home(self):
        from app import App
        from core import World
        with TemporaryDirectory() as d,patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            root=Path(d);settings=root/'settings.json';target=root/'Target.ftt';World(name='Target',size=1).save(target)
            missing=root/'Missing.ftt';remember_project(settings,missing);remember_project(settings,target)
            a=App(settings)
            try:
                a.geometry('1100x650');a.update();w=a.workflows;e=w.home_explorer
                self.assertEqual(w.home_open_button.cget('text'),'Project library…')
                self.assertEqual([e.tabs.tab(t,'text') for t in e.tabs.tabs()],['Contents','Globals','NPCs & Quests','Records (0)'])
                library=w.open_project_library();a.update()
                self.assertTrue(library.winfo_ismapped());mid=next(i for i,r in library.rows.items() if r['path']==missing);tid=next(i for i,r in library.rows.items() if r['path']==target)
                library.tree.selection_set(mid);library.select_project();self.assertTrue(library.open_btn.instate(['disabled']))
                library.tree.selection_set(tid);library.select_project();self.assertFalse(library.open_btn.instate(['disabled']))
                with patch.object(a,'confirm',return_value=False):library.open_selected()
                self.assertIsNone(a.project)
                tid=next(i for i,r in library.rows.items() if r['path']==target);library.tree.selection_set(tid);library.select_project()
                with patch.object(a,'confirm',return_value=True):library.open_selected()
                library.destroy();self.assertEqual(a.project,target);self.assertEqual(a.world.name,'Target');self.assertIs(w.home_explorer,e)
                self.assertTrue(a.autosave())
            finally:a.destroy()
            target.unlink()
            b=App(settings)
            try:
                b.update();b.workflows.refresh();self.assertIn('project file is missing',b.startup_recovery_note);self.assertIn('Target',b.world.name);self.assertTrue(b.workflows.recovery_notice.winfo_manager())
            finally:b.destroy()
