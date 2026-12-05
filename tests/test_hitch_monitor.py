import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
from hitch_monitor import HitchMonitor, LoopProbe, interacting

class HitchTests(unittest.TestCase):
    def test_threshold_and_bounded_log(self):
        m=HitchMonitor(lambda:100.)
        with patch('hitch_monitor.log.info') as log:
            m.record('save',.049);self.assertEqual(m.count,0)
            for i in range(40):m.record('save',.1)
            self.assertEqual(m.count,40);self.assertEqual(len(m.recent),32);self.assertEqual(log.call_count,1)
        self.assertIn('100.0 ms',m.summary()[0])
    def test_probe_delay_and_cleanup(self):
        t=[0.]; m=HitchMonitor(lambda:t[0]);root=Mock();p=LoopProbe(root,m)
        t[0]=.101;p.tick();self.assertEqual(m.count,0)
        t[0]=.4;p.tick();self.assertEqual(m.count,1);p.close();root.after_cancel.assert_called_once()
    def test_interaction_defers_autosave_until_commit(self):
        from app import App
        a=SimpleNamespace(stroke=True,autosave_tick=Mock(),auto_timer=None,autosave_deferred=None,after=Mock(),_finish_narrative_autosave=Mock(),recovery_changed=Mock(return_value=True),_start_narrative_autosave=Mock())
        self.assertTrue(interacting(a))
        for _ in range(40):App.autosave_tick(a)
        a._start_narrative_autosave.assert_not_called();a.recovery_changed.assert_not_called()
        a.stroke=False;App.autosave_tick(a);a._start_narrative_autosave.assert_called_once()
    def test_idle_save(self):
        from app import App
        a=SimpleNamespace(autosave_tick=Mock(),auto_timer=None,autosave_deferred=None,after=Mock(),_finish_narrative_autosave=Mock(),recovery_changed=Mock(return_value=True),_start_narrative_autosave=Mock())
        App.autosave_tick(a);a._start_narrative_autosave.assert_called_once()
    def test_poll_budget_preserves_queued_results(self):
        import queue
        from app import App
        events=queue.Queue()
        for i in range(3):events.put(('master_progress',str(i),True))
        a=SimpleNamespace(events=events,loading=Mock(),after=Mock(),poll=Mock(),_finish_narrative_autosave=Mock())
        # The budget is exhausted after the first result; subsequent turns retain FIFO order.
        with patch('app.time.perf_counter',side_effect=[0.,.020]):
            App.poll.__wrapped__(a)
        self.assertEqual(events.qsize(),2);a.loading.set.assert_called_once_with('master','Loading','0');a.after.assert_called_once_with(16,a.poll)
