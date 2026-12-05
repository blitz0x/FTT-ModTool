"""Regression tests for detached Workshop save lifecycle."""
import unittest,time,threading
from unittest.mock import patch
from types import SimpleNamespace
import test_project_characters as fixture
from ftt.characters.character_save import detach,state,build,start,commit
from ftt.projects.project_characters import key,capture
from core import World


def wait_save(win, timeout=8):
    end=time.monotonic()+timeout
    while win.save_job is not None and time.monotonic()<end:
        win.update();time.sleep(.01)
    if win.save_job is not None:raise AssertionError('Workshop save did not complete')
    win.update()


class AsyncSaveTests(unittest.TestCase):
    def setUp(self):
        f=fixture.ProjectCharacterTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f
    def test_detached_state_and_bake(self):
        c=self.f.c;c.shape_values={'Waist':-40};d=detach(c);before=state(d)
        c.shape_values['Waist']=90
        self.assertEqual(state(d),before);self.assertIsNot(d.library,c.library)
        result=start(d,False,None).result(5)
        self.assertFalse(result['error'],result['error']);self.assertEqual(result['sliders'],{'Waist':-40.0});self.assertFalse(c.individual_body)
    def test_stale_commit(self):
        c=self.f.c;c.shape_values={'Waist':-40};result=build(detach(c),False,None);k=key(c);w=World(size=1);a=SimpleNamespace(world=w,game_master=self.f.m)
        w.project_characters[k]=dict(result)
        with self.assertRaisesRegex(ValueError,'changed during'):commit(a,w,self.f.m,c.index,'project_characters',k,None,result)
    def test_gui_background_cancel_newer_edit_and_playtest(self):
        from app import App
        from ftt.characters.character_workshop_ui import CharacterWorkshop
        f=self.f
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        self.addCleanup(a.destroy);a.world=World(size=1);a.game_master=f.m
        win=CharacterWorkshop(SimpleNamespace(app=a,index=f.idx,root=f.root),f.c.row,parent=a)
        end=time.monotonic()+8
        while win.model_future and time.monotonic()<end:a.update();time.sleep(.01)
        self.assertIsNone(win.model_future)
        self.assertEqual(win.paint_3d_btn.cget('text'),'Paint face (3D)…')
        self.assertIs(win.paint_3d_btn.master,win.paint_btn.master)
        win.shape_window.vars['Waist'].set(-40);win.shape_window.apply()
        entered=threading.Event();release=threading.Event();main=threading.get_ident()
        def slow(c,shared,baseline):
            if threading.get_ident()==main:raise AssertionError('Bake on UI thread')
            entered.set()
            if not release.wait(5):raise AssertionError('Test release timed out')
            return build(c,shared,baseline)
        with patch('ftt.characters.character_save.build',side_effect=slow),patch.object(a,'playtest_dialog') as dialog:
            self.assertTrue(win.save_playtest());self.assertTrue(entered.wait(2));self.assertIs(a.pending_character_save,win);self.assertFalse(a.character_save_ready());self.assertFalse(a.save());self.assertFalse(a.do_export());self.assertFalse(a.close());self.assertTrue(a.winfo_exists());win.close();self.assertTrue(win.winfo_exists());self.assertNotIn(win.project_key,a.world.project_characters)
            win.shape_window.vars['Waist'].set(65);win.shape_window.apply();a.update();release.set();wait_save(win)
            self.assertEqual(a.world.project_characters[win.project_key]['sliders'],{'Waist':-40.0});self.assertEqual(win.character.shape_values['Waist'],65);self.assertIn('newer edits',win.status.get());dialog.assert_not_called()
        entered.clear();release.clear()
        with patch('ftt.characters.character_save.build',side_effect=slow):
            self.assertTrue(win.save_project());self.assertTrue(entered.wait(2));win.cancel_save();release.set();wait_save(win)
            self.assertEqual(a.world.project_characters[win.project_key]['sliders'],{'Waist':-40.0});self.assertIsNone(a.pending_character_save)
        with patch.object(a,'playtest_dialog') as dialog:
            self.assertTrue(win.save_playtest());dialog.assert_not_called();wait_save(win);dialog.assert_called_once_with()
        self.assertEqual(a.world.project_characters[win.project_key]['sliders'],{'Waist':65.0});a.undo_action();self.assertEqual(a.world.project_characters[win.project_key]['sliders'],{'Waist':-40.0})
        win.shape_window.vars['Waist'].set(80);win.shape_window.apply()
        with patch('ftt.characters.character_save.build',side_effect=ValueError('test worker failure')),patch('ftt.characters.character_workshop_ui.messagebox.showerror') as err:
            self.assertTrue(win.save_project());wait_save(win);err.assert_called_once();self.assertEqual(a.world.project_characters[win.project_key]['sliders'],{'Waist':-40.0})
        with patch('ftt.characters.character_workshop_ui.messagebox.askyesnocancel',return_value=True):
            win.close();self.assertTrue(win.winfo_exists());end=time.monotonic()+8
            while win.winfo_exists() and time.monotonic()<end:a.update();time.sleep(.01)
            self.assertFalse(win.winfo_exists());self.assertEqual(a.world.project_characters[win.project_key]['sliders'],{'Waist':80.0})
