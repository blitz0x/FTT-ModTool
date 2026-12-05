import unittest
from unittest.mock import patch
from tkinter import ttk
from copy import deepcopy
from core import World
from interiors import new_cell
import test_core


def children(widget):
    for child in widget.winfo_children():
        yield child
        yield from children(child)


class NavigationPolish(unittest.TestCase):
    def setUp(self):
        from app import App
        self.fx=test_core.Tests();self.fx.setUp();self.addCleanup(self.fx.tearDown)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):self.app=App(self.fx.root/'settings.json')
        self.addCleanup(self.app.destroy);self.app.game_master=self.fx.m;self.app.world=World(size=1,relief=0);self.app.sync()

    def verify_layout(self,win,geometry,primary):
        win.geometry(geometry);self.app.update();self.app.update_idletasks()
        self.assertEqual(win.controls.tab(win.controls.select(),'text'),'Build')
        build=win.controls.build;advanced=win.controls.advanced
        button=next(w for w in children(build) if isinstance(w,ttk.Button) and w.cget('text')==primary)
        self.assertTrue(button.winfo_ismapped());self.assertEqual(button.cget('style'),'Accent.TButton')
        self.assertGreater(win.canvas.winfo_width(),300);self.assertGreater(win.canvas.winfo_height(),100)
        self.assertFalse(any(w.winfo_viewable() for w in advanced.winfo_children()))
        self.assertTrue(any(isinstance(w,ttk.Checkbutton) and 'NAVI' in w.cget('text') for w in children(advanced)))
        for name in ('Settings','Advanced','Build'):
            before=deepcopy(self.app.world.navigation);win.controls.select(win.controls.panels[name]);self.app.update();self.assertEqual(self.app.world.navigation,before)
            self.assertEqual(win.controls.tab(win.controls.select(),'text'),name)
        self.assertTrue(button.winfo_ismapped())

    def test_exterior_tabs_and_cancel_clear(self):
        from ftt.navigation.navigation_ui import NavigationEditor
        self.app.world.navigation={'cells':{'0,0':[1]*256}}
        win=NavigationEditor(self.app);self.verify_layout(win,'850x670','Generate travel coverage')
        before=deepcopy(self.app.world.navigation)
        with patch('ftt.navigation.navigation_ui.messagebox.askyesno',return_value=False):win.clear()
        self.assertEqual(self.app.world.navigation,before)
        with patch('ftt.navigation.navigation_ui.messagebox.askyesno',return_value=True):win.clear()
        self.assertFalse(win.cells());win.history(False);self.assertEqual(self.app.world.navigation,before);win.close()

    def test_interior_tabs_and_empty_draft_guidance(self):
        from ftt.navigation.interior_navigation_ui import InteriorNavigationEditor
        cell=new_cell(self.app.world,'Room');self.app.world.interiors.append(cell)
        win=InteriorNavigationEditor(self.app,cell['slot']);self.verify_layout(win,'820x540','Generate interior')
        win.inspect();self.assertIn('Generate interior',win.status.get());win.repair_floors();self.assertIn('Generate interior',win.status.get())
        self.assertNotIn('navigation',cell);win.close()
