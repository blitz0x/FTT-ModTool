import os, unittest, tempfile
from pathlib import Path
from unittest.mock import patch
from nvforever_install import launch_regular
from nvforever_playtest import test_home as isolated_home

class LauncherCleanup(unittest.TestCase):
    def test_normal_launch_keeps_profile_files_and_clears_diagnostics(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);exe=root/'launcher.exe';exe.touch();home=root/'normal';home.mkdir()
            (home/'modlist.txt').write_text('+Other\n-Disabled\n');(home/'plugins.txt').write_text('*FalloutNV.esm\n*Other.esp\n');(home/'save.ess').write_bytes(b'keep')
            before={p.name:p.read_bytes() for p in home.iterdir()}
            with patch.dict(os.environ,{'NVFOREVER_DATA':'bad','NVF_PBR_VIEW':'roughness','NVFOREVER_HOME':str(root/'wrong')}),patch('nvforever_install.idle') as idle,patch('nvforever_install.subprocess.Popen') as spawn:
                self.assertIs(launch_regular(str(exe),home),spawn.return_value)
                idle.assert_called_once();args=spawn.call_args
                self.assertEqual(args.args[0],[str(exe.resolve())]);self.assertEqual(args.kwargs['env']['NVFOREVER_HOME'],str(home.resolve()));self.assertNotIn('NVFOREVER_DATA',args.kwargs['env']);self.assertNotIn('NVF_PBR_VIEW',args.kwargs['env']);self.assertFalse(args.kwargs['shell'])
            self.assertEqual(before,{p.name:p.read_bytes() for p in home.iterdir()})
    def test_normal_launch_rejects_isolated_home_and_missing_exe(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);exe=root/'launcher';exe.touch();home=isolated_home(root/'settings.json',root/'test.ftt')
            with patch('nvforever_install.subprocess.Popen') as spawn:
                with self.assertRaisesRegex(ValueError,'isolated test home'):launch_regular(exe,home)
                with self.assertRaisesRegex(ValueError,'not configured'):launch_regular('',root/'normal')
                spawn.assert_not_called()
    def test_clean_ui_and_open_normal_without_project(self):
        from app import App
        from nvforever_playtest_ui import open_playtest,open_diagnostics
        from preferences import update_settings
        from tkinter import ttk
        def widgets(w):
            yield w
            for c in w.winfo_children():yield from widgets(c)
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{'NVF_SOFTWARE':'1','NVFOREVER_HOME':str(Path(tmp)/'regular')}):
            root=Path(tmp);exe=root/'launcher.exe';exe.touch();prefs=root/'settings.json';update_settings(prefs,nvforever_launcher=str(exe))
            a=App(prefs)
            try:
                d=open_playtest(a);d.update();d.geometry('680x470');d.update()
                def buttons(window):return {w.cget('text'):w for w in widgets(window) if isinstance(w,ttk.Button)}
                b=buttons(d);self.assertIn('Open normal launcher',b);self.assertIn('Build & open test launcher',b);self.assertIn('Profile details…',b)
                self.assertNotIn('Inspect last build',b);self.assertNotIn('Validate last build',b);self.assertFalse(any(isinstance(w,ttk.Entry) for w in widgets(d)))
                with patch('nvforever_install.launch_regular') as launch,patch('nvforever_playtest_ui.run_job',side_effect=lambda owner,app,label,fn:fn(None)),patch.object(a,'save') as save,patch.object(a,'publish_ready') as ready:
                    # reopen after patch so closure captures patched launcher
                    d.destroy();d=open_playtest(a);buttons(d)['Open normal launcher'].invoke();launch.assert_called_once();save.assert_not_called();ready.assert_not_called();self.assertIsNone(a.project)
                a.native_playtest_process=None
                diag=open_diagnostics(a);diag.update();self.assertIn('Validate last build',buttons(diag));self.assertIn('Inspect last build',buttons(diag));self.assertNotIn('Open normal launcher',buttons(diag))
            finally:a.destroy()
