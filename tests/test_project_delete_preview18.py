import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from ftt.projects.project_start import blank_world
from ftt.projects.saved_projects import register, discover, check_deletion, delete_project, metadata, key
from startup_paths import remember_project, recent_projects
from preferences import update_settings
from project_store import write
import test_location_workspace as location_fixture

class DeleteProject(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name);self.prefs=self.root/'settings.json';self.folder=self.root/'Projects';self.folder.mkdir();update_settings(self.prefs,project_saves_folder=str(self.folder));self.path=self.folder/'Example.ftt';blank_world('Example').save(self.path);register(self.prefs,self.path,favorite=True);remember_project(self.prefs,self.path)
    def test_delete_only_selected_save(self):
        other=self.folder/'Other.ftt';blank_world('Other').save(other);remember_project(self.prefs,other);export=self.folder/'Example.esp';export.write_bytes(b'plugin');backup=self.folder/'Example backup.ftt';blank_world('Backup').save(backup)
        self.assertTrue(delete_project(self.prefs,self.path,expected=check_deletion(self.prefs,self.path),active=other));self.assertFalse(self.path.exists());self.assertTrue(other.exists());self.assertTrue(backup.exists());self.assertEqual(export.read_bytes(),b'plugin');self.assertNotIn(key(self.path),metadata(self.prefs));self.assertEqual(recent_projects(self.prefs),[other]);self.assertNotIn(self.path,[r['path'] for r in discover(self.prefs)])
    def test_missing_and_reappearing(self):
        self.path.unlink();self.assertIsNone(check_deletion(self.prefs,self.path));blank_world('New').save(self.path)
        with self.assertRaisesRegex(OSError,'changed'):delete_project(self.prefs,self.path,expected=None)
        self.assertTrue(self.path.exists());self.path.unlink();self.assertFalse(delete_project(self.prefs,self.path,expected=None));self.assertNotIn(key(self.path),metadata(self.prefs));self.assertEqual(recent_projects(self.prefs),[])
    def test_active_and_changed(self):
        expected=check_deletion(self.prefs,self.path)
        with self.assertRaisesRegex(ValueError,'another project'):delete_project(self.prefs,self.path,expected=expected,active=self.path)
        blank_world('Changed').save(self.path)
        with self.assertRaisesRegex(OSError,'changed'):delete_project(self.prefs,self.path,expected=expected)
        self.assertTrue(self.path.exists())
    def test_recovery_and_journal_protected(self):
        recovery=self.root/'session.ftt';write(recovery,{'world':blank_world('Example').__dict__,'version':1},'session')
        with self.assertRaisesRegex(ValueError,'recovery'):check_deletion(self.prefs,recovery)
        moved=self.folder/'Other recovery.ftt';recovery.rename(moved)
        with self.assertRaisesRegex(ValueError,'recovery'):delete_project(self.prefs,moved,expected=check_deletion(self.prefs,moved))
        self.assertTrue(moved.exists());journal=Path(str(self.path)+'-journal');journal.touch()
        with self.assertRaisesRegex(ValueError,'journal'):check_deletion(self.prefs,self.path)
    def test_failed_unlink_preserves_library(self):
        expected=check_deletion(self.prefs,self.path)
        with patch('pathlib.Path.unlink',side_effect=PermissionError('denied')):
            with self.assertRaises(PermissionError):delete_project(self.prefs,self.path,expected=expected)
        self.assertTrue(self.path.exists());self.assertIn(key(self.path),metadata(self.prefs));self.assertIn(self.path,recent_projects(self.prefs))

class DeleteUI(unittest.TestCase):
    setUp=location_fixture.IntegratedLocations.setUp
    def test_cancel_delete_active_and_loaded_source(self):
        from ftt.projects.saved_projects_ui import open_library
        a=self.a;prefs=a.preferences_path;source=prefs.parent/'Source.ftt';a.world.save(source);register(prefs,source);remember_project(prefs,source);a.project=prefs.parent/'Receiving.ftt';a.world=blank_world('Receiving');a.world.save(a.project);a.sync();a.update();win=open_library(a);a.update()
        def select(p):
            win.tree.selection_set(next(i for i,r in win.rows.items() if r['path']==p));win.select_project()
        select(a.project);self.assertTrue(win.delete_btn.instate(['disabled']));select(source);self.assertFalse(win.delete_btn.instate(['disabled']));win.load_contents();self.assertIsNotNone(win.source)
        with patch('ftt.projects.saved_projects_ui.messagebox.askyesno',return_value=False):win.delete_selected()
        self.assertTrue(source.exists());self.assertIsNotNone(win.source)
        with patch('ftt.projects.saved_projects_ui.messagebox.askyesno',return_value=True) as ask,patch('ftt.projects.saved_projects_ui.messagebox.showerror',side_effect=AssertionError):win.delete_selected()
        self.assertIn('Permanently delete',ask.call_args.args[1]);self.assertFalse(source.exists());self.assertIsNone(win.source);self.assertFalse(win.content_rows);self.assertTrue(a.project.exists());self.assertNotIn(source,recent_projects(prefs));self.assertFalse(self.errors);win.destroy()
