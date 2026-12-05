import hashlib, io, tarfile, tempfile, threading, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from concurrent.futures import CancelledError
import ai_runtime as runtime
import ai_management as management
import voice_install
from ftt.narrative import voice_clone as clone

class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name);self.prefs=self.root/'settings.json'
        for mod in (runtime,management,voice_install,clone):
            p=patch.object(mod,'settings_path',return_value=self.prefs);p.start();self.addCleanup(p.stop)
    def archive(self,name='python/python.exe',data=b'fake'):
        p=self.root/'test.tar.gz'
        with tarfile.open(p,'w:gz') as tar:
            item=tarfile.TarInfo(name);item.size=len(data);tar.addfile(item,io.BytesIO(data))
        return p
    def test_checksum_and_progress(self):
        payload=b'abc';response=io.BytesIO(payload);response.headers={'Content-Length':'3'};notes=[]
        with patch('urllib.request.urlopen',return_value=response):runtime.fetch('https://example.invalid',self.root/'file',hashlib.sha256(payload).hexdigest(),progress=notes.append)
        self.assertEqual((self.root/'file').read_bytes(),payload);self.assertTrue(notes)
        response=io.BytesIO(payload);response.headers={}
        with patch('urllib.request.urlopen',return_value=response),self.assertRaisesRegex(ValueError,'checksum'):runtime.fetch('https://example.invalid',self.root/'bad','0'*64)
    def test_safe_archive(self):
        target=self.root/'extract';target.mkdir();runtime.extract(self.archive(),target);self.assertEqual((target/'python/python.exe').read_bytes(),b'fake')
        with self.assertRaisesRegex(ValueError,'archive'):runtime.extract(self.archive('python/../../escape'),target)
        self.assertFalse((self.root/'escape').exists())
    def test_reuse_without_download(self):
        with patch.object(runtime,'existing_python',return_value='existing-python'),patch.object(runtime,'fetch',side_effect=AssertionError('network')):
            self.assertEqual(runtime.ensure_python(),'existing-python')
    def test_fresh_private_runtime(self):
        def fake_fetch(url,dest,sha,*args):
            self.assertIn(runtime.TAG,url);self.assertEqual(len(sha),64);dest.write_bytes(b'fake')
        def fake_extract(archive,target,cancel):
            p=runtime.interpreter(target/'python');p.parent.mkdir(parents=True);p.write_bytes(b'python')
        with patch.object(runtime,'existing_python',return_value=None),patch.object(runtime,'fetch',side_effect=fake_fetch),patch.object(runtime,'extract',side_effect=fake_extract),patch.object(runtime,'probe',side_effect=lambda p:str(p) if Path(p).is_file() else None),patch.object(runtime.shutil,'disk_usage',return_value=SimpleNamespace(free=2*1024**3)):
            p=runtime.ensure_python();self.assertTrue(Path(p).is_file());self.assertEqual(Path(p),runtime.interpreter(runtime.private_folder()))
    def test_cancel_before_download(self):
        cancel=threading.Event();cancel.set()
        with patch.object(runtime,'existing_python',side_effect=AssertionError('no probe')),self.assertRaises(CancelledError):runtime.ensure_python(cancel)
    def test_uninstall_preserves_external_and_project(self):
        external=self.root/'external';external.mkdir();(external/'model').touch();sample=clone.root();sample.mkdir();(sample/'sample.wav').touch();managed=management.components()['Voice runtime'];managed.mkdir()
        management.update_settings(self.prefs,voice_clone_python=str(external/'python'))
        management.uninstall('Voice runtime');self.assertFalse(managed.exists());self.assertTrue((sample/'sample.wav').exists());self.assertTrue((external/'model').exists());self.assertEqual(management.read_settings(self.prefs)['voice_clone_python'],str(external/'python'))
    def test_private_python_cannot_be_removed_while_venvs_exist(self):
        management.components()['Voice runtime'].mkdir();runtime.private_folder().mkdir(parents=True)
        with self.assertRaisesRegex(ValueError,'Remove managed'):management.uninstall('Private Python')
    def test_operation_conflict(self):
        result=[]
        def other():
            try:
                with runtime.operation():result.append('unexpected')
            except RuntimeError:result.append('busy')
        with runtime.operation():
            t=threading.Thread(target=other);t.start();t.join()
        self.assertEqual(result,['busy'])
    def test_voice_install_single_action(self):
        py=clone.engine_path();cache=self.root/'snapshot';cache.mkdir();calls=[]
        def run(args,*unused):
            calls.append([str(a) for a in args]);return 'FTT_MODEL='+str(cache) if 'snapshot_download' in str(args) else 'ready'
        with patch.object(voice_install,'ensure_venv',return_value=py),patch.object(voice_install,'cuda_hardware',side_effect=AssertionError('explicit CPU install must not probe GPU')),patch.object(voice_install,'run',side_effect=run),patch.object(voice_install.shutil,'disk_usage',return_value=SimpleNamespace(free=20*1024**3)):
            result=voice_install.install_voice(threading.Event(),lambda _:None,cpu=True);self.assertEqual(result,(str(py),str(cache)));self.assertTrue(any('https://download.pytorch.org/whl/cpu' in c for c in calls));self.assertTrue(any('qwen-tts' in c for c in calls));self.assertTrue((py.parent.parent/'ftt-voice-ready.json').exists())
            calls.clear();voice_install.install_voice(threading.Event(),lambda _:None,cpu=True);self.assertTrue(any('pip' in c for c in calls))
