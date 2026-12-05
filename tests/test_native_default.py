import os, json, shutil, unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from nvforever_playtest import DirectPlaytest, test_home
from storage_stats import collect
from outfit_playtest import NativePublished, published_connection, inspect_published
from preferences import update_settings

class NativeDefaultTests(unittest.TestCase):
    def test_home_and_settings(self):
        from app import App
        with TemporaryDirectory() as d, patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            p=Path(d)/'settings.json';update_settings(p,mo2={'executable':'missing.exe'})
            with patch('setup_checklist.manager_step',side_effect=AssertionError('MO2 setup probed')):
                a=App(p)
                try:
                    a.geometry('1100x650');a.update()
                    self.assertEqual(a.workflows.setup.cget('text'),'Game & NVForever setup')
                    self.assertEqual(a.shell.by_title['MO2 compatibility…'].group,'Settings')
                    window=a.playtest_dialog();a.update()
                    def labels(w):
                        for c in w.winfo_children():
                            if 'text' in c.keys():yield str(c.cget('text'))
                            yield from labels(c)
                    self.assertFalse(any('MO2' in x for x in labels(window)))
                finally:a.destroy()
    def test_native_storage_only(self):
        from core import World
        with TemporaryDirectory() as d:
            root=Path(d);prefs=root/'settings.json';project=root/'Demo.ftt';World(size=1).save(project)
            legacy=root/'legacy';legacy.mkdir();update_settings(prefs,mo2={'mods':str(legacy)})
            home=test_home(prefs,project);folder=home/'mods'/'FTT Dev - Demo';folder.mkdir(parents=True)
            (folder/'Demo.esm').write_bytes(b'1234');(folder/'textures').mkdir();(folder/'textures'/'tex.dds').write_bytes(b'123')
            (folder/'.nvfmt-owner.json').write_text(json.dumps({'world':'Demo','plugin':'Demo.esm','assets':{'textures/tex.dds':'a'*64},'scope':'full'}))
            self.assertEqual(collect(project,None,prefs,'Demo',None)[1][1],(7,'full'))
            self.assertEqual(collect(None,None,prefs,'Demo',None)[1],(None,None))
    def test_native_outfit_and_legacy_opt_in(self):
        from test_outfit_playtest import PlaytestTests
        from core import Master
        f=PlaytestTests();f.setUp();self.addCleanup(f.doCleanups)
        root=f.f.f.root;data=root/'game'/'Data';data.mkdir(parents=True);shutil.copy2(f.f.path,data/'FalloutNV.esm')
        p=root/'settings.json';project=root/'Demo.ftt';f.w.save(project)
        app=SimpleNamespace(project=project,preferences_path=p)
        update_settings(p,mo2={'executable':f.conn.executable,'mods':f.conn.mods,'profile':f.conn.profile})
        with self.assertRaisesRegex(ValueError,'Publish'):published_connection(app)
        self.assertEqual(published_connection(app,True).profile,f.conn.profile)
        home=test_home(p,project);backend=DirectPlaytest(home,data,'','')
        backend.publish(f.w,Master(data/'FalloutNV.esm'))
        connection=published_connection(app);self.assertIsInstance(connection,NativePublished)
        report=inspect_published(f.w,connection,f.identity);self.assertTrue(report['enabled']);self.assertEqual(report['prefix'],'01');self.assertTrue(report['outfits'])
        self.assertTrue(Path(report['folder']).is_relative_to(home))
        (home/'loadorder.txt').unlink();self.assertIsNone(inspect_published(f.w,connection,f.identity)['prefix'])
