import contextlib,io,json,os,sys,unittest
from pathlib import Path
from threading import Event
from types import SimpleNamespace as NS
from unittest.mock import patch,Mock
import voice_install
from ftt.narrative import voice_clone as clone
import test_voice_clone

class ModelInstallTests(unittest.TestCase):
    setUp=test_voice_clone.VoiceCloneTests.setUp

    def test_download_uses_regular_local_files_with_offline_disabled(self):
        dest=self.root/'model'; dest.mkdir();(dest/'speech_tokenizer').mkdir()
        for folder in (dest,dest/'speech_tokenizer'):
            (folder/'config.json').write_text('{}');(folder/'model.safetensors').write_bytes(b'weights')
        def download(**kwargs):
            self.assertEqual(kwargs,dict(repo_id=clone.MODEL,local_dir=str(dest),local_files_only=False))
            self.assertNotIn('HF_HUB_OFFLINE',os.environ);self.assertNotIn('TRANSFORMERS_OFFLINE',os.environ)
            return str(dest)
        fake=NS(snapshot_download=Mock(side_effect=download));out=io.StringIO()
        with patch.dict(sys.modules,{'huggingface_hub':fake}),patch.object(sys,'argv',['-c',clone.MODEL,str(dest)]),patch.dict(os.environ,{'HF_HUB_OFFLINE':'1','TRANSFORMERS_OFFLINE':'1'}),patch.object(os,'symlink',side_effect=OSError(1314,'Privilege not held')),contextlib.redirect_stdout(out):
            exec(voice_install.MODEL_DOWNLOAD_CODE,{})
        fake.snapshot_download.assert_called_once();self.assertIn('FTT_MODEL='+str(dest.resolve()),out.getvalue())

    def test_model_only_retry_reuses_verified_gpu_environment(self):
        py=clone.engine_path();py.parent.mkdir(parents=True);py.touch();(py.parent.parent/'ftt-torch-constraints.txt').write_text('torch==2.9.1+cu130')
        dest=self.root/'model';dest.mkdir();calls=[]
        def run(args,*unused):
            calls.append(list(map(str,args)))
            if 'snapshot_download' in str(args):return 'FTT_MODEL='+str(dest)
            return 'OK'
        with patch.object(voice_install,'settings_path',return_value=clone.settings_path()),patch.object(voice_install,'cuda_hardware',return_value=dict(name='GPU',capability=(12,0),driver=13000)),patch.object(voice_install,'ensure_venv',side_effect=AssertionError('Must not reinstall')),patch.object(voice_install,'safe_remove',side_effect=AssertionError('Must not remove verified runtime')),patch.object(voice_install,'run',side_effect=run),patch.object(clone,'diagnose',return_value={'ok':True,'cuda_build':'13.0'}) as diagnose:
            self.assertEqual(voice_install.install_voice(Event(),lambda _:None),(str(py),str(dest)))
        diagnose.assert_called_once();self.assertTrue(clone.installed());self.assertFalse(any('install' in c for c in calls));self.assertTrue(self.sample.exists())

    def test_failed_download_keeps_runtime_and_never_marks_ready(self):
        py=clone.engine_path();py.parent.mkdir(parents=True);py.touch();constraint=py.parent.parent/'ftt-torch-constraints.txt';constraint.touch()
        def run(args,*unused):
            if 'snapshot_download' in str(args):raise RuntimeError('Download failed')
            return 'OK'
        with patch.object(voice_install,'settings_path',return_value=clone.settings_path()),patch.object(voice_install,'cuda_hardware',return_value=dict(name='GPU',capability=(12,0),driver=13000)),patch.object(voice_install,'ensure_venv',side_effect=AssertionError('Must not reinstall')),patch.object(voice_install,'run',side_effect=run),patch.object(clone,'diagnose',return_value={'ok':True,'cuda_build':'13.0'}):
            with self.assertRaisesRegex(RuntimeError,'Download failed'):voice_install.install_voice(Event(),lambda _:None)
        self.assertTrue(py.exists());self.assertTrue(constraint.exists());self.assertFalse(clone.installed());self.assertTrue(self.sample.exists())
