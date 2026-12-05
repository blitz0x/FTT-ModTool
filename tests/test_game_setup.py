import os, unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from game_setup_ui import configured_paths, find_related_tools, validate_paths, open_setup
from preferences import update_settings, read_settings

class SetupTests(unittest.TestCase):
    def test_paths_and_discovery(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);game=root/'Game'/'Data';game.mkdir(parents=True)
            suffix='.exe' if os.name=='nt' else ''
            launcher=root/('nvforever-launcher'+suffix);engine=root/('nvforever'+suffix);cli=root/('fnvtool'+suffix)
            for file in (launcher,engine,cli):file.touch()
            p=find_related_tools({'nvforever_launcher':str(launcher)})
            self.assertEqual(p['nvforever_engine'],str(engine));self.assertEqual(p['nvforever_cli'],str(cli))
            self.assertEqual(validate_paths(p,game),p)
            with self.assertRaisesRegex(ValueError,'distinct'):validate_paths(dict(p,nvforever_engine=str(launcher)),game)
            with self.assertRaisesRegex(ValueError,'existing'):validate_paths(dict(p,nvforever_engine=str(root/'missing')),game)
            in_game=game.parent/'nvforever';in_game.touch()
            with self.assertRaisesRegex(ValueError,'outside'):validate_paths(dict(p,nvforever_engine=str(in_game)),game)
    def test_shared_setup_cancel_and_apply(self):
        from app import App
        from nvforever_console import open_console
        from nvforever_playtest_ui import open_playtest
        with TemporaryDirectory() as tmp,patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            root=Path(tmp);prefs=root/'settings.json';exe=root/'engine';exe.touch();launcher=root/'launcher';launcher.touch();cli=root/'cli';cli.touch()
            update_settings(prefs,nvforever_engine=str(exe),recent_projects=['keep'])
            a=App(prefs)
            try:
                a.geometry('1100x650');a.update();console=open_console(a);playtest=open_playtest(a);d=open_setup(a);a.update()
                self.assertTrue(d.apply_button.winfo_ismapped());self.assertGreaterEqual(d.apply_button.winfo_height(),d.apply_button.winfo_reqheight());self.assertIs(d,open_setup(a));self.assertEqual(d.path_vars['nvforever_engine'].get(),str(exe))
                d.path_vars['nvforever_launcher'].set(str(launcher));d.destroy();self.assertEqual(configured_paths(prefs)['nvforever_launcher'],'')
                d=open_setup(a);d.path_vars['nvforever_launcher'].set(str(launcher));d.path_vars['nvforever_cli'].set(str(cli));d.path_vars['nvforever_engine'].set(str(root/'missing'));self.assertFalse(d.apply());self.assertEqual(configured_paths(prefs)['nvforever_launcher'],'')
                d.path_vars['nvforever_engine'].set(str(exe));self.assertTrue(d.apply());self.assertEqual(console.cli.get(),str(cli));self.assertEqual(read_settings(prefs)['recent_projects'],['keep']);self.assertEqual(configured_paths(prefs)['nvforever_launcher'],str(launcher))
                self.assertTrue(playtest.winfo_exists());self.assertEqual(a.workflows.setup.cget('text'),'Game & NVForever setup')
                d=open_setup(a);game=root/'Fallout'/'Data';game.mkdir(parents=True);(game/'FalloutNV.esm').touch();d.data_var.set(str(game.parent))
                with patch.object(a,'start_master_load') as load:
                    self.assertFalse(d.apply());load.assert_called_once_with(str(game));self.assertTrue(d.winfo_exists())
                d.destroy()
            finally:a.destroy()

    def test_game_folder_applied_after_successful_index(self):
        from app import App
        import test_core, shutil, time
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        game=f.root/'game'/'Data';game.mkdir(parents=True);shutil.copy2(f.m.path,game/'FalloutNV.esm')
        prefs=f.root/'setup-settings.json'
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            a=App(prefs)
            try:
                d=open_setup(a);d.data_var.set(str(game.parent));self.assertTrue(d.apply())
                end=time.monotonic()+8
                while a.master_loading and time.monotonic()<end:a.update();time.sleep(.02)
                self.assertFalse(a.master_loading);self.assertIsNotNone(a.game_master);self.assertEqual(Path(read_settings(prefs)['data_dir']),game)
                a.workflows.setup.refresh();self.assertIn('Connected',a.workflows.setup.detail.cget('text'))
            finally:a.destroy()
