"""Targeted history and detached autosave regression coverage."""
import os, unittest, threading
from copy import deepcopy
from unittest.mock import patch
from core import World
from narrative import state
import test_narrative


class FastNarrativeSaveTests(unittest.TestCase):
    def setUp(self):
        f=test_narrative.NarrativeTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f
        from app import App
        from workflows import NARRATIVE
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):self.a=App(f.root/'settings.json')
        self.addCleanup(self.a.destroy);self.a.world=f.w;self.a.game_master=f.m;self.a.select_workflow(NARRATIVE);self.a.update();self.panel=self.a.workflows.narrative_panel
    def edit(self,name):
        s=deepcopy(state(self.a.world));s['quests'][self.f.q]['name']=name;self.panel.commit(s,'Quest edit',self.a.world)
    def test_commit_never_compresses_or_writes_project(self):
        from app import NarrativeHistory
        a=self.a;before=deepcopy(a.world.narrative)
        with patch.object(a,'history_state',side_effect=AssertionError('Whole project compression')),patch.object(a,'autosave',side_effect=AssertionError('Synchronous save')):
            self.edit('Renamed quest');self.assertIsInstance(a.undo[-1][1],NarrativeHistory);self.assertTrue(a._narrative_autosave_pending)
            a.undo_action();self.assertEqual(a.world.narrative,before);a.redo_action();self.assertEqual(a.world.narrative['quests'][self.f.q]['name'],'Renamed quest')
            count=len(a.undo);self.edit('Renamed quest');self.assertEqual(len(a.undo),count)
        self.assertTrue(a.autosave());self.assertEqual(a._saved_session_state['world']['narrative'],a.world.narrative)
    def test_background_snapshot_and_flush(self):
        from narrative_persistence import write_snapshot
        a=self.a;a.project=self.f.root/'test.json';self.assertTrue(a.autosave())
        self.edit('First');entered=threading.Event();release=threading.Event()
        def delayed(*args):
            entered.set()
            if not release.wait(10):raise RuntimeError('Test timeout')
            return write_snapshot(*args)
        with patch('narrative_persistence.write_snapshot',side_effect=delayed):
            a._start_narrative_autosave()
            try:
                self.assertTrue(entered.wait(5));self.edit('Second');a._finish_narrative_autosave();self.assertIsNotNone(a._narrative_save_future)
            finally:release.set()
            a._finish_narrative_autosave(wait=True)
        self.assertEqual(World.load(a.project).narrative['quests'][self.f.q]['name'],'First');self.assertTrue(a._narrative_autosave_pending)
        self.assertTrue(a.autosave());self.assertEqual(World.load(a.project).narrative['quests'][self.f.q]['name'],'Second');self.assertFalse(a.recovery_changed())
    def test_conflict_keeps_recovery(self):
        a=self.a;a.project=self.f.root/'test.json';self.assertTrue(a.autosave());self.edit('New quest');a.project.write_text('external modification')
        a._start_narrative_autosave();a._finish_narrative_autosave(wait=True)
        self.assertEqual(a.project.read_text(),'external modification');self.assertEqual(a._saved_session_state['world']['narrative']['quests'][self.f.q]['name'],'New quest');self.assertIn('changed on disk',a.auto_status.get())
    def test_catalog_lazy(self):
        d=self.panel.edit('npcs');self.a.update();p=d.inventory_panel
        self.assertFalse(p.catalog_ready);d.toggle_guide();d.npc_tabs.select(3);self.a.update();self.assertTrue(p.catalog_ready);d.destroy()
    def test_mixed_world_history(self):
        a=self.a;self.edit('New name');a.snapshot('Terrain');a.world.texture=123;a.finish_edit();a.undo_action();self.assertEqual(a.world.texture,0);a.undo_action();self.assertEqual(a.world.narrative['quests'][self.f.q]['name'],'Test quest');a.redo_action();a.redo_action();self.assertEqual(a.world.texture,123);self.assertEqual(a.world.narrative['quests'][self.f.q]['name'],'New name')

    def test_recovery_failure_after_project_write_retries(self):
        from narrative_persistence import write_recovery
        from session import stamp
        a=self.a;a.project=self.f.root/'test.json';self.assertTrue(a.autosave());self.edit('Saved project')
        def fail_recovery(path,*args,**kwargs):
            if path==a.session_path:raise OSError('Recovery disk error')
            write_recovery(path,*args,**kwargs)
        with patch('narrative_persistence.write_recovery',side_effect=fail_recovery):
            a._start_narrative_autosave();a._finish_narrative_autosave(wait=True)
        self.assertEqual(a.project_stamp,stamp(a.project));self.assertTrue(a._narrative_autosave_pending)
        self.assertIn('failed',a.auto_status.get());self.assertTrue(a.autosave());self.assertFalse(a.recovery_changed())

    def test_npc_create_uses_targeted_history(self):
        from narrative import allocate
        a=self.a;s=deepcopy(state(a.world));n=allocate(s);s['npcs'][n]=dict(s['npcs'][self.f.n],name='New clone',edid='NewClone',placement=None)
        with patch.object(a,'history_state',side_effect=AssertionError('Whole project compression')),patch.object(a,'autosave',side_effect=AssertionError('Synchronous save')):
            self.panel.commit(s,'Create NPC',a.world);self.assertIn(n,a.world.narrative['npcs']);a.undo_action();self.assertNotIn(n,a.world.narrative['npcs']);a.redo_action();self.assertIn(n,a.world.narrative['npcs'])
