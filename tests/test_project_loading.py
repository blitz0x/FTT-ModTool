import json, os, unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from app import App
from core import World
from session import read_session

class ProjectLoadingTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        env=patch.dict(os.environ,{'NVF_SOFTWARE':'1'});env.start();self.addCleanup(env.stop)
    def app(self):
        a=App(self.root/'settings.json');self.addCleanup(a.destroy);return a
    def test_open_validates_once_when_unchanged(self):
        a=self.app();p=self.root/'target.ftt';World(name='Target',size=1).save(p)
        with patch('app.filedialog.askopenfilename',return_value=str(p)),patch('app.messagebox.askyesno',return_value=True),patch.object(World,'load',wraps=World.load) as load:
            a.open_project();self.assertEqual(load.call_count,1)
        self.assertEqual(a.world.name,'Target');self.assertEqual(a.project,p)
        self.assertEqual(read_session(a.session_path)[0]['world']['name'],'Target')
    def test_reopen_same_project_keeps_changes_flushed_by_leave(self):
        a=self.app();p=self.root/'target.ftt';World(name='Target',size=1).save(p)
        with patch('app.filedialog.askopenfilename',return_value=str(p)),patch('app.messagebox.askyesno',return_value=True):
            a.open_project();a.name.set('Edited target')
            with patch.object(World,'load',wraps=World.load) as load:
                a.open_project();self.assertEqual(load.call_count,2)
        self.assertEqual(a.world.name,'Edited target')
    def test_recovery_only_reads_text_once_and_never_draws_placeholder(self):
        a=self.app();a.world=World(name='Recovered',size=1);a.sync();a.view.camera.yaw=123;a.autosave()
        seen=[];orig=App.redraw
        def record(app):seen.append(app.world.name);return orig(app)
        from session import read_session
        reads=[]
        def read(path,*args,**kwargs):
            reads.append(path);return read_session(path,*args,**kwargs)
        with patch('app.read_session',side_effect=read),patch.object(App,'redraw',record):
            b=self.app();b.update();b.redraw()
        self.assertEqual(len(reads),1);self.assertNotIn('Dustwater Basin',seen);self.assertEqual(b.view.camera.yaw,123)
    def test_corrupt_recovery_preserved(self):
        p=self.root/'session.json';p.write_text('{bad')
        a=self.app();self.assertIn('Recovery failed',a.auto_status.get());self.assertEqual(len(list(self.root.glob('session.unreadable.*.json'))),1)
    def test_open_legacy_creates_new_container_without_overwriting(self):
        a=self.app();p=self.root/'legacy.nvfw.json';World(name='Legacy',size=1).save(p);old=p.read_bytes()
        with patch('app.filedialog.askopenfilename',return_value=str(p)),patch('app.messagebox.askyesno',return_value=True):a.open_project()
        self.assertEqual(a.project,self.root/'legacy.ftt');self.assertEqual(p.read_bytes(),old)
        a.name.set('New edit');self.assertTrue(a.autosave());self.assertEqual(World.load(a.project).name,'New edit');self.assertEqual(p.read_bytes(),old)
    def test_legacy_session_migrates_on_restart(self):
        import json
        from session import stamp
        p=self.root/'legacy.nvfw.json';w=World(name='Legacy',size=1);w.save(p);original=p.read_bytes()
        data={'version':1,'world':w.__dict__,'project':str(p),'project_stamp':stamp(p),'draft':{},'view':{}}
        (self.root/'session.json').write_text(json.dumps(data));a=self.app()
        self.assertEqual(a.project,self.root/'legacy.ftt');self.assertEqual(a.world.name,'Legacy');self.assertEqual(p.read_bytes(),original)
        self.assertEqual(read_session(a.session_path)[0]['project'],str(a.project))
        self.assertTrue((self.root/'session.json').exists())
    def test_file_change_during_read_rejected(self):
        p=self.root/'target.ftt';World(size=1).save(p)
        with patch('app.stamp',side_effect=[[1,1],[2,2]]):
            with self.assertRaises(OSError):App.read_project(p)
