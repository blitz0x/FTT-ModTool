import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from community_license_ui import DOCUMENTS, NOTICE, LINK, read_document


class LicenseDocuments(unittest.TestCase):
    def test_documents_bundled_and_readable(self):
        for name in DOCUMENTS:
            self.assertGreater(len(read_document(name)), 100)
        terms = read_document('LICENSE.txt')
        for phrase in ('GNU GENERAL PUBLIC LICENSE', 'Version 3, 29 June 2007', 'Conveying Non-Source Forms'):
            self.assertIn(phrase, terms)
        with self.assertRaises(ValueError):
            read_document('../README.md')


class LicenseUI(unittest.TestCase):
    def setUp(self):
        from app import App
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        with patch.dict('os.environ', {'NVF_SOFTWARE': '1'}):
            self.app = App(Path(temp.name)/'settings.json')
        self.addCleanup(self.app.destroy)

    def test_footer_and_menu_open_same_local_document(self):
        a = self.app; a.select_workflow('Home', remember=False)
        for size in ('1100x650','1240x790','1920x1000'):
            a.geometry(size); a.update()
            self.assertTrue(a.license_link.winfo_ismapped())
            self.assertEqual(a.license_link.cget('text'), LINK)
            self.assertGreaterEqual(a.license_link.winfo_width(), a.license_link.winfo_reqwidth())
            self.assertLessEqual(a.license_footer.winfo_rooty()+a.license_footer.winfo_height(), a.winfo_rooty()+a.winfo_height())
        a.select_workflow("World Builder", remember=False); a.update()
        self.assertTrue(a.license_link.winfo_ismapped())
        a.select_workflow("Home", remember=False); a.update()
        self.assertTrue(a.license_link.winfo_ismapped())
        a.license_link.invoke(); a.update()
        win = a.community_license_window
        for name in DOCUMENTS:
            text = win.license_texts[name]
            self.assertEqual(text.get('1.0','end-1c'), read_document(name))
            self.assertEqual(text.cget('state'), 'disabled')
        self.assertIs(a.shell.by_title['License & attribution'].callback(), win)
        win.destroy(); a.update()
        a.license_link.invoke(); a.update()
        self.assertIsNot(a.community_license_window, win)
        a.community_license_window.destroy()

    def test_missing_file_reports_error_without_lockout(self):
        with patch('community_license_ui.read_document', side_effect=OSError('missing')):
            self.app.license_link.invoke(); self.app.update()
        win=self.app.community_license_window
        self.assertIn('missing or unreadable', win.license_texts['LICENSE.txt'].get('1.0','end'))
        win.destroy()
