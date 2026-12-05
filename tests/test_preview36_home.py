"""Home workflow organization, action availability and setup disclosure."""
import os, unittest, tempfile, time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from preferences import read_settings, update_settings
from window_size_fixture import set_size
from workflow_wizards import TASKS

class HomePolish(unittest.TestCase):
    def test_actions_and_setup(self):
        from app import App
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'NVF_SOFTWARE':'1'}):
            root=Path(tmp);p=root/'settings.json';a=App(p)
            try:
                set_size(a,'1100x650');a.update();w=a.workflows
                self.assertEqual(set(w.creation_buttons),{t.key for t in TASKS})
                self.assertTrue(a.shell.publish_button.winfo_manager())
                self.assertFalse(w.status_label.winfo_manager());w.status.set('Indexing character records…');self.assertTrue(w.status_label.winfo_manager());w.status.set('');self.assertFalse(w.status_label.winfo_manager())
                for key,b in w.creation_buttons.items():
                    # Commands captured at construction; check route by patching
                    # launch_direct after providing a named project and mock game data.
                    self.assertFalse(b.instate(['disabled']))
                    # All ten actions are visible without scrolling at the minimum test size.
                    a.update()
                    self.assertGreaterEqual(b.winfo_width(),b.winfo_reqwidth(),key)
                    self.assertIs(a.winfo_containing(b.winfo_rootx()+b.winfo_width()//2,b.winfo_rooty()+b.winfo_height()//2),b,key)
                for pos in (0,1):
                    w.home_scroll.canvas.yview_moveto(pos);a.update()
                    for b in (w.home_open_button,a.shell.publish_button):
                        self.assertIs(a.winfo_containing(b.winfo_rootx()+b.winfo_width()//2,b.winfo_rooty()+b.winfo_height()//2),b)
                # Setup warns whenever game or executable is absent; ready state
                # collapses only the details, never the configuration action.
                setup=w.setup;self.assertTrue(setup.detail.winfo_manager())
                exe=root/'engine';exe.touch();master=root/'FalloutNV.esm';master.touch()
                update_settings(p,nvforever_engine=str(exe));old=a.game_master
                try:
                    a.game_master=SimpleNamespace(path=master);setup.refresh();a.update()
                    self.assertTrue(setup.ready);self.assertFalse(setup.detail.winfo_manager());self.assertFalse(setup.button.instate(['disabled']))
                    setup.details_button.invoke();self.assertTrue(setup.detail.winfo_manager())
                    setup.details_button.invoke();self.assertFalse(setup.detail.winfo_manager())
                    exe.unlink();setup.refresh();self.assertFalse(setup.ready);self.assertTrue(setup.detail.winfo_manager())
                finally:a.game_master=old
                # Startup preference is reachable from the existing Settings menu.
                menu=a.shell.menubar
                index=next(i for i in range(menu.index('end')+1) if menu.entrycget(i,'label')=='Settings')
                settings=a.nametowidget(menu.entrycget(index,'menu'))
                i=next(i for i in range(settings.index('end')+1) if settings.type(i)=='checkbutton' and 'startup' in settings.entrycget(i,'label'))
                settings.invoke(i);self.assertFalse(read_settings(p)['remember_workflow'])
                settings.invoke(i);self.assertTrue(read_settings(p)['remember_workflow'])
            finally:a.destroy()
