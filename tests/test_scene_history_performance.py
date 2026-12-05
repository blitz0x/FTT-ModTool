import unittest, threading
from types import SimpleNamespace as E
from unittest.mock import patch
import test_location_workspace
from core import World
from app import SceneHistory
from multiworld import add, switch, worlds

class SceneHistoryPerformance(unittest.TestCase):
    setUp=test_location_workspace.IntegratedLocations.setUp
    def test_standard_move_no_whole_project_snapshot(self):
        a=self.a;a.select_workflow('World Builder');a.mode.set('Map');a.selected=0;a.tool.set('Move');a.update()
        a.world.shared_bodies['female']={'assets':{'mesh':'a'*32_000_000}}
        with patch.object(a,'history_state',side_effect=AssertionError('Whole-project serialization')),patch('app.encode',side_effect=AssertionError('JSON encoding')),patch('zlib.compress',side_effect=AssertionError('Compression')):
            with patch.object(a,'coords',return_value=(1000,1000)),patch.object(a,'hit_object',return_value=0):
                a.click(E(x=100,y=100,state=0))
            self.assertTrue(a.stroke);self.assertIsInstance(a.history_pending[1],SceneHistory)
            a.move_selected((1500,1500));a.end_stroke();self.assertEqual(len(a.undo),1)
            a.undo_action();self.assertEqual(a.world.objects[0]['x'],1000)
            a.redo_action();self.assertNotEqual(a.world.objects[0]['x'],1000)
        self.assertEqual(len(a.world.shared_bodies['female']['assets']['mesh']),32_000_000)
        self.assertFalse(self.errors)
    def test_preview_release_does_not_validate_or_compress_unrelated_assets(self):
        a=self.a;a.select_workflow('World Builder');a.use_gl.set(True);a.initialize_renderer()
        if not a.renderer:self.skipTest(a.renderer_error)
        p=a.open_game_preview();a.update()
        p.selected=0;o=dict(p.obj());p.drag=(0,0,o,'Move','X');p.candidate=dict(o,x=1400)
        with patch.object(a,'history_state',side_effect=AssertionError('Whole-project serialization')),patch.object(World,'validate',side_effect=AssertionError('Full-project validation')),patch('zlib.compress',side_effect=AssertionError('Compression')):
            p.transform_end();self.assertEqual(a.world.objects[0]['x'],1400);self.assertIsInstance(a.undo[-1][1],SceneHistory)
            a.undo_action();self.assertEqual(a.world.objects[0]['x'],1000);a.redo_action();self.assertEqual(a.world.objects[0]['x'],1400)
        p.close();self.assertFalse(self.errors)
    def test_background_autosave_detached_and_coalesced(self):
        a=self.a;a.project=a.preferences_path.with_name('test.nvfw.json');self.assertTrue(a.autosave());a.after_cancel(a.auto_timer);a.auto_timer=None
        a.snapshot_scene('move');a.world.objects[0]['x']=1200;a.finish_edit();entered=threading.Event();release=threading.Event()
        from narrative_persistence import write_snapshot
        def delayed(*args):
            entered.set()
            if not release.wait(10):raise RuntimeError('timeout')
            return write_snapshot(*args)
        with patch('narrative_persistence.write_snapshot',side_effect=delayed),patch.object(a,'autosave',side_effect=AssertionError('Blocking autosave')):
            a.stroke=True;a.autosave_tick();a.after_cancel(a.auto_timer);a.auto_timer=None;self.assertIsNone(getattr(a,'_narrative_save_future',None));a.stroke=False
            a._editor_priority_until=0  # simulate idle window after gesture
            a._next_autosave_check=0  # minute elapsed
            a.autosave_tick();a.after_cancel(a.auto_timer);a.auto_timer=None
            try:
                self.assertTrue(entered.wait(5));a.snapshot_scene('second move');a.world.objects[0]['x']=1400;a.finish_edit();a.autosave_tick();a.after_cancel(a.auto_timer);a.auto_timer=None
                self.assertFalse(a._narrative_save_future.done())
            finally:release.set()
            a._finish_narrative_autosave(wait=True)
        self.assertEqual(World.load(a.project).objects[0]['x'],1200);self.assertTrue(a.recovery_changed());self.assertTrue(a.autosave());self.assertEqual(World.load(a.project).objects[0]['x'],1400)
    def test_scoped_undo_preserves_unrelated_world_and_assets(self):
        a=self.a;a.world=add(a.world,'Second','Second',1,relief=0);a.world=switch(a.world,0);a.sync();a.snapshot_scene('move');a.world.objects[0]['x']=1300;a.finish_edit();a.world=switch(a.world,1);a.sync()
        a.undo_action();self.assertEqual(a.world.world_slot,1);self.assertEqual(worlds(a.world)[0].objects[0]['x'],1000);a.redo_action();self.assertEqual(worlds(a.world)[0].objects[0]['x'],1300)

    def test_worker_encoding_matches_existing_format(self):
        from narrative_persistence import background_encode
        from session import encode
        data={'world':self.a.world.__dict__,'unicode':'é\n雪','keys':{2:(1,True,None)},'large':'q'*2_000_000}
        self.assertEqual(background_encode(data),encode(data))
