import unittest, tempfile
from pathlib import Path
from unittest.mock import patch
from app import App
from core import World

class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.app=App(Path(self.temp.name)/'settings.json');self.addCleanup(self.app.destroy)
        self.app.world=World(size=1,relief=0);self.app.select_workflow('World Builder');self.app.mode.set('Map');self.app.sync();self.app.update()
    def test_stroke_undo_redo(self):
        a=self.app;before=a.history_state();a.tool.set('Raise');a.snapshot('Raise terrain');a.stroke=True
        a.sculpt((1000,1000));a.sculpt((1100,1100));a.end_stroke();after=a.history_state()
        self.assertNotEqual(before,after);self.assertEqual(len(a.undo),1);self.assertFalse(a.undo_button.instate(['disabled']))
        a.undo_button.invoke();self.assertEqual(a.history_state(),before);self.assertTrue(a.undo_button.instate(['disabled']))
        a.redo_button.invoke();self.assertEqual(a.history_state(),after);self.assertTrue(a.redo_button.instate(['disabled']))
    def test_noop_and_branch(self):
        a=self.app;a.snapshot('texture');a.world.texture=1;a.finish_edit();a.undo_action()
        a.snapshot('nothing');a.finish_edit();self.assertEqual(len(a.redo),1);self.assertEqual(len(a.undo),0)
        a.snapshot('other texture');a.world.texture=2;a.finish_edit();self.assertEqual(len(a.redo),0)
    def test_keyboard_and_entry_guard(self):
        a=self.app;a.snapshot();a.world.texture=1;a.finish_edit();a.canvas.focus_force();a.update()
        a.canvas.event_generate('<Control-z>');a.update();self.assertEqual(a.world.texture,0)
        a.canvas.event_generate('<Control-y>');a.update();self.assertEqual(a.world.texture,1)
        a.canvas.event_generate('<Control-z>');a.update();a.canvas.event_generate('<Control-Shift-Z>');a.update();self.assertEqual(a.world.texture,1)
        def descendants(w):
            for c in w.winfo_children():
                yield c
                yield from descendants(c)
        e=next(w for w in descendants(a) if w.winfo_class()=='TEntry' and w.winfo_ismapped());e.focus_force();a.update();self.assertEqual(a.focus_get(),e)
        e.event_generate('<Control-z>');a.update();self.assertEqual(a.world.texture,1)
    def test_limit_and_project_reset(self):
        a=self.app
        for i in range(55):
            a.snapshot();a.world.texture=i+1;a.finish_edit()
        self.assertEqual(len(a.undo),50);a.undo_action();self.assertEqual(a.world.texture,54)
        with patch.object(a,'confirm',return_value=True):self.assertTrue(a.new_named_project('New',Path(self.temp.name)))
        self.assertFalse(a.undo);self.assertFalse(a.redo);self.assertTrue(a.undo_button.instate(['disabled']))
    def test_camera_and_autosave(self):
        a=self.app;a.mode.set('3D terrain');a.view.camera.zoom=3;a.view.camera.x=1200
        a.snapshot();a.world.texture=1;a.finish_edit();a.undo_action();self.assertEqual(a.view.camera.zoom,3);self.assertEqual(a.view.camera.x,1200)
        self.assertTrue(a.autosave());import json
        self.assertEqual(__import__('session').load_session(a.session_path)['world']['texture'],0)
