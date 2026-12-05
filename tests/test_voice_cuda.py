import json,os,sys,unittest,tempfile
from pathlib import Path
from unittest.mock import patch,Mock
from threading import Event
from types import SimpleNamespace as NS
from ftt.narrative import clone_worker as worker,voice_clone as clone
from ftt.narrative.sound_studio import Line
from test_voice_clone import VoiceCloneTests
import ai_runtime,voice_install

class CudaTests(unittest.TestCase):
    def test_cpu_wheel_explained_and_blocked(self):
        torch=NS(__version__='2.7.1+cpu',version=NS(cuda=None))
        report=worker.cuda_report(torch);self.assertFalse(report['ok']);self.assertIn('CPU-only',report['reason'])
        with patch.dict(sys.modules,{'torch':torch}),self.assertRaisesRegex(RuntimeError,'FTT_CUDA_FAILED: CPU-only'):
            worker.render({})
    def test_cuda_kernel_test_not_just_availability(self):
        cuda=NS(init=Mock(),get_device_name=lambda _: 'RTX 5090',get_device_capability=lambda _: (12,0),get_arch_list=lambda:['sm_120'],synchronize=Mock())
        class Tensor:
            def __add__(self,other):return self
            def sum(self):return self
            def item(self):return 8
        torch=NS(__version__='2.9.1+cu130',version=NS(cuda='13.0'),cuda=cuda,ones=Mock(return_value=Tensor()))
        self.assertTrue(worker.cuda_report(torch)['ok']);torch.ones.assert_called_once_with(4,device='cuda:0');cuda.synchronize.assert_called_once()
        torch.ones.side_effect=RuntimeError('no kernel image is available');r=worker.cuda_report(torch);self.assertFalse(r['ok']);self.assertIn('no kernel image',r['reason']);self.assertEqual(r['capability'],'12.0')
    def test_automatic_gpu_selection_ignores_missing_cli(self):
        cases=[((12,0),13000,'cu130'),((12,0),12080,'cu128'),((8,6),13000,'cu130'),((7,5),12060,'cu126'),((7,0),13000,'cu128'),((6,1),13000,'cu126')]
        with patch.object(ai_runtime.shutil,'which',side_effect=AssertionError('must not query CLI')),patch.object(ai_runtime,'external_popen',side_effect=AssertionError('must not launch CLI')):
            for capability,driver,expected in cases:
                with self.subTest(capability=capability,driver=driver),patch.object(ai_runtime,'cuda_hardware',return_value=dict(name='GPU',capability=capability,driver=driver)):
                    self.assertEqual(ai_runtime.voice_backend(),expected)
            for capability,driver in [((12,0),12060),((3,5),13000),((8,6),11080)]:
                with self.subTest(capability=capability,driver=driver),self.assertRaisesRegex(RuntimeError,'No supported voice GPU runtime'):
                    ai_runtime.select_voice_backend(dict(name='GPU',capability=capability,driver=driver))
    def test_driver_api_without_cli(self):
        import ctypes as c
        def set_int(ptr,val):c.cast(ptr,c.POINTER(c.c_int))[0]=val;return 0
        def set_name(buf,length,dev):buf.value=b'RTX 5090';return 0
        dll=NS(cuInit=lambda _:0,cuDriverGetVersion=lambda ptr:set_int(ptr,13020),cuDeviceGetCount=lambda ptr:set_int(ptr,1),cuDeviceGet=lambda ptr,i:set_int(ptr,0),cuDeviceGetName=set_name,cuDeviceGetAttribute=lambda ptr,attr,dev:set_int(ptr,12 if attr==75 else 0))
        with patch.object(c,'CDLL',return_value=dll),patch.object(c,'WinDLL',return_value=dll,create=True):
            self.assertEqual(ai_runtime.cuda_hardware(),dict(name='RTX 5090',driver=13020,capability=(12,0)))
    def test_no_manual_cuda_choices(self):
        source=(Path(ai_runtime.__file__).parent/'ftt/narrative/voice_clone_ui.py').read_text(encoding='utf-8')
        self.assertNotIn("finish('cu128')",source);self.assertNotIn("finish('cu118')",source)
        self.assertIn('chooses the compatible runtime automatically',source);self.assertNotIn("finish('cpu')",source)
    def test_setup_offers_cpu_only_if_no_compatible_gpu(self):
        from ftt.narrative import voice_clone_ui as ui
        panel=NS(job=None,owner=object(),note=Mock(),diagnose=Mock())
        def launch(work,done,label):done(work(Event(),lambda _:None))
        panel.launch=launch
        for hardware,accept,expected in [(dict(name='RTX 5090',capability=(12,0),driver=13000),True,False),(None,False,None),(None,True,True)]:
            with self.subTest(hardware=hardware,accept=accept),patch.object(ui,'modal',return_value='install'),patch.object(ui.messagebox,'askyesno',return_value=accept) as ask,patch.object(ui,'update_settings'),patch.object(ai_runtime,'cuda_hardware',return_value=hardware,side_effect=RuntimeError('No NVIDIA driver') if hardware is None else None),patch.object(voice_install,'install_voice',return_value=('py','model')) as install:
                ui.ClonePanel.setup(panel)
                if expected is None:install.assert_not_called()
                else:self.assertEqual(install.call_args.kwargs['cpu'],expected)
                self.assertIn('CPU-only' if hardware is None else 'RTX 5090',ask.call_args.args[1])
