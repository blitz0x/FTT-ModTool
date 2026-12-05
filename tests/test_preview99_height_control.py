import unittest
from tkinter import ttk
import test_world_toolbar
from test_world_toolbar import descendants

class HeightControl(unittest.TestCase):
    setUp=test_world_toolbar.WorldToolbarTests.setUp
    def control(self):
        a=self.app
        return next(w for w in descendants(a.focus_view.brush) if isinstance(w,ttk.Combobox) and str(w.cget('textvariable'))==str(a.height_view))
    def change(self,value):
        a=self.app;combo=self.control();combo.set(value);combo.event_generate('<<ComboboxSelected>>');a.update()
    def test_label_and_reset(self):
        a=self.app;drawer=a.focus_view.brush.terrain_drawer
        self.assertEqual(a.height_view.get(),'1×');self.assertEqual(a.view.camera.exaggeration,1)
        drawer.button.invoke();a.update();combo=self.control()
        self.assertTrue(any(isinstance(w,ttk.Label) and w.cget('text')=='Height exaggeration' and w.winfo_ismapped() for w in combo.master.winfo_children()))
        heights=[list(row) for row in a.world.heights];history=len(a.undo)
        for value in ('2×','4×'):
            self.change(value);self.assertEqual(a.view.camera.exaggeration,int(value[0]))
            drawer.button.invoke();a.update();self.assertFalse(drawer.opened);self.assertEqual(a.height_view.get(),'1×');self.assertEqual(a.view.camera.exaggeration,1)
            drawer.button.invoke();a.update();self.assertEqual(combo.get(),'1×')
        self.assertEqual(a.world.heights,heights);self.assertEqual(len(a.undo),history)
    def test_close_during_stroke_is_blocked(self):
        a=self.app;drawer=a.focus_view.brush.terrain_drawer;a.tool.set('Raise');a.update();self.change('4×')
        a.stroke=True
        try:
            self.assertFalse(drawer.set_open(False));self.assertTrue(drawer.opened);self.assertEqual(a.view.camera.exaggeration,4)
        finally:a.stroke=False
        self.assertTrue(drawer.set_open(False));a.update();self.assertEqual(a.tool.get(),'Select');self.assertEqual(a.view.camera.exaggeration,1)
    def test_hidden_saved_multiplier_is_normalized(self):
        a=self.app;drawer=a.focus_view.brush.terrain_drawer
        self.assertFalse(drawer.opened);a.view.camera.exaggeration=4;a.sync_height_view();self.assertEqual(a.view.camera.exaggeration,1);self.assertEqual(a.height_view.get(),'1×')
        drawer.set_open(True);a.view.camera.exaggeration=2;a.sync_height_view();self.assertEqual(a.height_view.get(),'2×')
        a.view.camera.exaggeration=3;a.sync_height_view();self.assertEqual(a.height_view.get(),'1×');self.assertEqual(a.view.camera.exaggeration,1)

if __name__=='__main__':unittest.main()
