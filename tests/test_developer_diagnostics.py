import tempfile, threading, time, unittest, zipfile, os, sys
from pathlib import Path
from unittest.mock import patch
from release_check import run_suite,run_process,isolated_env
from developer_diagnostics import compare,export_run,history,new_path

class Diagnostics(unittest.TestCase):
    def test_cancel_process_and_reap(self):
        with tempfile.TemporaryDirectory() as td:
            cancel=threading.Event();timer=threading.Timer(.25,cancel.set);timer.start();start=time.monotonic()
            try:state,code=run_process([sys.executable,'-c','import time;time.sleep(60)'],Path(td)/'log',90,cancel)
            finally:timer.cancel()
            self.assertEqual(state,'cancelled');self.assertLess(time.monotonic()-start,5)
    def test_isolate_settings(self):
        with patch.dict(os.environ,{'NVF_DIAGNOSTIC_SESSION':'real','APPDATA':'real'}):
            env=isolated_env('temporary');self.assertNotIn('NVF_DIAGNOSTIC_SESSION',env);self.assertEqual(env['APPDATA'],'temporary')
    def test_cancelled_suite_is_not_passed(self):
        with tempfile.TemporaryDirectory() as td:
            cancel=threading.Event();cancel.set();p=new_path(td);r=run_suite(['test_core'],p,cancel=cancel)
            self.assertEqual(r['state'],'cancelled');self.assertEqual(len(r['modules']),0);self.assertEqual(history(td)[0][1]['state'],'cancelled')
    def test_compare_only_matching_profiles(self):
        def r(v):return {'state':'passed','baseline':{'comparison_profile':'machine','benchmark_schema':2,'runs':3,'renderers':['Software'],'measurements_ms':{'startup':{'median':v}}}}
        a,b=r(120),r(100);self.assertEqual(compare(a,b),{'startup':20.0});b['baseline']['renderers']=['OpenGL'];self.assertEqual(compare(a,b),{})
    def test_export_only_report_and_logs(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'run';p.mkdir();(p/'report.json').write_text('{}');(p/'test.log').write_text('log');(p/'project.ftt').write_text('private');out=Path(td)/'out.zip';export_run(p,out)
            with zipfile.ZipFile(out) as z:self.assertEqual(set(z.namelist()),{'report.json','test.log'})
    def test_ui_run_and_close(self):
        from app import App
        from developer_diagnostics_ui import open_window
        with tempfile.TemporaryDirectory() as td:
            a=App(Path(td)/'settings.json');errors=[];a.report_callback_exception=lambda *exc:errors.append(str(exc[1]))
            try:
                a.update();w=open_window(a);a.update();self.assertIs(w,open_window(a))
                with patch('developer_diagnostics_ui.FOUNDATION',('test_core',)),patch('developer_diagnostics.FOUNDATION',('test_core',)):
                    w.start('foundation');deadline=time.monotonic()+20
                    while w.active() and time.monotonic()<deadline:a.update();time.sleep(.05)
                self.assertFalse(w.active());self.assertEqual(w.report['state'],'complete');self.assertEqual(w.report['summary']['nonpassing_modules'],[]);self.assertEqual(len(w.rows.get_children()),1);w.close();a.update();self.assertFalse(errors)
            finally:a.destroy()
    def test_scoped_asset_history_across_worlds(self):
        from core import World
        from multiworld import add,switch
        from edit_history import ProjectFieldsHistory,clone_world
        original=switch(add(World(size=1),'Second','Second',1,relief=0),0)
        candidate=World(**clone_world(vars(original)));candidate.custom_records['123']={'model':'new'};candidate.other_worlds['1']['custom_records']['123']={'model':'new'};candidate.variant_assets['test']='data'
        journal=ProjectFieldsHistory.difference(original,candidate);self.assertEqual(set(journal.locations),{0,1});self.assertEqual(set(journal.shared),{'variant_assets'});self.assertNotIn('heights',journal.locations[0]);candidate=switch(candidate,1);reverse=journal.swap(candidate);self.assertFalse(candidate.custom_records);self.assertFalse(candidate.other_worlds['0']['custom_records']);self.assertFalse(candidate.variant_assets);reverse.swap(candidate);self.assertEqual(candidate.custom_records['123'],{'model':'new'});self.assertEqual(candidate.variant_assets['test'],'data')
