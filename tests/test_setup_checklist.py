import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from setup_checklist import game_step, manager_step, project_step

class SetupStateTests(unittest.TestCase):
    def test_game_and_project_readiness(self):
        with TemporaryDirectory() as d:
            app=SimpleNamespace(master_loading=False,game_master=None,project=None)
            self.assertEqual(game_step(app).state,'Needed');self.assertEqual(project_step(app).state,'Needed')
            app.master_loading=True;self.assertEqual(game_step(app).state,'Loading')
            master=Path(d)/'FalloutNV.esm';master.touch();app.master_loading=False;app.game_master=SimpleNamespace(path=master)
            self.assertEqual(game_step(app).state,'Ready');master.unlink();self.assertEqual(game_step(app).state,'Needed')
            app.project=Path(d)/'example.nvfw.json';app.project.touch();self.assertEqual(project_step(app).state,'Ready');app.project.unlink();self.assertEqual(project_step(app).state,'Needed')
    def test_manager_optional_and_real_profile(self):
        self.assertEqual(manager_step({},'win32').state,'Optional')
        self.assertEqual(manager_step({},'linux').state,'Optional')
        with TemporaryDirectory() as d:
            root=Path(d);exe=root/'ModOrganizer.exe';exe.touch();(root/'mods').mkdir();profile=root/'profiles'/'Default';profile.mkdir(parents=True)
            (profile/'modlist.txt').write_text('');(profile/'plugins.txt').write_text('FalloutNV.esm\n')
            ini=root/'ModOrganizer.ini';ini.write_text('[General]\nselected_profile=Default\n')
            prefs={'mo2':{'executable':str(exe),'title':'NVForever'}}
            self.assertEqual(manager_step(prefs,'win32').state,'Review')
            with ini.open('a') as f:f.write('\n[customExecutables]\nsize=1\n1\\title=NVForever\n1\\binary=C:/Games/NVForever.exe\n')
            before=ini.read_bytes();self.assertEqual(manager_step(prefs,'win32').state,'Ready');self.assertEqual(ini.read_bytes(),before)
            exe.unlink();self.assertEqual(manager_step(prefs,'win32').state,'Review')
    def test_home_setup_refresh_navigation_and_fixed_column(self):
        from app import App
        from workflows import HOME, CHARACTERS
        from setup_checklist import ScrollColumn
        with TemporaryDirectory() as d:
            with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(Path(d)/'settings.json')
            try:
                a.geometry('1100x650');a.update();s=a.workflows.setup
                self.assertIsNotNone(s);self.assertEqual(s.summary.cget('text'),'Setup needed')
                a.master_loading=True;s.refresh();self.assertTrue(s.button.instate(['disabled']))
                a.master_loading=False;s.refresh();self.assertFalse(s.button.instate(['disabled']))
                a.project=Path(d)/'example.nvfw.json';a.project.touch();s.refresh();self.assertEqual(s.summary.cget('text'),'Setup needed')
                right=s.master;self.assertIs(right,a.workflows.home_right);self.assertNotIsInstance(right,ScrollColumn)
                for size in ('1100x650','1100x850','1100x950','1920x1000','1100x650'):
                    a.geometry(size);a.update()
                    for button in [*a.workflows.home_actions.winfo_children(),s.button]:
                        self.assertTrue(button.winfo_ismapped())
                        self.assertGreaterEqual(button.winfo_height(),button.winfo_reqheight())
                        self.assertLessEqual(button.winfo_rooty()+button.winfo_height(),right.winfo_rooty()+right.winfo_height()+2)
                        self.assertIs(a.winfo_containing(button.winfo_rootx()+button.winfo_width()//2,button.winfo_rooty()+button.winfo_height()//2),button)
                    self.assertEqual(a.workflows.home_actions_heading.winfo_rooty(),a.workflows.home_explorer.winfo_rooty())
                    self.assertGreaterEqual(s.winfo_rooty()-(a.workflows.home_actions.winfo_rooty()+a.workflows.home_actions.winfo_height()),6)
                    explorer=a.workflows.home_explorer
                    for tab in explorer.pages:
                        explorer.select_tab(tab);a.update()
                        page=explorer.pages[tab]
                        self.assertEqual(a.workflows.home_actions.winfo_rooty(),page.winfo_rooty()-page.winfo_x(),(size,tab))
                    if not right.compact:
                        self.assertTrue(s.detail.winfo_ismapped())
                        self.assertGreaterEqual(s.detail.winfo_height(),s.detail.winfo_reqheight())
                a.project=None;a.select_workflow(CHARACTERS);a.update();self.assertIsNone(a.workflows.setup)
                a.select_workflow(HOME);a.update();self.assertIsNotNone(a.workflows.setup)
            finally:a.destroy()
