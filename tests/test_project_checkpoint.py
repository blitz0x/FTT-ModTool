import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from core import World
from ftt.projects.project_checkpoint import checkpoint
from project_store import read, write
from session import stamp
from background_publish import PublishControl, PublishCancelled

class Checkpoints(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.source=self.root/'source.ftt';self.target=self.root/'named.ftt'
        self.data=World(size=1).__dict__;write(self.source,self.data,expected=None)
    def test_independent_copy(self):
        before=self.source.read_bytes()
        self.assertEqual(checkpoint(self.source,self.target,expected=stamp(self.source)),self.target)
        self.assertEqual(read(self.target),self.data)
        write(self.target,{**self.data,'name':'Changed'})
        self.assertEqual(self.source.read_bytes(),before)
    def test_existing_and_stale_rejected(self):
        with self.assertRaises(OSError):checkpoint(self.source,self.target,expected=[0,0])
        self.target.write_text('existing')
        with self.assertRaises(FileExistsError):checkpoint(self.source,self.target,expected=stamp(self.source))
        self.assertEqual(self.target.read_text(),'existing')
        with self.assertRaises(FileExistsError):checkpoint(self.source,self.source,expected=stamp(self.source))
    def test_cancel_and_failed_readback(self):
        c=PublishControl();c.cancel()
        with self.assertRaises(PublishCancelled):checkpoint(self.source,self.target,expected=stamp(self.source),control=c)
        self.assertFalse(self.target.exists())
        with patch('ftt.projects.project_checkpoint.read',side_effect=[self.data,{**self.data,'name':'Wrong'}]):
            with self.assertRaises(ValueError):checkpoint(self.source,self.target,expected=stamp(self.source))
        self.assertFalse(self.target.exists());self.assertFalse(list(self.root.glob('.ftt-checkpoint-*')))
    def test_recovery_to_project(self):
        recovery=self.root/'session.ftt';write(recovery,{'version':1,'world':self.data,'project':None},'session')
        checkpoint(recovery,self.target,expected=stamp(recovery),recovery=True)
        self.assertEqual(read(self.target),self.data)
    def test_target_race_no_overwrite(self):
        target=self.target
        class Control:
            def stage(self,label,commit=False):
                if commit:target.write_text('concurrent file')
        with self.assertRaises(FileExistsError):checkpoint(self.source,target,expected=stamp(self.source),control=Control())
        self.assertEqual(target.read_text(),'concurrent file')

    def test_previous_recovery_ui_does_not_save_current(self):
        from checkpoint_ui import create_checkpoint
        from unittest.mock import Mock
        recovery=self.root/'session.previous.ftt';write(recovery,{'version':1,'world':self.data,'project':None},'session')
        app=Mock();app._publish_busy=False;app.session_path=self.root/'session.ftt'
        with patch('checkpoint_ui.filedialog.askopenfilename',return_value=str(recovery)),patch('checkpoint_ui.filedialog.asksaveasfilename',return_value=str(self.target)),patch('checkpoint_ui.run_job',side_effect=lambda a,b,c,fn:fn(PublishControl())),patch('checkpoint_ui.messagebox.showinfo') as info:
            create_checkpoint(app,recovery=True)
        app.save.assert_not_called();info.assert_called_once();self.assertEqual(read(self.target),self.data)
