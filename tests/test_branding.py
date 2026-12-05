import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from branding import CURRENT_GAME, SUPPORTED_GAMES, PRODUCT_NAME, LEGACY_PRODUCT_NAME
from preferences import settings_path, update_settings, read_settings

class BrandingTests(unittest.TestCase):
    def test_only_new_vegas_supported_and_settings_preserved(self):
        self.assertEqual(SUPPORTED_GAMES, (CURRENT_GAME,))
        self.assertEqual(CURRENT_GAME.master, 'FalloutNV.esm')
        self.assertEqual(CURRENT_GAME.label, 'Fallout: New Vegas / NVForever')
        with TemporaryDirectory() as folder, patch.dict(os.environ, {'LOCALAPPDATA':folder,'XDG_CONFIG_HOME':folder}):
            old = Path(folder)/'NVFModTool'/'settings.json'
            update_settings(old, data_dir='game', startup_workflow='Home')
            self.assertEqual(settings_path(), old)
            self.assertEqual(read_settings(settings_path())['data_dir'], 'game')

    def test_export_author_and_legacy_adoption(self):
        from test_core import Tests
        from core import World, export
        from mo2_instance import owned_legacy
        f=Tests(); f.setUp(); self.addCleanup(f.tearDown)
        w=World(size=1); p=f.root/(w.edid+'.esm'); export(w,f.m,p)
        raw=p.read_bytes(); self.assertIn(PRODUCT_NAME.encode()+b'\0',raw)
        self.assertTrue(owned_legacy(p,w.edid))
        p.write_bytes(raw.replace(PRODUCT_NAME.encode(), LEGACY_PRODUCT_NAME.encode(),1))
        self.assertTrue(owned_legacy(p,w.edid))
        self.assertFalse(owned_legacy(p,'Wrong'))

    def test_home_and_startup_brand(self):
        from app import App
        from workflows import CHARACTERS, HOME
        with TemporaryDirectory() as folder, patch.dict(os.environ, {'NVF_SOFTWARE':'1'}):
            a=App(Path(folder)/'settings.json')
            try:
                a.update(); self.assertIn(PRODUCT_NAME,a.title())
                labels=[str(x.cget('text')) for x in a.workflows.panel.winfo_children() if x.winfo_class()=='TLabel']
                self.assertTrue(any(CURRENT_GAME.label in x for x in labels))
                a.select_workflow(CHARACTERS);self.assertIn(PRODUCT_NAME,a.title());a.select_workflow(HOME)
                a.loading.show();a.update();self.assertIn(PRODUCT_NAME,a.loading.window.title())
            finally:a.destroy()