class StandaloneTests(unittest.TestCase):
    setUp=VoiceCloneTests.setUp
    def test_legacy_settings_and_cpu_environment_are_not_selected(self):
        legacy=self.root/'tts-env'/'Scripts'/'python.exe';legacy.parent.mkdir(parents=True);legacy.touch()
        (legacy.parent.parent/'ftt-voice-ready.json').write_text(json.dumps({'backend':'cpu'}))
        clone.update_settings(clone.settings_path(),voice_clone_python=str(legacy),voice_clone_model='external-model',voice_clone_allow_cpu=True)
        self.assertEqual(clone.configuration(),(str(clone.engine_path()),clone.MODEL))
        self.assertFalse(clone.installed())
        self.assertNotEqual(clone.configuration()[0],str(legacy))
    def test_cuda_failure_never_tries_another_interpreter(self):
        key=clone.register('Test',self.sample);rows=[Line(('role','npc','a'),'NPC','Test',{'response':'Hello','speaker':'npc'},'npc')];snapshot={'npcs':{'npc':{}}}
        with patch.object(clone,'run_command',side_effect=RuntimeError('FTT_CUDA_FAILED: CPU-only PyTorch')) as run:
            with self.assertRaisesRegex(RuntimeError,'CPU-only PyTorch'):clone.generate(snapshot,rows,key,sys.executable,'model',Event(),lambda _:None)
        run.assert_called_once()
        req=run.call_args.args[0]
        self.assertEqual(req[0],sys.executable)
    def test_diagnostic_report_is_saved(self):
        report={'python':'example','torch':'2.7.1+cpu','cuda_build':None,'reason':'CPU-only PyTorch'};p=clone.save_diagnostic(report);self.assertIn('CPU-only PyTorch',p.read_text());self.assertIn('2.7.1+cpu',p.read_text())
    def test_fresh_cuda_install_replaces_legacy_and_locks_wheels(self):
        py=clone.engine_path();cache=self.root/'weights';cache.mkdir();calls=[]
        legacy=self.root/'tts-env';legacy.mkdir();(legacy/'cpu-wheel').touch()
        py.parent.mkdir(parents=True);py.touch();clone.ready_marker().write_text(json.dumps({'schema':2,'backend':'cpu','model':str(cache)}))
        def ensure(folder,*args):
            self.assertFalse(legacy.exists());self.assertFalse(py.exists());self.assertFalse(clone.ready_marker().exists())
            py.parent.mkdir(parents=True,exist_ok=True);py.touch();return py
        def run(args,*unused):
            calls.append(list(map(str,args)));return 'FTT_MODEL='+str(cache) if 'snapshot_download' in str(args) else 'OK'
        with patch.object(voice_install,'settings_path',return_value=clone.settings_path()),patch('ai_management.settings_path',return_value=clone.settings_path()),patch.object(voice_install,'ensure_venv',side_effect=ensure),patch.object(voice_install,'cuda_hardware',return_value=dict(name='RTX 5090',capability=(12,0),driver=13000)),patch.object(voice_install,'run',side_effect=run),patch.object(voice_install.shutil,'disk_usage',return_value=NS(free=20*1024**3)),patch.object(clone,'diagnose',return_value={'ok':True,'gpu':'RTX 5090','cuda_build':'13.0'}) as diagnose:
            self.assertEqual(voice_install.install_voice(Event(),lambda _:None),(str(py),str(cache)))
        self.assertTrue(any('https://download.pytorch.org/whl/cu130' in c and 'torch==2.9.1' in c and 'torchaudio==2.9.1' in c for c in calls));diagnose.assert_called_once()
        qwen=next(c for c in calls if 'qwen-tts' in c);self.assertIn('--constraint',qwen);self.assertIn('--isolated',qwen)
        self.assertEqual(sum(any('Expected {expected}' in x for x in c) for c in calls),2)
        self.assertTrue(clone.installed());self.assertEqual(clone.configuration(),(str(py),str(cache)))
        self.assertTrue(self.sample.exists())
    def test_automatic_cuda128_install_uses_selected_index(self):
        py=clone.engine_path();cache=self.root/'weights';cache.mkdir();calls=[]
        def run(args,*unused):
            calls.append(list(map(str,args)));return 'FTT_MODEL='+str(cache) if 'snapshot_download' in str(args) else 'OK'
        with patch.object(voice_install,'settings_path',return_value=clone.settings_path()),patch.object(voice_install,'ensure_venv',return_value=py),patch.object(voice_install,'cuda_hardware',return_value=dict(name='RTX 5090',capability=(12,0),driver=12080)),patch.object(voice_install,'run',side_effect=run),patch.object(voice_install.shutil,'disk_usage',return_value=NS(free=20*1024**3)),patch.object(clone,'diagnose',return_value={'ok':True,'gpu':'RTX 5090','cuda_build':'12.8'}):
            voice_install.install_voice(Event(),lambda _:None)
        self.assertTrue(any('https://download.pytorch.org/whl/cu128' in c for c in calls))
        self.assertEqual(json.loads(clone.ready_marker().read_text())['backend'],'cu128')
    def test_cpu_wheel_cannot_activate_nvidia_install(self):
        py=clone.engine_path()
        with patch.object(voice_install,'settings_path',return_value=clone.settings_path()),patch.object(voice_install,'ensure_venv',return_value=py),patch.object(voice_install,'cuda_hardware',return_value=dict(name='RTX 5090',capability=(12,0),driver=13000)),patch.object(voice_install,'run',return_value='OK'),patch.object(voice_install.shutil,'disk_usage',return_value=NS(free=20*1024**3)),patch.object(clone,'diagnose',return_value={'ok':False,'torch':'2.7.1+cpu','cuda_build':None,'reason':'CPU-only PyTorch'}):
            with self.assertRaisesRegex(RuntimeError,'CPU-only PyTorch'):voice_install.install_voice(Event(),lambda _:None)
        self.assertFalse(clone.ready_marker().exists());self.assertFalse(clone.installed())
    def test_gpu_install_does_not_accept_cpu_channel(self):
        with patch.object(voice_install,'cuda_hardware',side_effect=RuntimeError('No compatible GPU; no CPU runtime was installed.')),patch.object(voice_install,'ensure_venv',side_effect=AssertionError('Must not create environment')):
            with self.assertRaisesRegex(RuntimeError,'no CPU runtime'):voice_install.install_voice(Event(),lambda _:None)
