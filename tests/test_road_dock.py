import unittest
from unittest.mock import patch
from app import App
from core import World
import test_core


class DockTests(unittest.TestCase):
    def setUp(self):
        self.fixture=test_core.Tests();self.fixture.setUp()
        self.a=App(self.fixture.root/'settings.json');a=self.a
        a.game_master=self.fixture.m;a.world=World(size=1,relief=0)
        a.select_workflow('World Builder');a.mode.set('Map');a.sync();a.update()
        a.road_dialog();a.road_click((512,1024));a.road_click((3000,1024));a.update()
    def tearDown(self):
        self.a.destroy();self.fixture.tearDown()
    def test_dock_and_reopen(self):
        a=self.a;d=a.road_window
        self.assertIs(d.master,a.right_tabs);self.assertIs(d.winfo_toplevel(),a)
        self.assertEqual(a.right_tabs.select(),str(d));points=list(a.road_points)
        a.tool.set('Move');a.update();self.assertNotEqual(a.right_tabs.select(),str(d))
        a.right_tabs.select(d);a.update();self.assertEqual(a.tool.get(),'Road');self.assertEqual(a.road_points,points)
        with patch('road_ui.messagebox.askyesno',return_value=False):a.road_cancel()
        self.assertIs(a.road_window,d)
        with patch('road_ui.messagebox.askyesno',return_value=True):a.road_cancel()
        self.assertIsNone(a.road_window);self.assertIsNone(a.road_preview_job)
    def test_all_dock_tabs_accessible(self):
        a=self.a;a.geometry('1100x650');a.update();n=a.right_tabs
        visible=set()
        for x in range(n.winfo_width()):
            try:visible.add(n.index(f'@{x},10'))
            except Exception:pass
        self.assertEqual(visible,set(range(len(n.tabs()))))
    def test_invalid_fields_keep_overlay_and_no_project_edits(self):
        a=self.a;before=list(a.road_points)
        a.road_width.set('1024');a.road_preview();self.assertEqual(a.road_last_dimensions[0],1024)
        for bad in ('','1','nan','inf','-','9000'):
            a.road_width.set(bad);a.redraw()
            self.assertEqual(len([i for i in a.canvas.find_withtag('road_draft') if a.canvas.type(i)=='oval']),2)
            self.assertEqual(a.road_last_dimensions[0],1024);self.assertTrue(a.road_error.get());self.assertFalse(a.road_apply())
        a.road_width.set('768');a.road_grade.set(False);a.road_paint.set(False);a.road_preview()
        self.assertTrue(a.canvas.find_withtag('road_draft'));self.assertFalse(a.road_apply())
        self.assertEqual(a.road_points,before);self.assertEqual(a.world.roads,[]);self.assertFalse(a.undo)
        a.road_grade.set(True);a.road_preview();self.assertFalse(a.road_error.get())
    def test_coordinates_and_commit_history(self):
        a=self.a;a.road_list.selection_set(0);a.road_point_selected();self.assertEqual(a.road_coordinate_vars[0].get(),'512')
        a.road_coordinate_vars[0].set('512.5');a.road_coordinate_vars[1].set('2048');self.assertTrue(a.road_set_coordinates());self.assertEqual(a.road_points[0],(512.5,2048))
        a.road_coordinate_vars[0].set('nan');self.assertFalse(a.road_set_coordinates());self.assertEqual(a.road_points[0],(512.5,2048))
        a.road_insert();self.assertEqual(a.road_list.curselection(),(1,));self.assertEqual(len(a.road_points),3)
        a.road_paint.set(False);a.road_grade.set(True)
        with patch.object(a,'autosave',side_effect=AssertionError('synchronous autosave')),patch.object(a,'snapshot',side_effect=AssertionError('full snapshot')):
            self.assertTrue(a.road_apply());self.assertEqual(len(a.undo),1)
            self.assertEqual(len(a.road_picker['values']),2)
            a.undo_action();self.assertEqual(len(a.road_picker['values']),1)
            a.redo_action();self.assertEqual(len(a.road_picker['values']),2)
    def test_invalid_new_draft_requires_discard_confirmation(self):
        a=self.a;a.road_width.set('')
        with patch('road_ui.messagebox.askyesno',return_value=False) as confirm:
            self.assertFalse(a.road_can_discard());confirm.assert_called_once()

if __name__=='__main__':unittest.main()
