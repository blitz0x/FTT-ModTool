import threading
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from core import World
from session import read_session, stamp
from narrative_persistence import write_explicit
from background_publish import PublishControl, PublishCancelled

class ManualSaveTests(unittest.TestCase):
    def test_named_commit_survives_recovery_failure(self):
        with TemporaryDirectory() as td:
            path=Path(td)/'project.ftt'; recovery=Path(td)/'session.ftt'
            snapshot={'version':1,'world':World(size=1).__dict__,'project':None,'project_stamp':None}
            with patch('narrative_persistence.write_recovery',side_effect=OSError('disk full')):
                result,new_stamp,error=write_explicit(snapshot,path,None,None,recovery,None,None,control=PublishControl())
            self.assertEqual(error,'disk full');self.assertIsNone(new_stamp)
            self.assertEqual(result['project_stamp'],stamp(path));self.assertEqual(World.load(path).__dict__,result['world'])
            self.assertFalse(recovery.exists())
    def test_cancel_before_write_and_external_conflict(self):
        with TemporaryDirectory() as td:
            path=Path(td)/'project.ftt'; recovery=Path(td)/'session.ftt'
            snapshot={'version':1,'world':World(size=1).__dict__,'project':None,'project_stamp':None}
            control=PublishControl();control.cancel()
            with self.assertRaises(PublishCancelled):write_explicit(snapshot,path,None,None,recovery,None,None,control=control)
            self.assertFalse(path.exists());self.assertFalse(recovery.exists())
            World(size=1,name='External').save(path)
            with self.assertRaises(OSError):write_explicit(snapshot,path,None,None,recovery,None,None,control=PublishControl())
            self.assertEqual(World.load(path).name,'External')
    def test_legacy_migration_preserves_source(self):
        with TemporaryDirectory() as td:
            path=Path(td)/'project.nvfw.json';recovery=Path(td)/'session.ftt';w=World(size=1)
            w.save(path);before=path.read_bytes();w.name='Edited'
            snapshot={'version':1,'world':w.__dict__,'project':str(path),'project_stamp':stamp(path)}
            result,new_stamp,error=write_explicit(snapshot,path,stamp(path),None,recovery,None,None,legacy=True,control=PublishControl())
            self.assertIsNone(error);self.assertEqual(path.read_bytes(),before)
            self.assertEqual(World.load(result['project']).name,'Edited');self.assertEqual(read_session(recovery)[0],result)
    def test_manual_save_worker_keeps_tk_event_loop_live(self):
        from app import App
        from session import write_project
        with TemporaryDirectory() as td,patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):
            a=App(Path(td)/'settings.json')
            try:
                path=Path(td)/'test.ftt';a.world=World(size=1);a.sync(draw=False)
                main=threading.get_ident();worker=[];ticks=[]
                def delayed(*args,**kw):
                    worker.append(threading.get_ident());time.sleep(.2);return write_project(*args,**kw)
                a.after(50,lambda:ticks.append(threading.get_ident()))
                with patch('app.filedialog.asksaveasfilename',return_value=str(path)),patch('narrative_persistence.write_project',side_effect=delayed),patch.object(a,'error',side_effect=AssertionError):
                    self.assertTrue(a.save())
                self.assertTrue(worker);self.assertNotEqual(worker[0],main);self.assertIn(main,ticks)
                self.assertEqual(World.load(path).__dict__,a.world.__dict__);self.assertEqual(read_session(a.session_path)[0]['world'],a.world.__dict__)
                a.name.set('Edited');self.assertTrue(a.save());self.assertEqual(World.load(path).name,'Edited')
            finally:a.destroy()

if __name__=='__main__':unittest.main()
